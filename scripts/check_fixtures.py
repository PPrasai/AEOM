#!/usr/bin/env python3
"""check_fixtures — prove every external dependency's shape with a REAL captured response.

Implements AIP-aeom-core-008. Reads <project>/.aeom/external_deps.json
(schemas/external_deps.schema.json) and verifies each endpoint's fixture is a real
capture, not a reconstruction.

Usage:
    python check_fixtures.py validate --project <dir> [--require-schemas] [--json]
    python check_fixtures.py capture  --project <dir> --endpoint <id>
                                      [--url <full-url>] [--header 'K: V' ...] [--data '<json>']
                                      [--error] [--out <path>]

Fixture file format (written by `capture`, or by a spike script for RPC/WS):
    {"_capture": {"url": ..., "method": ..., "captured_at": <iso>, "http_status": 200,
                  "source": "check_fixtures capture" | "spike SPK-x-001" | ...,
                  "headers": {...non-secret response headers...}},
     "body": <parsed JSON or text>}

validate FAILS when:
  * the manifest is missing, invalid, or empty without a none_reason;
  * a fixture file is missing, lacks _capture/body, or is marked synthetic/reconstructed
    without a synthetic_waiver naming a FROZEN discovery;
  * a main fixture's status is not 2xx, or an error fixture's is not 4xx/5xx;
  * --require-schemas and the endpoint's runtime-schema file/symbol does not exist
    (responses must be parsed, never cast — DIS-gov-graph-005/006/007).
WARNs on captures older than 120 days and on 'unknown' limits.

`capture` is the one networked command in the harness tooling. It never stores
request headers (credentials stay out of fixtures).
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

SYNTHETIC_MARKERS = ("reconstruct", "synthetic", "hand-written", "handwritten", "made up", "guessed", "mock")
KEEP_HEADERS = ("content-type", "x-ratelimit-limit", "x-ratelimit-remaining", "ratelimit-limit",
                "ratelimit-remaining", "retry-after", "date")
STALE_DAYS = 120


def manifest_path(proj: Path) -> Path:
    return proj / ".aeom" / "external_deps.json"


def validate(proj: Path, require_schemas: bool) -> list[dict]:
    res: list[dict] = []

    def fail(m): res.append({"level": "FAIL", "msg": m})
    def warn(m): res.append({"level": "WARN", "msg": m})
    def ok(m): res.append({"level": "OK", "msg": m})

    mp = manifest_path(proj)
    if not mp.exists():
        fail(f"{mp} missing — declare external services (or none_reason) before building")
        return res
    try:
        man = lib.load_json(mp)
    except Exception as e:  # noqa: BLE001
        fail(f"{mp}: invalid JSON ({e})")
        return res
    errs = lib.validate_against("external_deps.schema.json", man)
    for e in errs:
        fail(f"schema: {e}")
    if errs:
        return res
    if not man["services"]:
        if not man.get("none_reason"):
            fail("services is empty and none_reason is missing — say why there are no external dependencies")
        else:
            ok(f"no external services: {man['none_reason']}")
        return res

    states = lib.latest_states(lib.project_ledger(proj)["entries"])
    now = datetime.datetime.now(datetime.timezone.utc)
    n_ep = 0
    for svc in man["services"]:
        if "unknown" in (svc.get("limits") or "unknown").lower():
            warn(f"{svc['service']}: rate limits unknown — make sure an error_state acceptance item covers 429/403")
        for ep in svc["endpoints"]:
            n_ep += 1
            tag = f"{svc['service']}/{ep['id']}"
            waiver = ep.get("synthetic_waiver")
            if waiver and states.get(waiver) not in lib.SETTLED:
                fail(f"{tag}: synthetic_waiver {waiver} is not a frozen discovery (state={states.get(waiver)})")
            for kind, rel in [("main", ep["fixture"])] + [("error", x) for x in ep.get("error_fixtures", [])]:
                fp = proj / rel
                if not fp.exists():
                    fail(f"{tag}: {kind} fixture missing: {rel} — capture it from the real service")
                    continue
                try:
                    fx = lib.load_json(fp)
                except Exception as e:  # noqa: BLE001
                    fail(f"{tag}: {rel} is not JSON ({e})")
                    continue
                cap = fx.get("_capture") if isinstance(fx, dict) else None
                if not cap or "body" not in fx:
                    fail(f"{tag}: {rel} has no _capture/body — provenance unknown, treat as guessed")
                    continue
                src = f"{cap.get('source', '')} {cap.get('notes', '')}".lower()
                if not cap.get("source"):
                    fail(f"{tag}: {rel} _capture.source missing — say how it was captured")
                synthetic = cap.get("synthetic") is True or any(m in src for m in SYNTHETIC_MARKERS)
                if synthetic and not waiver:
                    fail(f"{tag}: {rel} is synthetic/reconstructed (DIS-gov-graph-002 pattern). "
                         f"Capture the real response, or record a frozen Discovery and set synthetic_waiver.")
                status = cap.get("http_status")
                if ep["method"] not in {"RPC", "WS"}:
                    if not isinstance(status, int):
                        fail(f"{tag}: {rel} _capture.http_status missing")
                    elif kind == "main" and not (200 <= status < 300):
                        fail(f"{tag}: main fixture status {status} is not 2xx")
                    elif kind == "error" and status < 400:
                        fail(f"{tag}: error fixture status {status} is not 4xx/5xx")
                try:
                    ts = datetime.datetime.fromisoformat(str(cap.get("captured_at")).replace("Z", "+00:00"))
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=datetime.timezone.utc)
                    age = (now - ts).days
                    if age > STALE_DAYS:
                        warn(f"{tag}: {rel} captured {age} days ago — re-capture before the build (APIs drift)")
                except Exception:  # noqa: BLE001
                    fail(f"{tag}: {rel} _capture.captured_at missing or not ISO-8601")
            if require_schemas:
                path, _, sym = ep["schema"].partition("#")
                sp = proj / path
                if not sp.exists():
                    fail(f"{tag}: runtime schema file missing: {path}")
                elif sym and sym not in sp.read_text(encoding="utf-8", errors="replace"):
                    fail(f"{tag}: runtime schema symbol '{sym}' not found in {path}")
    if not any(r["level"] == "FAIL" for r in res):
        ok(f"{len(man['services'])} service(s), {n_ep} endpoint(s): every fixture is a real capture")
    return res


def capture(proj: Path, endpoint: str, url: str | None, headers: list[str], data: str | None,
            out: str | None, is_error: bool) -> int:
    man = lib.load_json(manifest_path(proj))
    hit = None
    for svc in man["services"]:
        for ep in svc["endpoints"]:
            if ep["id"] == endpoint:
                hit = (svc, ep)
    if not hit:
        lib.die(f"endpoint '{endpoint}' not declared in external_deps.json")
    svc, ep = hit
    if ep["method"] in {"RPC", "WS"}:
        lib.die("RPC/WS endpoints are captured by a spike script writing the same fixture format")
    full = url or (svc["base_url"].rstrip("/") + "/" + ep["path"].lstrip("/"))
    req = urllib.request.Request(full, method=ep["method"],
                                 data=data.encode("utf-8") if data else None)
    for h in headers:
        k, _, v = h.partition(":")
        req.add_header(k.strip(), v.strip())
    if data and not any(h.lower().startswith("content-type") for h in headers):
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, raw, rh = r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        status, raw, rh = e.code, e.read(), dict(e.headers or {})
    text = raw.decode("utf-8", errors="replace")
    try:
        body = json.loads(text)
    except ValueError:
        body = text
    rec = {"_capture": {"url": full, "method": ep["method"], "captured_at": lib.utc_now(),
                        "http_status": status, "source": "check_fixtures capture",
                        "request_body": json.loads(data) if data else None,
                        "headers": {k.lower(): v for k, v in rh.items() if k.lower() in KEEP_HEADERS}},
           "body": body}
    rel = out or (ep["error_fixtures"][0] if is_error and ep.get("error_fixtures") else ep["fixture"])
    dest = proj / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK: captured {ep['method']} {full} -> HTTP {status} -> {rel}")
    if not is_error and not (200 <= status < 300):
        print("WARN: non-2xx captured as a main fixture — check_fixtures validate will refuse it; "
              "re-run with --error to store it as an error fixture, and fix the request.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["validate", "capture"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--require-schemas", action="store_true")
    ap.add_argument("--endpoint")
    ap.add_argument("--url")
    ap.add_argument("--header", action="append", default=[])
    ap.add_argument("--data")
    ap.add_argument("--out")
    ap.add_argument("--error", action="store_true")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if a.command == "validate":
        return lib.report(validate(proj, a.require_schemas), a.as_json)
    if not a.endpoint:
        lib.die("capture needs --endpoint")
    return capture(proj, a.endpoint, a.url, a.header, a.data, a.out, a.error)


if __name__ == "__main__":
    sys.exit(main())
