"""Resolve an Agents Toolkit project the way `teamsApp/zipAppPackage` does, before validation.

Toolkit projects aren't valid against the published schemas as written: `manifest.json` says
`"id": "${{APP_ID}}"`, and `declarativeAgent.json` says `"instructions": "$[file('instruction.txt')]"`.
The toolkit substitutes those at packaging time. Validating the raw files would either fail on every
placeholder or, if you loosened the checks, miss real errors, so we resolve first, the same way.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ENV_REF = re.compile(r"\$\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
FILE_REF = re.compile(r"""^\$\[file\(\s*['"]([^'"]+)['"]\s*\)\]$""")

# Values the toolkit writes during provisioning. Before the first provision they're empty, so we use
# well-formed stand-ins: a nil GUID is a valid GUID and makes it obvious the package isn't provisioned.
PROVISION_PLACEHOLDERS = {
    "APP_ID": "00000000-0000-0000-0000-000000000000",
    "TEAMS_APP_ID": "00000000-0000-0000-0000-000000000000",
}


class RenderError(ValueError):
    pass


@dataclass
class Project:
    root: Path
    app_package: Path
    env: dict[str, str]
    unresolved: set[str] = field(default_factory=set)

    @classmethod
    def load(cls, root: Path, env_name: str = "dev") -> Project:
        app_package = root / "appPackage"
        if not (app_package / "manifest.json").is_file():
            raise RenderError(f"{root}: no appPackage/manifest.json")
        env = dict(PROVISION_PLACEHOLDERS)
        env_file = root / "env" / f".env.{env_name}"
        if env_file.is_file():
            env.update({k: v for k, v in parse_env(env_file.read_text()).items() if v})
        return cls(root=root, app_package=app_package, env=env)

    def read_json(self, relative: str | Path, base: Path | None = None) -> Any:
        """Load a package file with ${{VAR}} substituted and $[file()] references inlined."""
        path = ((base or self.app_package) / relative).resolve()
        if not path.is_relative_to(self.app_package.resolve()):
            raise RenderError(f"{relative}: path escapes appPackage/")
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise RenderError(f"{relative}: file not found") from exc
        try:
            data = json.loads(self.substitute(raw))
        except json.JSONDecodeError as exc:
            raise RenderError(f"{relative}: invalid JSON at line {exc.lineno} column {exc.colno}: {exc.msg}") from exc
        return self._inline_files(data, path.parent)

    def substitute(self, text: str) -> str:
        def replace(match: re.Match[str]) -> str:
            name = match.group(1)
            if name in self.env:
                return self.env[name]
            self.unresolved.add(name)
            return match.group(0)

        return ENV_REF.sub(replace, text)

    def _inline_files(self, value: Any, base: Path) -> Any:
        if isinstance(value, dict):
            return {k: self._inline_files(v, base) for k, v in value.items()}
        if isinstance(value, list):
            return [self._inline_files(v, base) for v in value]
        if isinstance(value, str) and (match := FILE_REF.match(value)):
            target = (base / match.group(1)).resolve()
            if not target.is_relative_to(self.app_package.resolve()) or not target.is_file():
                raise RenderError(f"$[file('{match.group(1)}')]: file not found in appPackage/")
            return self.substitute(target.read_text(encoding="utf-8")).strip()
        return value


def parse_env(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values
