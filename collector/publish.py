"""Stage content-addressed cohort documents; commit the manifest last."""

import fcntl
import gzip
import hashlib
import json
import os
import tempfile
from datetime import timedelta
from pathlib import Path

from .media import matrix, pooled, releases
from .metrics import summarize
from .normalize import membership, number
from .providers import now
from .schedule import CUTOFF, FIRST, calendar
from .store import connect, insert
from .tick import HOURS, PUBLIC, STATE, instant


def encode(doc):
    return (
        json.dumps(doc, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)
        + "\n"
    ).encode()


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def select(db, query, args=()):
    return [dict(row) for row in db.execute(query, args)]


def publish(db, state, public, stamp=None):
    stamp = stamp or now()
    seal = public / "seals" / "20261213T1200Z.json"
    if instant(stamp) >= CUTOFF and seal.exists():
        if sha(seal.read_bytes()) != sha((public / "manifest.json").read_bytes()):
            raise ValueError("Final release manifest differs from its sealed copy")
        return
    public.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=public.parent) as tmp, db:
        stage = Path(tmp)
        hashes, cohorts, briefs, pool_index = {}, [], [], {}

        infos, embeds, documents = {}, {}, []

        def embed_write(path, blob):
            embeds[path] = blob

        def write(path, blob):
            target = stage / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
            hashes[path] = sha(blob)
            return path

        def put(path, doc):
            return write(path, encode(doc))

        events = select(db, "SELECT * FROM fetch_event ORDER BY id")
        candles = {}
        for e in events:
            path = "sources/" + str(e["id"]) + ".json"
            src = dict(e, field_path="data[].attributes.reserve_in_usd")
            if e["kind"] == "ohlcv" and not e["error_class"]:
                raw = gzip.decompress(
                    (state / "raw" / (e["body_sha256"] + ".json.gz")).read_bytes()
                )
                if sha(raw) != e["body_sha256"]:
                    raise ValueError("Raw OHLCV digest mismatch")
                series = json.loads(raw)["data"]["attributes"]["ohlcv_list"]
                addr = e["sanitized_url"].split("/pools/")[1].split("/")[0]
                candles[addr] = dict(
                    fetch_id=e["id"],
                    values=sorted(
                        [
                            row
                            for row in series
                            if isinstance(row, list)
                            and len(row) == 6
                            and all(number(x) is not None for x in row)
                        ]
                    )[:5],
                )
                src["field_path"] = "data.attributes.ohlcv_list"
            src["readings"] = select(
                db,
                "SELECT address,read_status,reserve_usd FROM observation WHERE fetch_id=? ORDER BY address",
                (e["id"],),
            )
            put(path, src)
        for c in select(
            db, "SELECT * FROM cohort WHERE t0 IS NOT NULL ORDER BY t0 DESC"
        ):
            cid = c["id"]
            members = select(
                db,
                "SELECT * FROM member WHERE cohort_id=? ORDER BY rank_in_response",
                (cid,),
            )
            if (
                c["N"] != len(members)
                or membership(m["address"] for m in members) != c["membership_sha"]
                or c["raw_count"] != c["N"] + c["invalid_count"] + c["duplicate_count"]
            ):
                raise ValueError("Frozen cohort failed reconciliation")
            for m in members:
                m["observations"] = select(
                    db,
                    "SELECT * FROM observation WHERE cohort_id=? AND address=? ORDER BY observed_at,attempt_id",
                    (cid, m["address"]),
                )
                try:
                    m["creation_lag_seconds"] = (
                        instant(c["t0"]) - instant(m["created_at"])
                    ).total_seconds()
                except (TypeError, ValueError):
                    m["creation_lag_seconds"] = None
                baseline = m["baseline_r_usd"]
                for obs in m["observations"]:
                    current = obs["reserve_usd"]
                    obs["change_pct"] = (
                        100 * (current / baseline - 1)
                        if baseline is not None and baseline > 0 and current is not None
                        else None
                    )
                m["ohlcv"] = candles.get(m["address"])
            windows = {}
            for h in (0, *HOURS):
                target = instant(c["t0"]) + timedelta(hours=h)
                close = target + timedelta(minutes=10 if h else 0)
                outcomes = []
                for m in members:
                    attempts = [
                        o
                        for o in m["observations"]
                        if o["h"] == h and target <= instant(o["observed_at"]) <= close
                    ]
                    valid = next(
                        (o for o in attempts if o["read_status"] == "ok"), None
                    )
                    outcomes.append(
                        (m["baseline_r_usd"], valid["reserve_usd"] if valid else None)
                    )
                mature = (
                    instant(stamp) >= close
                    or all(b is not None for _, b in outcomes)
                    and instant(stamp) >= target
                )
                w = dict(
                    target_at=target.isoformat(),
                    closes_at=close.isoformat(),
                    status="mature" if mature else "pending",
                    summaries=[],
                )
                windows[h] = w
                if not mature:
                    continue
                as_of = min(instant(stamp), close).isoformat()
                for T in (500, 1000, 5000):
                    for universe in ("all", "baseline_above"):
                        values = summarize(outcomes, T, universe)
                        source_hash = sha(
                            encode([c["membership_sha"], h, T, universe, outcomes])
                        )
                        existing = db.execute(
                            "SELECT * FROM summary WHERE cohort_id=? AND h=? AND T=? AND universe=? AND source_hash=?",
                            (cid, h, T, universe, source_hash),
                        ).fetchone()
                        if existing:
                            result = dict(existing)
                        else:
                            revision = db.execute(
                                "SELECT coalesce(max(version),0)+1 FROM summary WHERE cohort_id=? AND h=? AND T=? AND universe=?",
                                (cid, h, T, universe),
                            ).fetchone()[0]
                            result = dict(
                                cohort_id=cid,
                                h=h,
                                T=T,
                                universe=universe,
                                version=revision,
                                as_of=as_of,
                                source_hash=source_hash,
                                **values,
                            )
                            insert(db, "summary", result)
                        rid = f"{cid}-{h}-{T}-{universe}-r{result['version']}"
                        w["summaries"].append(dict(result, revision=rid))
                        if result["N"]:
                            put(
                                f"briefs/{rid}.json",
                                dict(
                                    result,
                                    revision=rid,
                                    provider=c["provider"],
                                    t0=c["t0"],
                                    membership_sha=c["membership_sha"],
                                ),
                            )
                            briefs.append(rid)
            doc = dict(c, members=members, windows=windows)
            documents.append(doc)
            infos[cid] = releases(doc, state, stage, events, write, embed_write, stamp)
            version = sha(encode(doc))[:20]
            path = put(f"cohorts/{cid}-{version}.json", doc)
            put(f"cohorts/{cid}.json", doc)
            pool_index.update({m["address"]: path for m in members})
            cohorts.append(
                dict(
                    id=cid,
                    path=path,
                    source_mode=c["provider"].removeprefix("cg-"),
                    discovery_provider=c["provider"],
                    delay_seconds=(
                        instant(c["t0"]) - instant(c["scheduled_at"])
                    ).total_seconds(),
                    t0=c["t0"],
                    mature_1h=windows[1]["status"] == "mature",
                )
            )
        aliases = {f"cohorts/{c['id']}.json" for c in cohorts}
        modes = sorted({c["source_mode"] for c in cohorts})
        manifest = dict(
            version=1,
            source_mode=modes[0] if len(modes) == 1 else "mixed" if modes else None,
            source_modes=modes,
            phase2=dict(
                cohorts=infos,
                matrix=matrix(infos, stamp),
                totals=pooled(documents, infos),
            ),
            metric_version="1.0",
            generated_at=stamp,
            stale_after_minutes=15,
            cohorts=cohorts,
            pool_index=pool_index,
            briefs=briefs,
            hashes={k: v for k, v in hashes.items() if k not in aliases},
            missed=[
                r["id"]
                for r in select(db, "SELECT id FROM cohort WHERE status='missed'")
            ],
            last_success=next(
                (e["response_at"] for e in reversed(events) if not e["error_class"]),
                None,
            ),
            errors=sum(bool(e["error_class"]) for e in events),
        )
        statuses = [
            status for info in infos.values() for status in info["windows"].values()
        ]
        pilot_times = [
            FIRST.replace(second=20, microsecond=0) + timedelta(hours=1, minutes=m)
            for m in (0, 5, 10)
        ]
        next_run = next(
            (t for t in sorted(calendar() + pilot_times) if t > instant(stamp)), None
        )
        manifest["phase2"]["operations"] = dict(
            scheduled_cutoff=CUTOFF.isoformat(),
            next_tick=next_run.isoformat() if next_run else None,
            completed_windows=statuses.count("closed"),
            missed_windows=statuses.count("missed"),
            last_error=next(
                (
                    dict(reason=e["error_class"], at=e["response_at"])
                    for e in reversed(events)
                    if e["error_class"]
                ),
                None,
            ),
        )
        put("manifest.json", manifest)
        for name, digest in hashes.items():
            if sha((stage / name).read_bytes()) != digest:
                raise ValueError("Publication failed hash validation")
        db.commit()
        embed_root = (
            public.parent.parent / "embed" if public.name == "v1" else public / "embed"
        )
        for name, blob in embeds.items():
            dest = embed_root / "cohort" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
                f.write(blob)
            os.replace(f.name, dest)
            dest.chmod(0o644)
        if (public / "manifest.json").exists():
            backup = state / "previous-manifest.json"
            backup.write_bytes((public / "manifest.json").read_bytes())
        for name in hashes:
            path = public / name
            path.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / name, path)

        if instant(stamp) >= CUTOFF:
            seal.parent.mkdir(exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=seal.parent, delete=False) as f:
                f.write((public / "manifest.json").read_bytes())
            os.replace(f.name, seal)
            seal.chmod(0o644)
        with (state / "publication-log.jsonl").open("a") as log:
            log.write(
                json.dumps(
                    dict(
                        utc=stamp,
                        sha256=hashes["manifest.json"],
                        last_success=manifest["last_success"],
                        **manifest["phase2"]["operations"],
                    )
                )
                + "\n"
            )


if __name__ == "__main__":
    STATE.mkdir(exist_ok=True)
    with (STATE / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        publish(connect(STATE), STATE, PUBLIC)
