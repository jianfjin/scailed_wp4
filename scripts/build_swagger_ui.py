#!/usr/bin/env python3
"""Build/check a self-contained, read-only Swagger UI for the complete design.

python scripts/build_swagger_ui.py [swagger-ui-bundle.js swagger-ui.css]
python scripts/build_swagger_ui.py --check  # no cache or network needed
"""
import argparse
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs/18_pathfinder_openapi.json"
OUT = ROOT / "docs/18_pathfinder_swagger.html"
CACHE = Path(__file__).resolve().parent / ".cache"


def assets(paths=()):
    if paths:
        return tuple(Path(path).read_text(encoding='utf-8') for path in paths)
    CACHE.mkdir(exist_ok=True)
    js_p, css_p = CACHE / "swagger-ui-bundle.js", CACHE / "swagger-ui.css"
    if not (js_p.exists() and css_p.exists()):
        ua = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/131.0"}
        for name, path in (("swagger-ui-bundle.js", js_p), ("swagger-ui.css", css_p)):
            if not path.exists():
                req = urllib.request.Request("https://unpkg.com/swagger-ui-dist@5/" + name, headers=ua)
                path.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    return js_p.read_text(encoding='utf-8'), css_p.read_text(encoding='utf-8')


def _vendor(html: str, kind: str) -> str:
    start = f"/* BEGIN SWAGGER_UI_VENDOR_{kind} */\n"
    end = f"\n/* END SWAGGER_UI_VENDOR_{kind} */"
    if html.count(start) != 1 or html.count(end) != 1:
        raise ValueError(f"Missing or duplicate {kind} vendor boundary")
    before, _, remaining = html.partition(start)
    payload, _, after = remaining.partition(end)
    if not payload.strip() or end in before or start in after:
        raise ValueError(f"Malformed {kind} vendor boundary")
    return payload


def render(spec: dict, js: str, css: str) -> str:
    # Escape script terminators and JavaScript line separators in source excerpts.
    data = json.dumps(spec, ensure_ascii=False).replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>SCAILED Pathfinder — MS4.1 v0.3 Complete Design (Read-only)</title>
<style>/* BEGIN SWAGGER_UI_VENDOR_CSS */
{css}
/* END SWAGGER_UI_VENDOR_CSS */</style>
<style>
body{{margin:0;background:#fafafa}}
.design-notice{{background:#163b67;color:#fff;padding:18px 24px;font:15px/1.6 system-ui}}
.design-notice h1{{font-size:21px;margin:0 0 8px}}
.design-notice p{{margin:5px 0;max-width:1100px}}
.design-notice code{{overflow-wrap:anywhere}}
.design-notice a{{color:#d5e8ff}}
.swagger-ui .info a[href="https://offline.invalid/18_pathfinder_openapi.json"]{{display:none}}
.swagger-ui .opblock{{overflow-x:auto}}
.swagger-ui .opblock-summary-path{{overflow-wrap:anywhere;word-break:break-word}}
@media(max-width:600px){{.design-notice{{padding:14px}}.swagger-ui .opblock-summary{{flex-wrap:wrap}}}}
</style></head>
<body>
<header class="design-notice">
<h1>SCAILED Pathfinder — MS4.1 v0.3 Complete Design · Read-only</h1>
<p>Implemented runtime operations and <strong>[PLANNED]</strong> methodology operations are shown together.
Planned operations are design proposals and are not registered by the running service.
This offline page disables all API execution. Use the running service’s <code>/docs</code> for implemented calls.</p>
<p>Source: <code>MS4.1_Draft_Monitoring_Evaluation_Guidelines_v0.3.docx</code> ·
profile <code>ms41-v0.3-draft</code> · catalogue <code>ms41-v0.3-draft</code>.
Methodology examples are constructed, not observed software output. Method adoption, upstream confirmations,
formal targets and maturity scoring remain pending. The frozen source index is embedded in the specification.</p>
<p><a href="18_pathfinder_openapi.json">OpenAPI JSON</a> · <a href="18_pathfinder_openapi.yaml">OpenAPI YAML</a></p>
</header>
<div id="swagger-ui"></div>
<script>/* BEGIN SWAGGER_UI_VENDOR_JS */
{js}
/* END SWAGGER_UI_VENDOR_JS */</script>
<script>
const SPEC = {data};
window.ui = SwaggerUIBundle({{ spec: SPEC, dom_id: "#swagger-ui", deepLinking: true,
 supportedSubmitMethods: [], tryItOutEnabled: false, showExtensions: true, validatorUrl: null,
 presets: SwaggerUIBundle.presets.apis, layout: "BaseLayout", filter: true, docExpansion: "list",
 onComplete: () => {{
   if (window.location.protocol === "file:") {{
     // Swagger's OAS 3.1 resolver needs an HTTP base for inline file documents; this only sets identity, without fetching.
     window.ui.specActions.updateUrl("https://offline.invalid/18_pathfinder_openapi.json");
     window.ui.oas3Actions.setSelectedServer("http://localhost:8000");
   }}
 }} }});
</script></body></html>"""


def main(check: bool = False, asset_paths=()) -> None:
    if check:
        if not OUT.exists():
            raise SystemExit(f"DRIFT: {OUT.name} is missing")
        current = OUT.read_text(encoding='utf-8')
        js, css = _vendor(current, 'JS'), _vendor(current, 'CSS')
    else:
        js, css = assets(asset_paths)
    spec = json.loads(SPEC.read_text(encoding='utf-8'))
    rendered = render(spec, js, css)
    if check:
        if current != rendered:
            raise SystemExit(f"DRIFT: {OUT.name} is stale - run: python3 scripts/build_swagger_ui.py")
        print("offline Swagger wrapper and embedded design up to date (vendor payloads reused)")
    else:
        OUT.write_text(rendered, encoding='utf-8')
        print(f"wrote {OUT.name} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('assets', nargs='*', metavar='ASSET')
    args = parser.parse_args()
    if len(args.assets) not in (0, 2) or (args.check and args.assets):
        parser.error('provide both JS/CSS paths, or --check without asset paths')
    main(check=args.check, asset_paths=args.assets)
