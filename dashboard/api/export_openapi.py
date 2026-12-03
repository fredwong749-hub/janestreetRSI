"""Write the OpenAPI schema to dashboard/api/openapi.json (the shared contract with dashboard/web).

    uv run python -m dashboard.api.export_openapi          # write
    uv run python -m dashboard.api.export_openapi --check  # exit 1 if the committed file is stale
"""
from __future__ import annotations

import json
import sys

from dashboard.api.main import app, openapi_path


def render() -> str:
    return json.dumps(app.openapi(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text, p = render(), openapi_path()
    if "--check" in argv:
        ok = p.is_file() and p.read_text() == text
        print("openapi.json up to date" if ok else "openapi.json is STALE: run uv run python -m dashboard.api.export_openapi")
        return 0 if ok else 1
    p.write_text(text)
    print(f"wrote {p} ({len(text):,} bytes, {len(app.openapi()['paths'])} paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
