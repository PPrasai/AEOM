#!/usr/bin/env python3
"""lint_frontmatter — validate AEOM artifact front-matter deterministically.

Usage:
    python lint_frontmatter.py <artifact.md> [<artifact.md> ...] [--json]

Checks per file:
  1. Front-matter block present and parses as YAML.
  2. Validates against schemas/artifact_frontmatter.schema.json.
  3. artifact_id prefix matches artifact_type (PO- for product_overview, etc.).
  4. artifact_id embeds the project slug.
  5. depends_on contains no self-reference and no duplicates.

Note: master molds in aeom/templates/ intentionally fail (empty ids) — lint
instantiated project artifacts, not the molds.

Exit code: 0 all pass, 1 any failure.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

import jsonschema


def lint_file(path: Path, schema, results: list[dict]) -> None:
    tag = str(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        results.append({"level": "FAIL", "msg": f"{tag}: unreadable: {e}"})
        return

    fm, _, _ = lib.split_frontmatter(text)
    if fm is None:
        results.append({"level": "FAIL", "msg": f"{tag}: no front-matter block"})
        return

    validator = jsonschema.Draft7Validator(schema)
    errors = sorted(validator.iter_errors(fm), key=lambda e: list(e.path))
    for e in errors:
        loc = ".".join(str(p) for p in e.path) or "<root>"
        results.append({"level": "FAIL", "msg": f"{tag}: {loc}: {e.message}"})
    if errors:
        return

    aid, atype = fm["artifact_id"], fm["artifact_type"]
    want_prefix = lib.TYPE_PREFIX.get(atype)
    if want_prefix and not aid.startswith(want_prefix + "-"):
        results.append({"level": "FAIL",
                        "msg": f"{tag}: artifact_id '{aid}' must start with '{want_prefix}-' for type '{atype}'"})
    project_slug = fm["project"].lower().replace(" ", "-")
    if project_slug and f"-{project_slug}-" not in aid:
        results.append({"level": "WARN",
                        "msg": f"{tag}: artifact_id '{aid}' does not embed project slug '{project_slug}'"})
    deps = fm.get("depends_on", [])
    if aid in deps:
        results.append({"level": "FAIL", "msg": f"{tag}: artifact depends_on itself"})
    if len(deps) != len(set(deps)):
        results.append({"level": "FAIL", "msg": f"{tag}: duplicate entries in depends_on"})

    if not any(r["level"] == "FAIL" and r["msg"].startswith(tag) for r in results):
        results.append({"level": "OK", "msg": f"{tag}: front-matter valid "
                        f"(id={aid}, state={fm['state']}, tier={fm['risk_tier']}, v{fm['version']})"})


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    files = [a for a in argv if not a.startswith("--")]
    if not files:
        print(__doc__)
        return 1
    schema = lib.load_frontmatter_schema()
    results: list[dict] = []
    for f in files:
        lint_file(Path(f), schema, results)
    return lib.report(results, as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
