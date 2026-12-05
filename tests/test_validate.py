"""The validator must pass the real agents and catch each class of mistake with a precise location."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from agentpkg.validate import png_size, validate_project

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ["mcp-plugin", "rest-plugin"]


def errors(project: Path) -> list[str]:
    issues, _ = validate_project(project)
    return [str(i) for i in issues if i.severity == "error"]


@pytest.fixture(params=AGENTS)
def agent_copy(request, tmp_path) -> Path:
    dest = tmp_path / request.param
    shutil.copytree(ROOT / "agents" / request.param, dest, ignore=shutil.ignore_patterns("build"))
    return dest


def edit_json(path: Path, mutate) -> None:
    data = json.loads(path.read_text())
    mutate(data)
    path.write_text(json.dumps(data, indent=2))


@pytest.mark.parametrize("name", AGENTS)
def test_shipped_agents_are_valid(name):
    issues, _ = validate_project(ROOT / "agents" / name)
    assert issues == [], "\n".join(map(str, issues))


def test_unknown_property_is_reported_with_its_pointer(agent_copy):
    edit_json(agent_copy / "appPackage/declarativeAgent.json", lambda d: d["capabilities"][0].update(colour="blue"))
    assert any("declarativeAgent.json#/capabilities/0" in e for e in errors(agent_copy))


def test_unsupported_schema_version(agent_copy):
    edit_json(agent_copy / "appPackage/declarativeAgent.json", lambda d: d.update(version="v1.2"))
    assert any("'v1.2' isn't vendored" in e for e in errors(agent_copy))


def test_too_many_conversation_starters(agent_copy):
    starter = {"text": "hi"}
    edit_json(agent_copy / "appPackage/declarativeAgent.json", lambda d: d.update(conversation_starters=[starter] * 13))
    assert any("#/conversation_starters" in e for e in errors(agent_copy))


def test_invalid_json_reports_line_and_column(agent_copy):
    path = agent_copy / "appPackage/manifest.json"
    path.write_text(path.read_text().replace('"version": "1.0.0",', '"version": "1.0.0"', 1))
    assert any("manifest.json: invalid JSON at line" in e for e in errors(agent_copy))


def test_missing_instruction_file(agent_copy):
    (agent_copy / "appPackage/instruction.txt").unlink()
    assert any("$[file('instruction.txt')]: file not found" in e for e in errors(agent_copy))


def test_wrong_icon_size(agent_copy):
    shutil.copy(agent_copy / "appPackage/outline.png", agent_copy / "appPackage/color.png")
    assert any("color icon must be 192x192, found 32x32" in e for e in errors(agent_copy))


def test_function_without_backing_tool_or_operation(agent_copy):
    def rename_first(d):
        d["functions"][0]["name"] = "not_a_real_tool"
        d["runtimes"][0]["run_for_functions"][0] = "not_a_real_tool"

    edit_json(agent_copy / "appPackage/ai-plugin.json", rename_first)
    assert any("'not_a_real_tool' matches no" in e for e in errors(agent_copy))


def test_function_bound_twice(agent_copy):
    edit_json(agent_copy / "appPackage/ai-plugin.json", lambda d: d["runtimes"].append(dict(d["runtimes"][0])))
    assert any("is also bound by runtime 0" in e for e in errors(agent_copy))


def test_committed_secret_is_flagged(agent_copy):
    (agent_copy / "appPackage/notes.txt").write_text('{"client_secret": "abc123def456ghi789"}')
    assert any("notes.txt: looks like a committed secret" in e for e in errors(agent_copy))


def test_unset_env_var_is_a_warning_not_an_error(agent_copy):
    env = agent_copy / "env/.env.dev"
    env.write_text("\n".join(line for line in env.read_text().splitlines() if not line.startswith(("MCP_", "API_"))))
    issues, _ = validate_project(agent_copy)
    warnings = [str(i) for i in issues if i.severity == "warning"]
    assert any("is not set" in w for w in warnings)


def test_localhost_mcp_url_is_rejected(tmp_path):
    dest = tmp_path / "mcp"
    shutil.copytree(ROOT / "agents/mcp-plugin", dest, ignore=shutil.ignore_patterns("build"))
    env = dest / "env/.env.dev"
    env.write_text(env.read_text().replace("https://azure-pricing-mcp.example.com/mcp", "https://localhost:8000/mcp"))
    assert any("localhost won't work" in e for e in errors(dest))


def test_pinned_tool_missing_input_schema(tmp_path):
    dest = tmp_path / "mcp"
    shutil.copytree(ROOT / "agents/mcp-plugin", dest, ignore=shutil.ignore_patterns("build"))
    edit_json(dest / "appPackage/mcp-tools.json", lambda d: d["tools"][0].pop("inputSchema"))
    assert any("mcp-tools.json#/tools/0: MCP tool is missing 'inputSchema'" in e for e in errors(dest))


def test_openapi_operation_without_id(tmp_path):
    dest = tmp_path / "rest"
    shutil.copytree(ROOT / "agents/rest-plugin", dest, ignore=shutil.ignore_patterns("build"))
    spec = dest / "appPackage/apiSpecificationFile/openapi.yaml"
    spec.write_text(spec.read_text().replace("operationId: estimateMonthlyCost", "x-note: removed"))
    found = errors(dest)
    assert any("POST operation has no operationId" in e for e in found)
    assert any("'estimateMonthlyCost' matches no OpenAPI operationId" in e for e in found)


def test_path_traversal_is_refused(agent_copy):
    edit_json(
        agent_copy / "appPackage/manifest.json",
        lambda d: d["copilotAgents"]["declarativeAgents"][0].update(file="../env/.env.dev"),
    )
    assert any("path escapes appPackage" in e for e in errors(agent_copy))


def test_png_size_rejects_non_png(tmp_path):
    fake = tmp_path / "x.png"
    fake.write_bytes(b"GIF89a" + b"\0" * 30)
    assert png_size(fake) is None
