"""Validate a declarative agent project: schemas first, then the cross-file rules schemas can't express.

Each file is checked against the published schema for the version it declares. After that come the
checks that only make sense across the package: referenced files exist, plugin functions match MCP
tool names or OpenAPI operationIds, icons have the required sizes, and no secrets are committed.
Every problem is reported with the file and a JSON pointer, so it can be fixed without guesswork.
"""

from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import yaml
from jsonschema import Draft7Validator

from .render import Project, RenderError

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas"
# Microsoft's schema files declare draft-04 but use draft-07 keywords (const, if/then) and $defs.
# Draft 7 understands all of those, and $defs resolves through ordinary JSON pointers.
SCHEMAS = {
    ("app", "1.31"): "app-manifest-v1.31.schema.json",
    ("agent", "v1.9"): "declarative-agent-v1.9.schema.json",
    ("plugin", "v2.4"): "plugin-v2.4.schema.json",
}
ICON_SIZES = {"color": (192, 192), "outline": (32, 32)}
SECRET_PATTERNS = [
    re.compile(r"(?i)(client_secret|api[_-]?key|password)\"\s*:\s*\"(?!\$\{\{)[^\"]{8,}\""),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}\b"),
]

Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Issue:
    severity: Severity
    file: str
    pointer: str
    message: str

    def __str__(self) -> str:
        where = f"{self.file}{self.pointer}" if self.pointer else self.file
        return f"{self.severity.upper():7} {where}: {self.message}"


@cache
def _validator(kind: str, version: str) -> Draft7Validator | None:
    name = SCHEMAS.get((kind, version))
    if name is None:
        return None
    return Draft7Validator(json.loads((SCHEMA_DIR / name).read_text()))


def _pointer(path) -> str:
    return "#/" + "/".join(str(p) for p in path) if path else "#"


