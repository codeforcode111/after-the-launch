"""Immutable reporting releases derived entirely from the selected ledger rows."""

import csv
import hashlib
import html
import io
import json
import zipfile
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from .evidence import details, rows_for, window_status
from .rpc import plan
from .schedule import FIRST, PILOT, SLOTS, cohort_id
from .verify_audit import verify

CREDIT = "Powered by CoinGecko Onchain API · Audited by After the Launch"


def encode(value):
    return (
        json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        + "\n"
    ).encode()


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def csv_bytes(rows):
    out = io.StringIO(newline="")
    cols = ["address", "dex_raw", "reserve_usd", "reason", "observed_at", "evidence_id"]
    writer = csv.DictWriter(out, cols, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for r in rows:
        dex = r["dex_raw"] or ""
        writer.writerow(
            dict(
                r,
                dex_raw=dex
                if dex.isascii()
                and dex.replace("-", "").replace("_", "").isalnum()
                and dex[0].isalnum()
                else ("'" + dex if dex else ""),
            )
        )
    return out.getvalue().encode()


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for name, blob in sorted(files.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, blob)
    return stream.getvalue()


def audit(card, base, rows, rpc, sources):
    files = {
        "cohort_t0.csv": csv_bytes(base),
        f"cohort_t{card['h']}h.csv": csv_bytes(rows),
        "summary.json": encode(card),
        "rpc_null_check.json": encode(rpc),
        "sources.json": encode(sources),
    }
    meta = {
        k: card[k]
        for k in (
            "cohort_id",
            "membership_sha",
            "h",
            "T",
            "universe",
            "revision",
            "source_mode",
        )
    }
    meta.update(
        schema_version="2",
        metric_version="1.0",
        policy_version="first-seen-v1",
        cutoff_utc=card["as_of"],
        endpoints=[
            dict(
                provider=e["provider"],
                method="GET",
                host=urlsplit(e["sanitized_url"]).hostname,
                path_template=urlsplit(e["sanitized_url"]).path.split("/multi/")[0]
                + ("/multi/{addresses}" if "/multi/" in e["sanitized_url"] else ""),
                request_at=e["request_at"],
                response_at=e["response_at"],
            )
            for e in sources
        ],
        files=[
            dict(path=k, bytes=len(v), sha256=digest(v))
            for k, v in sorted(files.items())
        ],
    )
    if rpc.get("attempted"):
        meta["endpoints"].append(
            dict(
                provider="Solana mainnet public",
                method="POST getMultipleAccounts",
                host="Solana mainnet public",
                path_template="/",
                request_at=rpc["request_at"],
                response_at=rpc["response_at"],
            )
        )
    files["manifest.json"] = encode(meta)
    return archive(files), digest(files["manifest.json"])


def embed(card, status, cid):
    esc = lambda s: html.escape(str(s), quote=True)
    pct = lambda n: "—" if n is None else f"{100 * n:.1f}%"
    if card and not card["N"]:
        body = "<h1>No enrolled addresses</h1>"
    elif card and status == "closed":
        c = card
        body = f"""<h1>+{c["h"]}h · USD {c["T"]:,}</h1><p>{c["A"]} of {c["N"]} met the threshold · {c["B"]} below · {c["U"]} unknown</p>
        <h2>{pct(c["lower"])} – {pct(c["upper"])}</h2><p>Missing = zero: {pct(c["lower"])}. Possible span: {c["width_pp"]:.1f} percentage points. Coverage: {pct(c["coverage"])}.</p>
        <div class="scale" aria-label="Confirmed qualifying share followed by unknown range"><i style="width:{100 * c["lower"]:.6f}%"></i><b style="width:{c["width_pp"]:.6f}%"></b></div>
        <small>0–100% scale · Solid: confirmed · Hatched: unknown</small>
        <p>{esc(c["universe"])} · {esc(c["as_of"])} UTC · {esc(c["revision"])}</p>"""
    else:
        body = (
            "<h1>Observation "
            + esc(status)
            + "</h1><p>Follow-up results unavailable.</p>"
        )
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>After the Launch · '
        + esc(cid)
        + "</title><style>body{font:clamp(13px,2.1vw,21px)/1.35 system-ui;color:#183a34;background:#f8f6f0;margin:3vw;overflow-wrap:anywhere}h1,h2,p{margin:.4em 0}a{color:#17665b}.scale{display:flex;height:12px;background:#dbe2dd}.scale i{background:#237763}.scale b{background:repeating-linear-gradient(45deg,#975c22 0 2px,#f3d9a9 2px 6px)}</style><small>After the Launch · "
        + esc(cid)
        + "</small>"
        + body
        + "<small>"
        + CREDIT
        + '<br><a href="https://www.coingecko.com/en/api">Powered by CoinGecko API</a> · <a href="https://www.geckoterminal.com">On-chain data provided by GeckoTerminal</a></small></html>'
    ).encode()


