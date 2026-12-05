import json
import zipfile
from pathlib import Path

import pytest

from agentpkg.package import build_package
from agentpkg.validate import validate_project

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["mcp-plugin", "rest-plugin"])
def test_package_is_resolved_and_reproducible(name, tmp_path):
    _, validator = validate_project(ROOT / "agents" / name)
    first, second = tmp_path / "a.zip", tmp_path / "b.zip"
    build_package(validator, first)
    build_package(validator, second)
    assert first.read_bytes() == second.read_bytes()

    with zipfile.ZipFile(first) as zf:
        names = set(zf.namelist())
        assert {"manifest.json", "declarativeAgent.json", "ai-plugin.json", "color.png", "outline.png"} <= names
        assert not any(n.startswith(("env/", "build/")) or n == "instruction.txt" for n in names)
        for member in names - {"color.png", "outline.png"}:
            assert "${{" not in zf.read(member).decode(), member
        agent = json.loads(zf.read("declarativeAgent.json"))
        assert agent["instructions"].startswith("You are Azure Pricing Advisor")


def test_mcp_package_pins_tools_file():
    _, validator = validate_project(ROOT / "agents/mcp-plugin")
    assert "mcp-tools.json" in validator.files
