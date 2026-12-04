"""Shared helpers for AEOM deterministic tooling.

Design rule: same inputs -> same verdict. No network, no randomness, no reasoning.
Dependencies: pyyaml, jsonschema  (pip install pyyaml jsonschema)
"""
from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

import yaml

# Windows consoles/pipes default to cp1252, which cannot encode some characters the
# harness prints (→, ✓). Never crash on output encoding.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:  # noqa: BLE001
        pass

FM_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.S)

TYPE_PREFIX = {
    "vision": "VIS",
    "product_overview": "PO",
    "feasibility_matrix": "FM",
    "architecture_spec": "AS",
    "specification": "SPEC",
    "contract": "CON",
    "trade_off_record": "TOR",
    "discovery": "DIS",
    "spike_report": "SPK",
    "aeom_improvement_proposal": "AIP",
    "acceptance_suite": "ACC",           # AIP-aeom-core-007
}

TEMPLATE_FOR_TYPE = {
    "vision": "VISION.md",
    "product_overview": "PRODUCT_OVERVIEW.md",
    "feasibility_matrix": "FEASIBILITY_MATRIX.md",
    "architecture_spec": "ARCHITECTURE_SPEC.md",
    "trade_off_record": "TRADE_OFF_RECORD.md",
    "discovery": "DISCOVERY_LOG.md",
    "spike_report": "SPIKE_REPORT.md",
    "contract": "CONTRACT.md",           # AIP-aeom-core-005
    "specification": "SPECIFICATION.md",  # AIP-aeom-core-005
    "acceptance_suite": "ACCEPTANCE_SUITE.md",  # AIP-aeom-core-007
}

# States in which knowledge is settled (state-machine invariant 4).
SETTLED = {"frozen", "implemented", "verified"}
# States in which an artifact's text is immutable outside change_requested.
IMMUTABLE = {"frozen", "implemented", "verified", "superseded", "rejected"}

CAP_RE = re.compile(r"\bCAP-\d{2,}\b")


def aeom_root() -> Path:
    """The aeom/ workspace this script lives in."""
    return Path(__file__).resolve().parent.parent


def load_json(path: Path | str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_state_machine():
    return load_json(aeom_root() / "schemas" / "artifact_state_machine.json")


def load_frontmatter_schema():
    return load_json(aeom_root() / "schemas" / "artifact_frontmatter.schema.json")


def load_ledger_schema():
    return load_json(aeom_root() / "schemas" / "state_ledger.schema.json")


def split_frontmatter(text: str):
    """Return (frontmatter_dict_or_None, raw_frontmatter_str, body)."""
    m = FM_RE.match(text)
    if not m:
        return None, "", text
    return yaml.safe_load(m.group(1)), m.group(1), text[m.end():]


def set_frontmatter_scalar(text: str, key: str, value: str) -> str:
    """Surgically replace a top-level scalar in the front-matter block,
    preserving comments and layout. Raises if the key line is absent."""
    m = FM_RE.match(text)
    if not m:
        raise ValueError("no front-matter block")
    fm_raw = m.group(1)
    pattern = re.compile(rf"^({re.escape(key)}:)([^\n#]*?)(\s*#.*)?$", re.M)
    if not pattern.search(fm_raw):
        raise ValueError(f"front-matter key not found: {key}")
    new_fm = pattern.sub(lambda mm: f"{mm.group(1)} {value}{mm.group(3) or ''}", fm_raw, count=1)
    return text[: m.start(1)] + new_fm + text[m.end(1):]


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def find_ledger(start: Path) -> Path | None:
    """Walk up from an artifact path to the project's .aeom/ledger.json."""
    p = start.resolve()
    for parent in [p] + list(p.parents):
        cand = parent / ".aeom" / "ledger.json"
        if cand.exists():
            return cand
        if parent.name == ".aeom" and (parent / "ledger.json").exists():
            return parent / "ledger.json"
    return None


def bump(version: str, part: str) -> str:
    major, minor, patch = (int(x) for x in version.split("."))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def report(results: list[dict], as_json: bool) -> int:
    """Print results; return exit code (0 iff no FAIL)."""
    failed = [r for r in results if r["level"] == "FAIL"]
    if as_json:
        print(json.dumps({"pass": not failed, "results": results}, indent=2))
    else:
        for r in results:
            print(f"{r['level']}: {r['msg']}")
        print("RESULT:", "PASS" if not failed else f"FAIL ({len(failed)} finding(s))")
    return 0 if not failed else 1


def die(msg: str) -> "NoReturn":
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Build-loop helpers (AIP-aeom-core-006/007/008). Still deterministic: no
# network, no randomness. (check_fixtures.py capture is the one networked
# command and lives outside this module.)
# ---------------------------------------------------------------------------

def find_project_dir(start: Path) -> Path | None:
    """Walk up from any path to the product project root (dir holding .aeom/project.json)."""
    p = Path(start).resolve()
    for parent in [p] + list(p.parents):
        if (parent / ".aeom" / "project.json").exists():
            return parent
    return None


def latest_states(entries: list[dict]) -> dict[str, str]:
    out: dict[str, str] = {}
    for e in entries:
        out[e["artifact_id"]] = e["to_state"]
    return out


def project_ledger(proj: Path) -> dict:
    return load_json(proj / ".aeom" / "ledger.json")


def iter_artifacts(proj: Path):
    """Yield (path, frontmatter) for every artifact .md under <proj>/.aeom."""
    for md in sorted((proj / ".aeom").rglob("*.md")):
        try:
            fm, _, _ = split_frontmatter(md.read_text(encoding="utf-8"))
        except Exception:
            continue
        if fm and isinstance(fm, dict) and fm.get("artifact_id"):
            yield md, fm


def artifacts_by_type(proj: Path, atype: str) -> list[tuple[Path, dict]]:
    return [(p, fm) for p, fm in iter_artifacts(proj) if fm.get("artifact_type") == atype]


def canonical_hash(obj) -> str:
    import hashlib
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def build_config_path(proj: Path) -> Path:
    return proj / ".aeom" / "build.json"


def load_build_config(proj: Path) -> dict | None:
    p = build_config_path(proj)
    return load_json(p) if p.exists() else None


def evidence_dir(proj: Path) -> Path:
    d = proj / ".aeom" / "evidence"
    d.mkdir(parents=True, exist_ok=True)
    return d


def stamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def validate_against(schema_name: str, instance) -> list[str]:
    """Validate instance against aeom/schemas/<schema_name>; return error strings."""
    import jsonschema
    schema = load_json(aeom_root() / "schemas" / schema_name)
    # Our $id values are repo-relative labels, not URLs; drop them so local "#/…" refs
    # resolve in-document on every jsonschema version (3.x tries to fetch them).
    schema.pop("$id", None)
    # validator_for picks the newest draft the installed jsonschema supports (older
    # installs lack Draft202012Validator; our schemas only use draft-7 keywords).
    cls = jsonschema.validators.validator_for(schema, default=jsonschema.Draft7Validator)
    v = cls(schema)
    return [f"{'/'.join(str(x) for x in e.absolute_path) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(instance), key=lambda e: list(e.absolute_path))]
