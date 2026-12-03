import hashlib
import math
import re

ADDRESS = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")


def mapping(obj):
    return obj if isinstance(obj, dict) else {}


def number(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


def address(row):
    value = mapping(mapping(row).get("attributes")).get("address")
    return value if isinstance(value, str) and ADDRESS.fullmatch(value) else None


def relation(row, name):
    rel = mapping(mapping(row.get("relationships")).get(name))
    value = mapping(rel.get("data")).get("id")
    if isinstance(value, str):
        return value.removeprefix("solana_") if name.endswith("_token") else value


def reading(row, error=None):
    a = mapping(mapping(row).get("attributes"))
    raw = a.get("reserve_in_usd")
    value = number(raw)
    status = error or (
        "missing_row"
        if row is None
        else "null"
        if raw is None
        else "invalid"
        if value is None
        else "ok"
    )
    if status == "invalid":
        if isinstance(raw, str) and not raw.strip():
            status = "empty"
        else:
            try:
                parsed = float(raw)
                if not math.isfinite(parsed):
                    status = "nonfinite"
                elif parsed < 0:
                    status = "negative"
            except (TypeError, ValueError, OverflowError):
                pass
    transactions = mapping(mapping(a.get("transactions")).get("h1"))
    return dict(
        read_status=status,
        reserve_usd=value if status == "ok" else None,
        volume_h1=number(mapping(a.get("volume_usd")).get("h1")),
        buys_h1=number(transactions.get("buys")),
        sells_h1=number(transactions.get("sells")),
        migration_to=mapping(a.get("launchpad_details")).get(
            "migrated_destination_pool_address"
        ),
        dex_id=relation(row or {}, "dex"),
    )


def membership(addresses):
    return hashlib.sha256("\n".join(sorted(addresses)).encode()).hexdigest()
