"""Phase 2 projections of the Phase 1 ledger. No network access."""

from datetime import datetime
from statistics import median

from .metrics import summarize

FAMILIES = ("PumpSwap", "Raydium", "Meteora", "Orca", "Other", "Unknown DEX")
# Complete identifiers observed in the Phase 0 Solana response captures.
VENUES = {
    "pumpswap": "PumpSwap",
    "raydium": "Raydium",
    "raydium-clmm": "Raydium",
    "meteora": "Meteora",
    "meteora-damm-v2": "Meteora",
    "meteora-dbc": "Meteora",
    "orca": "Orca",
}


def family(raw):
    return VENUES.get(raw, "Other" if raw else "Unknown DEX")


def labels(base, obs, h):
    r, buys, sells, volume = (
        obs[k] for k in ("reserve_usd", "buys_h1", "sells_h1", "volume_h1")
    )
    ratio = r / base if base and h == 1 else None
    valid = all(
        type(x) in (float, int) and x >= 0 and int(x) == x for x in (buys, sells)
    )
    tx = buys + sells if valid else None
    activity = "not assessed"
    if (tx is not None and tx < 5) or (volume is not None and volume < 100):
        activity = "flagged"
    elif tx is not None and volume is not None:
        activity = "clear"
    return dict(
        decline="not assessed"
        if ratio is None
        else "flagged"
        if ratio <= 0.2
        else "clear",
        activity=activity,
        ratio=ratio,
        buys=buys,
        sells=sells,
        volume=volume,
    )


def rows_for(doc, h):
    window = doc["windows"][h]
    start, end = [datetime.fromisoformat(window[k]) for k in ("target_at", "closes_at")]
    rows = []
    for m in doc["members"]:
        attempts = [
            o
            for o in m["observations"]
            if o["h"] == h and start <= datetime.fromisoformat(o["observed_at"]) <= end
        ]
        obs = next(
            (o for o in attempts if o["read_status"] == "ok"), (attempts or [{}])[-1]
        )
        reasons = sorted({o["read_status"] for o in attempts})
        rows.append(
            dict(
                address=m["address"],
                dex_raw=m["dex_id"],
                family=family(m["dex_id"]),
                baseline=m["baseline_r_usd"],
                reserve_usd=obs.get("reserve_usd"),
                reason=obs.get("read_status", "unobserved"),
                observed_at=obs.get("observed_at"),
                evidence_id=obs.get("fetch_id"),
                reasons=reasons,
                obs=obs,
            )
        )
    return rows


def details(rows, h, T, universe):
    subset = [
        r
        for r in rows
        if universe == "all" or (r["baseline"] is not None and r["baseline"] >= T)
    ]
    venues = []
    for name in FAMILIES:
        pairs = [
            (r["baseline"], r["reserve_usd"]) for r in subset if r["family"] == name
        ]
        ratios = [v / b for b, v in pairs if b and v is not None]
        venues.append(
            dict(
                name=name,
                median_ratio=median(ratios) if ratios else None,
                **summarize(pairs, T),
            )
        )
    flags = {
        r["address"]: labels(r["baseline"], r["obs"], h)
        for r in subset
        if r["reserve_usd"] is not None and r["reserve_usd"] >= T
    }
    return venues, flags


def window_status(rows, w, stamp):
    if w["status"] == "pending":
        return (
            "collecting"
            if datetime.fromisoformat(stamp) >= datetime.fromisoformat(w["target_at"])
            else "not_due"
        )
    return "closed" if not rows or any(r["obs"] for r in rows) else "missed"
