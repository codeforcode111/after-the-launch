import argparse
import fcntl
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .normalize import address, membership, reading, relation
from .providers import GT, Provider, configured_access
from .schedule import PILOT, SLOTS, cohort_id
from .store import connect, insert

HOURS = (1, 6, 24)
STATE = Path("state")
PUBLIC = Path("web/public/data/v1")


def instant(stamp):
    return datetime.fromisoformat(stamp)


def freeze(db, cid, scheduled, event, rows):
    members, seen, invalid, duplicates = [], set(), 0, 0
    for rank, row in enumerate(rows, 1):
        addr = address(row)
        if not addr:
            invalid += 1
        elif (
            addr in seen
            or db.execute(
                "SELECT 1 FROM member WHERE network='solana' AND address=?", (addr,)
            ).fetchone()
        ):
            duplicates += 1
        else:
            seen.add(addr)
            members.append((rank, addr, row))
    if len(rows) > 20:
        raise ValueError("Unexpected page size")
    times = [
        r["attributes"]["pool_created_at"]
        for _, _, r in members
        if r["attributes"].get("pool_created_at")
    ]
    with db:
        insert(
            db,
            "cohort",
            dict(
                id=cid,
                network="solana",
                sample_policy_version="first-seen-v1",
                provider=event["provider"],
                scheduled_at=scheduled,
                t0=event["response_at"],
                earliest_created=min(times, default=None),
                latest_created=max(times, default=None),
                raw_count=len(rows),
                invalid_count=invalid,
                duplicate_count=duplicates,
                N=len(seen),
                membership_sha=membership(seen),
                status="frozen",
                discovery_id=event["id"],
            ),
        )
        for rank, addr, row in members:
            a = row["attributes"]
            obs = reading(row)
            insert(
                db,
                "member",
                dict(
                    cohort_id=cid,
                    address=addr,
                    network="solana",
                    rank_in_response=rank,
                    base_mint=relation(row, "base_token"),
                    quote_mint=relation(row, "quote_token"),
                    dex_id=obs["dex_id"],
                    created_at=a.get("pool_created_at"),
                    baseline_r_usd=obs["reserve_usd"],
                    baseline_evidence_id=event["id"],
                    reported_name=a.get("name"),
                ),
            )
            observe(db, cid, addr, 0, event["response_at"], event, obs)


def observe(db, cid, addr, h, target, event, obs):
    insert(
        db,
        "observation",
        dict(
            cohort_id=cid,
            address=addr,
            h=h,
            attempt_id=event["id"],
            target_at=target,
            observed_at=event["response_at"],
            fetch_id=event["id"],
            **obs,
        ),
    )


def follow(db, api, cohort, h, diagnostic=False):
    target = instant(cohort["t0"]) + timedelta(hours=max(h, 0))
    end = target + timedelta(minutes=10)
    if not diagnostic and not target <= datetime.now(UTC) <= end:
        return
    cid = cohort["id"]
    addresses = [
        r[0]
        for r in db.execute(
            """SELECT m.address FROM member m LEFT JOIN observation o
        ON o.cohort_id=m.cohort_id AND o.address=m.address AND o.h=? WHERE m.cohort_id=?
        GROUP BY m.address HAVING count(o.attempt_id)<2 AND (count(o.attempt_id)=0 OR ?) AND count(o.reserve_usd)=0""",
            (h, cid, diagnostic or datetime.now(UTC) >= target + timedelta(minutes=5)),
        )
    ]
    if not addresses:
        return
    event, rows = api.multi(
        addresses,
        (datetime.now(UTC) + timedelta(minutes=3) if diagnostic else end).timestamp(),
    )
    if not event:
        return
    record_batch(
        db, cid, h, target, event, rows, addresses, None if diagnostic else end
    )


def record_batch(db, cid, h, target, event, rows, addresses, end):
    index = {address(r): r for r in rows or []}
    error = event["error_class"]
    if end and not target <= instant(event["response_at"]) <= end:
        error = "late"
    with db:
        for addr in addresses:
            observe(
                db,
                cid,
                addr,
                h,
                target.isoformat(),
                event,
                reading(index.get(addr), error),
            )


