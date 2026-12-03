"""Verify file hashes and independently recalculate a fixed report from its CSVs."""

import csv
import hashlib
import io
import json
import sys
import zipfile

from .normalize import membership, number


def verify(source):
    with zipfile.ZipFile(source) as z:
        meta = json.loads(z.read("manifest.json"))
        paths = [f["path"] for f in meta["files"]]
        h = meta["h"]
        expected = {
            "cohort_t0.csv",
            f"cohort_t{h}h.csv",
            "rpc_null_check.json",
            "sources.json",
            "summary.json",
        }
        if (
            set(paths) != expected
            or len(paths) != len(expected)
            or sorted(z.namelist()) != sorted([*expected, "manifest.json"])
        ):
            raise ValueError("Invalid archive entries")
        for f in meta["files"]:
            blob = z.read(f["path"])
            if (
                len(blob) != f["bytes"]
                or hashlib.sha256(blob).hexdigest() != f["sha256"]
            ):
                raise ValueError("File digest or length mismatch")

        def table(name):
            rows = list(csv.DictReader(io.StringIO(z.read(name).decode())))
            by_address = {r["address"]: r for r in rows}
            if len(by_address) != len(rows):
                raise ValueError("Duplicate address")
            return by_address

        base = table("cohort_t0.csv")
        visit = table(f"cohort_t{h}h.csv")
        if base.keys() != visit.keys() or membership(base) != meta["membership_sha"]:
            raise ValueError("Membership mismatch")
        card = json.loads(z.read("summary.json"))
        if any(
            card[k] != meta[k]
            for k in ("revision", "cohort_id", "h", "T", "universe", "membership_sha")
        ):
            raise ValueError("Report identity mismatch")
        t = meta["T"]
        values = [
            number(visit[a]["reserve_usd"])
            for a in base
            if meta["universe"] == "all" or (number(base[a]["reserve_usd"]) or 0) >= t
        ]
        n = len(values)
        u = values.count(None)
        a = sum(v is not None and v >= t for v in values)
        for k, v in dict(
            N=n,
            A=a,
            B=n - u - a,
            U=u,
            lower=a / n if n else None,
            upper=(a + u) / n if n else None,
            width_pp=100 * u / n if n else None,
        ).items():
            if card[k] != v:
                raise ValueError("Recount mismatch: " + k)
        return card


if __name__ == "__main__":
    print(verify(sys.argv[1])["revision"], "verified")
