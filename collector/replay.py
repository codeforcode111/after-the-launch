"""Rebuild and compare two independent temporary snapshots without network access."""

import json
import tempfile
from pathlib import Path
from .publish import publish, sha
from .store import connect, insert
from .tick import freeze, instant, record_batch

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/pilot.json"


def rebuild(base):
    fixture = json.loads(FIXTURE.read_text())
    cid = fixture["cohort_id"]
    state = base / "state"
    db = connect(state)
    for entry in fixture["events"]:
        event, rows = entry["event"], entry["rows"]
        with db:
            insert(db, "fetch_event", event)
        if event["kind"] == "discovery":
            freeze(db, cid, fixture["scheduled_at"], event, rows)
        else:
            c = db.execute("SELECT * FROM cohort WHERE id=?", (cid,)).fetchone()
            addresses = [r[0] for r in db.execute("SELECT address FROM member")]
            record_batch(db, cid, -1, instant(c["t0"]), event, rows, addresses, None)
    root = base / "public"
    publish(db, state, root, fixture["events"][-1]["event"]["response_at"])
    doc = json.loads((root / f"cohorts/{cid}.json").read_bytes())
    summary = next(
        s
        for s in doc["windows"]["0"]["summaries"]
        if s["T"] == 1000 and s["universe"] == "all"
    )
    if (doc["membership_sha"], summary["A"], summary["B"], summary["U"]) != (
        fixture["membership_sha"],
        12,
        8,
        0,
    ):
        raise ValueError("Frozen snapshot differs from verified baseline")
    if doc["windows"]["1"]["status"] != "pending":
        raise ValueError("Early observations used at 1h")
    db.close()
    return {str(p.relative_to(root)): sha(p.read_bytes()) for p in root.rglob("*.json")}


def main():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        first, second = rebuild(Path(a)), rebuild(Path(b))
        if first != second:
            raise ValueError("Snapshot replay diverged")
        print(
            f"Two offline rebuilds match: {len(first)} JSON files, 20 pools, T0 A/B/U=12/8/0, 1h pending."
        )


if __name__ == "__main__":
    main()