def collect(db, state, pilot):
    def record(event):
        with db:
            return insert(db, "fetch_event", event)

    def client(access):
        last = db.execute("SELECT max(response_at) FROM fetch_event").fetchone()[0]
        return Provider(access, state / "raw", record, last)

    for c in db.execute("SELECT * FROM cohort WHERE t0 IS NOT NULL").fetchall():
        for h in HOURS:
            target = instant(c["t0"]) + timedelta(hours=h)
            if target <= datetime.now(UTC) <= target + timedelta(minutes=10):
                follow(
                    db,
                    client(
                        "" if c["provider"].endswith("keyless") else configured_access()
                    ),
                    c,
                    h,
                )
    dt = datetime.now(UTC)
    hour = dt.replace(minute=0, second=0, microsecond=0)
    for slot in SLOTS:
        if slot + timedelta(minutes=5) < dt:
            with db:
                db.execute(
                    """INSERT OR IGNORE INTO cohort(id,network,sample_policy_version,scheduled_at,status)
                    VALUES (?,'solana','first-seen-v1',?,'missed')""",
                    (cohort_id(slot), slot.isoformat()),
                )
    cid = PILOT if pilot else cohort_id(hour)
    existing = db.execute("SELECT * FROM cohort WHERE id=?", (cid,)).fetchone()
    if pilot and not existing:
        raise ValueError("Archived pilot requires its original persistent state")
    if not existing and hour in SLOTS and dt <= hour + timedelta(minutes=5):
        api = client(configured_access())
        deadline = (hour + timedelta(minutes=5)).timestamp()
        event, rows = api.discover(deadline)
        if rows is not None and instant(event["response_at"]).timestamp() <= deadline:
            freeze(db, cid, hour.isoformat(), event, rows)
            print("Frozen", cid, event["response_at"], len(rows), flush=True)
        else:
            print("Discovery unavailable", event and event["error_class"], flush=True)
            return False
    if pilot:
        api = client("")
        cohort = db.execute("SELECT * FROM cohort WHERE id=?", (cid,)).fetchone()
        follow(db, api, cohort, -1, True)
        member = db.execute(
            "SELECT address FROM member WHERE cohort_id=? ORDER BY rank_in_response LIMIT 1",
            (cid,),
        ).fetchone()
        if member:
            url = GT + "/pools/" + member[0] + "/ohlcv/minute?aggregate=1&limit=5"
            if not db.execute(
                "SELECT 1 FROM fetch_event WHERE sanitized_url=?", (url,)
            ).fetchone():
                api.get("ohlcv", url, deadline=datetime.now(UTC).timestamp() + 120)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    STATE.mkdir(exist_ok=True)
    with (STATE / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        db = connect(STATE)
        success = collect(db, STATE, args.pilot)
        from .publish import publish

        publish(db, STATE, PUBLIC)
        c = db.execute(
            "SELECT id,t0,N FROM cohort WHERE t0 IS NOT NULL ORDER BY t0 DESC LIMIT 1"
        ).fetchone()
        if c:
            nulls = db.execute(
                "SELECT count(*) FROM member WHERE cohort_id=? AND baseline_r_usd IS NULL",
                (c["id"],),
            ).fetchone()[0]
            valid = db.execute(
                "SELECT count(DISTINCT address) FROM observation WHERE cohort_id=? AND h=-1 AND read_status='ok'",
                (c["id"],),
            ).fetchone()[0]
            errors = db.execute(
                "SELECT count(*) FROM fetch_event WHERE error_class IS NOT NULL"
            ).fetchone()[0]
            target = instant(c["t0"]) + timedelta(hours=1)
            print(
                f"{c['id']}  N={c['N']}  baseline_null={nulls}  early_valid={valid}  fetch_errors_total={errors}  1h_target={target.isoformat()}"
            )
        db.close()
        if not success:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
