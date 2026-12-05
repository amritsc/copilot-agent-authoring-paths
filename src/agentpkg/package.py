"""Build the app package zip the way the toolkit does: resolved JSON plus the referenced files only."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from .validate import Validator

# Fixed timestamp so the same inputs always produce a byte-identical zip.
EPOCH = (2026, 1, 1, 0, 0, 0)


def build_package(validator: Validator, out: Path) -> list[str]:
    project = validator.project
    out.parent.mkdir(parents=True, exist_ok=True)
    names = sorted(validator.files)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            if name.endswith(".json"):
                payload = json.dumps(project.read_json(name), indent=2, ensure_ascii=False).encode()
            elif name.endswith((".yaml", ".yml", ".txt")):
                # The toolkit resolves ${{VAR}} in OpenAPI documents too (e.g. servers[0].url).
                payload = project.substitute((project.app_package / name).read_text(encoding="utf-8")).encode()
            else:
                payload = (project.app_package / name).read_bytes()
            info = zipfile.ZipInfo(name, date_time=EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, payload)
    return names