def releases(doc, state, stage, events, write, embed_write, stamp):
    cid = doc["id"]
    base = rows_for(doc, 0)
    info = dict(windows={}, cards={}, qualified=False)
    for h in (1, 6, 24):
        w = doc["windows"][h]
        rows = rows_for(doc, h)
        status = window_status(rows, w, stamp)
        info["windows"][h] = status
        if h == 1:
            embed_write(f"{cid}/index.html", embed(None, status, cid))
        if status != "closed":
            continue
        rpc_file = state / "rpc" / f"{cid}-{h}.json"
        rpc, _ = plan(rows)
        if rpc_file.exists():
            try:
                stored = json.loads(rpc_file.read_bytes())
                if (
                    stored["membership_sha"] != doc["membership_sha"]
                    or stored["cohort_id"] != cid
                    or stored["h"] != h
                    or stored["rows"].keys() != rpc["rows"].keys()
                ):
                    raise ValueError("RPC sidecar does not match cohort")
                rpc = stored
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                rpc["status"] = "rpc_unavailable"
        source_ids = {
            o["fetch_id"]
            for m in doc["members"]
            for o in m["observations"]
            if o["h"] in (0, h)
        }
        sources = []
        for e in events:
            if e["id"] in source_ids:
                src = json.loads((stage / f"sources/{e['id']}.json").read_bytes())
                src["fields"] = [
                    "attributes.reserve_in_usd",
                    "relationships.dex.data.id",
                    "attributes.transactions.h1",
                    "attributes.volume_usd.h1",
                ]
                src["observations"] = [
                    o
                    for m in doc["members"]
                    for o in m["observations"]
                    if o["fetch_id"] == e["id"]
                ]
                sources.append(src)
        for s in w["summaries"]:
            venues, flags = details(rows, h, s["T"], s["universe"])
            if any(sum(v[k] for v in venues) != s[k] for k in ("N", "A", "B", "U")):
                raise ValueError("Venue reconciliation failed")
            observations = [
                r["observed_at"]
                for r in rows
                if r["observed_at"]
                and (
                    s["universe"] == "all"
                    or (r["baseline"] is not None and r["baseline"] >= s["T"])
                )
            ]
            model = dict(
                s,
                t0=doc["t0"],
                membership_sha=doc["membership_sha"],
                window_status=status,
                observed_range=[min(observations), max(observations)]
                if observations
                else [],
                target_at=w["target_at"],
                closes_at=w["closes_at"],
                evidence_href="#/brief/" + s["revision"],
                attribution=CREDIT,
                source_mode=doc["provider"].removeprefix("cg-"),
                provider=doc["provider"],
                observation_providers=sorted({e["provider"] for e in sources if any(o["h"]==h for o in e["observations"])}),
                width_pp=100 * s["U"] / s["N"] if s["N"] else None,
                venues=venues,
                flags=flags,
                rpc=rpc,
                brief_revision=s["revision"],
                evidence_as_of=max(s["as_of"], rpc.get("response_at") or s["as_of"]),
            )
            rid = s["revision"] + "-" + digest(encode([model, sources]))[:16]
            model["revision"] = rid
            folder = f"releases/{rid}/"
            model["rpc"] = dict(
                rpc,
                cohort_id=cid,
                h=h,
                revision=rid,
                check_revision=rpc.get("revision"),
            )
            blob, inner = audit(model, base, rows, model["rpc"], sources)
            verify(io.BytesIO(blob))
            entry = dict(
                rpc=write(folder + "rpc_null_check.json", encode(model["rpc"])),
                path=write(folder + "card.json", encode(model)),
                archive=write(folder + "audit.zip", blob),
                sha256=digest(blob),
                manifest_sha256=inner,
                revision=rid,
            )
            info["cards"][s["revision"]] = entry
            page = embed(model, status, cid)
            embed_write(f"{cid}/{rid}/index.html", page)
            if h == 1 and s["T"] == 1000 and s["universe"] == "all":
                embed_write(f"{cid}/index.html", page)
                info["qualified"] = s["N"] >= 10 and (s["coverage"] or 0) >= 0.7
    return info


def matrix(infos, stamp):
    out = []
    cutoff = datetime.fromisoformat(stamp)
    for cid, slot in [(PILOT, FIRST)] + [(cohort_id(t), t) for t in SLOTS]:
        fallback = (
            "missed"
            if cutoff > slot + timedelta(minutes=5)
            else "collecting"
            if cutoff >= slot
            else "not_due"
        )
        out.append(
            dict(
                id=cid,
                scheduled_at=slot.isoformat(),
                discovery="frozen" if cid in infos else fallback,
                windows=infos.get(cid, {}).get(
                    "windows",
                    {
                        h: (
                            "missed"
                            if cutoff > slot + timedelta(hours=h, minutes=15)
                            else "not_due"
                        )
                        for h in (1, 6, 24)
                    },
                ),
            )
        )
    return out


def pooled(docs, infos):
    groups = {}
    for d in docs:
        for h in (1, 6, 24):
            status = infos[d["id"]]["windows"][h]
            if status not in ("closed", "missed"):
                continue
            for s in d["windows"][h]["summaries"]:
                key = (d["provider"], h, s["T"], s["universe"])
                g = groups.setdefault(
                    key,
                    dict(
                        provider=key[0],
                        h=h,
                        T=key[2],
                        universe=key[3],
                        N=0,
                        A=0,
                        B=0,
                        U=0,
                        missed_N=0,
                    ),
                )
                if status == "missed":
                    g["missed_N"] += s["N"]
                else:
                    for k in ("N", "A", "B", "U"):
                        g[k] += s[k]
    return [groups[k] for k in sorted(groups)]