class Validator:
    def __init__(self, project: Project):
        self.project = project
        self.issues: list[Issue] = []
        self.files: set[str] = set()  # every package file referenced, for the packager

    def error(self, file: str, pointer: str, message: str) -> None:
        self.issues.append(Issue("error", file, pointer, message))

    def warn(self, file: str, pointer: str, message: str) -> None:
        self.issues.append(Issue("warning", file, pointer, message))

    def load(self, relative: str, base: Path | None = None) -> Any | None:
        try:
            data = self.project.read_json(relative, base)
        except RenderError as exc:
            self.error(relative, "", str(exc))
            return None
        self.files.add(self._rel(relative, base))
        return data

    def _rel(self, relative: str, base: Path | None) -> str:
        path = ((base or self.project.app_package) / relative).resolve()
        return path.relative_to(self.project.app_package.resolve()).as_posix()

    def schema_check(self, kind: str, version: str, data: Any, file: str) -> None:
        validator = _validator(kind, str(version))
        if validator is None:
            supported = sorted(v for k, v in SCHEMAS if k == kind)
            self.error(file, "", f"{kind} schema version {version!r} isn't vendored (supported: {supported})")
            return
        for err in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
            self.error(file, _pointer(err.absolute_path), _short(err.message))

    # --- entry point -------------------------------------------------------------------------

    def run(self) -> list[Issue]:
        manifest = self.load("manifest.json")
        if manifest is None:
            return self.issues
        self.schema_check("app", manifest.get("manifestVersion", "?"), manifest, "manifest.json")
        self.check_icons(manifest)

        agents = (manifest.get("copilotAgents") or {}).get("declarativeAgents") or []
        if not agents:
            self.error("manifest.json", "#/copilotAgents", "no declarative agents declared")
        for i, ref in enumerate(agents):
            if isinstance(ref, dict) and ref.get("file"):
                self.check_agent(ref["file"], f"#/copilotAgents/declarativeAgents/{i}")

        for name in sorted(self.project.unresolved):
            self.warn("env", "", f"${{{{{name}}}}} is not set; the toolkit fills it during provisioning")
        self.scan_for_secrets()
        return self.issues

    # --- individual checks -------------------------------------------------------------------

    def check_icons(self, manifest: dict) -> None:
        for kind, expected in ICON_SIZES.items():
            name = (manifest.get("icons") or {}).get(kind)
            if not name:
                continue
            path = self.project.app_package / name
            if not path.is_file():
                self.error("manifest.json", f"#/icons/{kind}", f"{name} not found")
                continue
            self.files.add(name)
            size = png_size(path)
            if size is None:
                self.error(name, "", "not a PNG file")
            elif size != expected:
                self.error(name, "", f"{kind} icon must be {expected[0]}x{expected[1]}, found {size[0]}x{size[1]}")

    def check_agent(self, file: str, ref_pointer: str) -> None:
        agent = self.load(file)
        if agent is None:
            return
        self.schema_check("agent", agent.get("version", "?"), agent, file)
        if not str(agent.get("instructions", "")).strip():
            self.warn(file, "#/instructions", "no instructions; the agent will behave like plain Copilot")
        base = (self.project.app_package / file).parent
        for i, action in enumerate(agent.get("actions") or []):
            if isinstance(action, dict) and action.get("file"):
                self.check_plugin(action["file"], base, f"{file}#/actions/{i}")

    def check_plugin(self, file: str, base: Path, referenced_from: str) -> None:
        plugin = self.load(file, base)
        if plugin is None:
            return
        self.schema_check("plugin", plugin.get("schema_version", "?"), plugin, file)
        plugin_dir = (base / file).parent
        functions = {f.get("name"): i for i, f in enumerate(plugin.get("functions") or []) if isinstance(f, dict)}
        claimed: dict[str, int] = {}

        for r, runtime in enumerate(plugin.get("runtimes") or []):
            pointer = f"#/runtimes/{r}"
            kind = runtime.get("type")
            spec = runtime.get("spec") or {}
            if kind == "RemoteMCPServer":
                available = self.check_mcp_runtime(spec, plugin_dir, file, pointer)
            elif kind == "OpenApi":
                available = self.check_openapi_runtime(spec, plugin_dir, file, pointer)
            else:
                available = None

            bound = runtime.get("run_for_functions") or ([] if available is None else sorted(functions))
            for name in bound:
                if "*" in name:
                    continue
                if name not in functions and available is not None and name not in available:
                    self.error(file, f"{pointer}/run_for_functions", f"'{name}' is not a declared function")
                if name in claimed:
                    self.error(file, pointer, f"function '{name}' is also bound by runtime {claimed[name]}")
                claimed[name] = r

            if available is not None:
                for name, i in functions.items():
                    if (not runtime.get("run_for_functions") or name in bound) and name not in available:
                        label = "MCP tool" if kind == "RemoteMCPServer" else "OpenAPI operationId"
                        self.error(file, f"#/functions/{i}/name", f"'{name}' matches no {label}")

        for i, function in enumerate(plugin.get("functions") or []):
            template = ((function.get("capabilities") or {}).get("response_semantics") or {}).get("static_template")
            if isinstance(template, dict) and "file" in template:
                if not (plugin_dir / template["file"]).is_file():
                    self.error(
                        file, f"#/functions/{i}/capabilities/response_semantics/static_template", "file not found"
                    )
                else:
                    self.load(template["file"], plugin_dir)

    def check_mcp_runtime(self, spec: dict, plugin_dir: Path, file: str, pointer: str) -> set[str] | None:
        url = spec.get("url", "")
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            self.error(file, f"{pointer}/spec/url", "MCP server URL must be an absolute https URL")
        if "localhost" in parsed.netloc or parsed.netloc.startswith("127."):
            self.error(file, f"{pointer}/spec/url", "Copilot calls the server from the cloud; localhost won't work")

        description = spec.get("mcp_tool_description")
        if not description:
            # No pinned tools: Copilot discovers them at runtime, so there's nothing to cross-check.
            return None
        tools = description.get("tools")
        tools_file = description.get("file")
        if tools_file:
            data = self.load(tools_file, plugin_dir)
            if data is None:
                return set()
            tools = data.get("tools") if isinstance(data, dict) else data
        names: set[str] = set()
        for i, tool in enumerate(tools or []):
            where = tools_file or file
            for key in ("name", "description", "inputSchema"):
                if key not in tool:
                    self.error(where, f"#/tools/{i}", f"MCP tool is missing '{key}'")
            if isinstance(tool.get("inputSchema"), dict) and tool["inputSchema"].get("type") != "object":
                self.error(where, f"#/tools/{i}/inputSchema", "inputSchema must be a JSON object schema")
            names.add(tool.get("name", ""))
        if not names:
            self.error(file, f"{pointer}/spec/mcp_tool_description", "pinned tool list is empty")
        return names

    def check_openapi_runtime(self, spec: dict, plugin_dir: Path, file: str, pointer: str) -> set[str] | None:
        if "api_description" in spec:
            text = spec["api_description"]
        else:
            url = spec.get("url", "")
            if urlparse(url).scheme:
                self.warn(file, f"{pointer}/spec/url", "remote OpenAPI URL; operationIds not cross-checked")
                return None
            path = (plugin_dir / url).resolve()
            if not path.is_file():
                self.error(file, f"{pointer}/spec/url", f"{url} not found")
                return set()
            self.files.add(path.relative_to(self.project.app_package.resolve()).as_posix())
            text = self.project.substitute(path.read_text(encoding="utf-8"))
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            self.error(file, f"{pointer}/spec", f"OpenAPI description doesn't parse: {exc}")
            return set()
        operation_ids = set()
        for path_item in (doc.get("paths") or {}).values():
            for method, op in (path_item or {}).items():
                if method in {"get", "post", "put", "patch", "delete"} and isinstance(op, dict):
                    if "operationId" not in op:
                        self.error(file, f"{pointer}/spec", f"{method.upper()} operation has no operationId")
                    else:
                        operation_ids.add(op["operationId"])
        servers = doc.get("servers") or []
        if not servers or not str(servers[0].get("url", "")).startswith("https://"):
            self.error(file, f"{pointer}/spec", "OpenAPI servers[0].url must be an https URL Copilot can reach")
        return operation_ids

    def scan_for_secrets(self) -> None:
        for path in sorted(self.project.app_package.rglob("*")):
            if path.suffix.lower() not in {".json", ".yaml", ".yml", ".txt"} or "build" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for pattern in SECRET_PATTERNS:
                if pattern.search(text):
                    rel = path.relative_to(self.project.app_package).as_posix()
                    self.error(rel, "", "looks like a committed secret; use a plugin vault reference_id instead")
                    break


def png_size(path: Path) -> tuple[int, int] | None:
    header = path.read_bytes()[:24]
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", header[16:24])


def _short(message: str, limit: int = 220) -> str:
    return message if len(message) <= limit else message[: limit - 1] + "…"


def validate_project(root: Path, env: str = "dev") -> tuple[list[Issue], Validator | None]:
    try:
        project = Project.load(root, env)
    except RenderError as exc:
        return [Issue("error", str(root), "", str(exc))], None
    validator = Validator(project)
    return validator.run(), validator
