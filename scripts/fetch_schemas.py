"""Download the JSON schemas the validator checks against into schemas/.

The schemas are published at developer.microsoft.com/json-schemas and mirrored in the MIT-licensed
github.com/microsoft/json-schemas repo, which is what we fetch from. They're vendored, not fetched at
validation time, so CI is deterministic and a schema update shows up as a reviewable diff.

    python scripts/fetch_schemas.py
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

MIRROR = "https://raw.githubusercontent.com/microsoft/json-schemas/main"
SCHEMAS = {
    "app-manifest-v1.31.schema.json": "teams/v1.31/MicrosoftTeams.schema.json",
    "declarative-agent-v1.9.schema.json": "copilot/declarative-agent/v1.9/schema.json",
    "plugin-v2.4.schema.json": "copilot/plugin/v2.4/schema.json",
}
OUT = Path(__file__).resolve().parents[1] / "schemas"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, path in SCHEMAS.items():
        with urllib.request.urlopen(f"{MIRROR}/{path}", timeout=30) as response:
            data = json.load(response)  # parse to fail loudly on an HTML error page
        (OUT / name).write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n")
        print(f"{name}  <-  {path}")


if __name__ == "__main__":
    main()
