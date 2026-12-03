"""One backend-only finalized existence check after each UTC observation window."""

import fcntl
import json
from datetime import UTC, datetime

import httpx

from .evidence import rows_for
from .normalize import ADDRESS
from .providers import now
from .schedule import CUTOFF
from .tick import HOURS, PUBLIC, STATE


def plan(rows):
    unknown = [r for r in rows if r["reserve_usd"] is None]
    eligible = sorted(
        [
            r
            for r in unknown
            if r["reasons"] and set(r["reasons"]) <= {"null", "missing_row"}
        ],
        key=lambda r: r["address"].encode(),
    )
    sample = eligible[:10]
    result = dict(
        provider="Solana mainnet public",
        method="getMultipleAccounts",
        commitment="finalized",
        strategy="First ten eligible addresses in byte order",
        U=len(unknown),
        eligible=len(eligible),
        attempted=0,
        checked=0,
        status="awaiting_check" if sample else "no_eligible_rows",
        request_at=None,
        response_at=None,
        slot=None,
        rows={
            r["address"]: dict(
                status="not_sampled", reason=r["reason"], observed_at=r["observed_at"]
            )
            for r in unknown
        },
    )
    return result, sample


def check(rows, send=None):
    result, sample = plan(rows)
    if not sample:
        return result
    result["attempted"] = len(sample)
    args = [
        [r["address"] for r in sample],
        dict(
            commitment="finalized",
            encoding="base64",
            dataSlice=dict(offset=0, length=0),
        ),
    ]
    result["request_at"] = now()
    try:
        rsp = (send or httpx.post)(
            "https://api.mainnet-beta.solana.com",
            json=dict(jsonrpc="2.0", id=1, method="getMultipleAccounts", params=args),
            timeout=10,
        )
        rsp.raise_for_status()
        msg = rsp.json()
        if "error" in msg or msg.get("id") != 1 or msg.get("jsonrpc") != "2.0":
            raise ValueError()
        data = msg["result"]
        slot = data["context"]["slot"]
        values = data["value"]
        if (
            type(slot) != int
            or slot < 0
            or not isinstance(values, list)
            or len(values) != len(sample)
        ):
            raise ValueError()
        for v in values:
            if v is not None and (
                not isinstance(v, dict)
                or not ADDRESS.fullmatch(v["owner"])
                or type(v["lamports"]) != int
                or v["lamports"] < 0
            ):
                raise ValueError()
        result.update(status="checked", slot=slot, checked=len(sample))
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
        result["status"] = "rpc_unavailable"
    result["response_at"] = now()
    for i, r in enumerate(sample):
        record = result["rows"][r["address"]]
        record["delay_seconds"] = (
            datetime.fromisoformat(result["response_at"])
            - datetime.fromisoformat(r["observed_at"])
        ).total_seconds()
        if result["status"] != "checked":
            record["status"] = "rpc_unavailable"
        elif values[i] is None:
            record["status"] = "not_found_at_check"
        else:
            record.update(
                status="account_present_at_check",
                owner=values[i]["owner"],
                lamports=values[i]["lamports"],
            )
    return result


def main():
    if datetime.now(UTC) >= CUTOFF:
        return
    directory = STATE / "rpc"
    directory.mkdir(exist_ok=True)
    with (directory / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for c in json.loads((PUBLIC / "manifest.json").read_bytes())["cohorts"]:
            doc = json.loads((PUBLIC / c["path"]).read_bytes())
            doc["windows"] = {int(k): v for k, v in doc["windows"].items()}
            for h in HOURS:
                target = directory / f"{doc['id']}-{h}.json"
                w = doc["windows"][h]
                if (
                    target.exists()
                    or w["status"] != "mature"
                    or datetime.now(UTC) < datetime.fromisoformat(w["closes_at"])
                ):
                    continue
                out = check(rows_for(doc, h))
                out.update(
                    cohort_id=c["id"],
                    h=h,
                    membership_sha=doc["membership_sha"],
                    revision=w["summaries"][0]["revision"],
                )
                tmp = target.with_suffix(".tmp")
                tmp.write_text(json.dumps(out, sort_keys=True))
                tmp.replace(target)


if __name__ == "__main__":
    main()
