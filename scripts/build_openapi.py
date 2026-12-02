#!/usr/bin/env python3
"""Export the complete offline design; build() remains the runtime-only contract.

Run python3 scripts/build_openapi.py, then scripts/build_swagger_ui.py.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_JSON = ROOT / "docs/18_pathfinder_openapi.json"
OUT_YAML = ROOT / "docs/18_pathfinder_openapi.yaml"


def build() -> dict:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from pathfinder.api.main import app

    return copy.deepcopy(app.openapi())


def build_design() -> dict:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts.openapi_design import compose

    return compose(build())


def _render_yaml(spec: dict) -> str:
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("PyYAML is required to export/check both design artifacts") from exc
    return yaml.safe_dump(spec, sort_keys=False, width=110, allow_unicode=True)


def main(check: bool = False) -> None:
    spec = build_design()
    outputs = {OUT_JSON: json.dumps(spec, indent=2, ensure_ascii=False) + "\n",
               OUT_YAML: _render_yaml(spec)}
    for path, rendered in outputs.items():
        if check:
            if not path.exists() or path.read_text(encoding='utf-8') != rendered:
                print(f"DRIFT: {path.name} missing or stale - run: python3 scripts/build_openapi.py")
                raise SystemExit(1)
        else:
            path.write_text(rendered, encoding='utf-8')
            print(f"wrote {path.name} ({path.stat().st_size // 1024} KB)")
    if check:
        print("offline design contract up to date")


if __name__ == "__main__":
    main(check="--check" in sys.argv[1:])
