"""agentpkg: validate and package declarative agent projects.

agentpkg validate agents/*            # exit 1 on any error
agentpkg validate --strict agents/*   # warnings fail too
agentpkg package agents/mcp-plugin    # writes agents/mcp-plugin/appPackage/build/appPackage.dev.zip
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .package import build_package
from .validate import validate_project


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agentpkg", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("command", choices=["validate", "package"])
    parser.add_argument("projects", nargs="+", type=Path)
    parser.add_argument("--env", default="dev", help="which env/.env.<name> file to resolve (default: dev)")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = parser.parse_args(argv)

    failed = False
    for root in args.projects:
        issues, validator = validate_project(root, args.env)
        errors = [i for i in issues if i.severity == "error" or args.strict]
        print(f"{root}: {len(errors)} error(s), {len(issues) - len(errors)} warning(s)")
        for issue in issues:
            print(f"  {issue}")
        if errors:
            failed = True
            continue
        if args.command == "package" and validator is not None:
            out = root / "appPackage" / "build" / f"appPackage.{args.env}.zip"
            files = build_package(validator, out)
            print(f"  packaged {len(files)} files -> {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
