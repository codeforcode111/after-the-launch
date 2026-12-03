import { useEffect, useState } from "react";
import {
  CardModel,
  Cohort,
  Manifest,
  read,
  observation,
  pct,
  utc,
} from "../contracts";
import { Credits, Results } from "../components/Results";

import { Hero, Venues } from "../components/Hero";

export default function Report({
  c,
  manifest,
  h,
  T,
  ledger,
}: {
  c: Cohort;
  manifest: Manifest;
  h: number;
  T: number;
  ledger: boolean;
}) {
  const [filter, setFilter] = useState("all");
  const w = c.windows[h];
  const s = w.summaries.find((x) => x.T === T && x.universe === "all");
  const sub = w.summaries.find(
    (x) => x.T === T && x.universe === "baseline_above",
  );
  const [group, setGroup] = useState("all");
  const selected = h === 0 || group === "all" ? s : sub;
  const phase = manifest.phase2?.cohorts[c.id];
  const entry = selected && phase?.cards[selected.revision];
  const [failed, setFailed] = useState("");
  const [loaded, setLoaded] = useState<CardModel>();
  const card = loaded?.revision === entry?.revision ? loaded : undefined;
  useEffect(() => {
    let active = true;
    if (entry)
      read<CardModel>(entry.path)
        .then((v) => {
          if (active) setLoaded(v);
        })
        .catch(() => {
          if (active) setFailed(entry.path);
        });
    return () => {
      active = false;
    };
  }, [entry?.path]);
  const link = (id: string, hour: number, t: number) =>
    "#" +
    (ledger ? "/cohort/" + id : "/") +
    "?c=" +
    id +
    "&h=" +
    hour +
    "&T=" +
    t;
  const dex: Record<string, number> = {};
  for (const m of c.members)
    dex[m.dex_id ?? "Unreported"] = (dex[m.dex_id ?? "Unreported"] ?? 0) + 1;
  const minutes = Math.max(
    0,
    Math.ceil((Date.parse(w.target_at) - Date.now()) / 60000),
  );
  return (
    <>
      <header>
        <small>Solana · Pool liquidity observations</small>
        <h1>{ledger ? "The cohort ledger" : "After the Launch"}</h1>
        <p>
          {ledger
            ? "Every pool in the frozen sample, in discovery order."
            : "Which pools meet the reserve threshold at the selected observation?"}
        </p>
      </header>
      {phase?.windows[h] === "missed" ? (
        <section>
          <h2>Missed observation window</h2>
          <p>{c.N} frozen addresses · coverage 0. No in-window response.</p>
        </section>
      ) : s ? (
        <>
          {card ? (
            <Hero c={card} />
          ) : entry && failed !== entry.path ? (
            <p>Loading archived card…</p>
          ) : (
            <Results s={selected ?? s} />
          )}
          {(selected?.N ?? 0) > 0 && (
            <a
              href={
                card
                  ? "#/release/" + card.revision
                  : "#/brief/" + selected?.revision
              }
            >
              Open the citable brief →
            </a>
          )}
          <p>
            Baseline-qualified group · {sub?.N}/{c.N} pools qualified at first
            observation · Range {pct(sub?.lower ?? null)} –{" "}
            {pct(sub?.upper ?? null)} ·{" "}
            {c.members.filter((m) => m.baseline_r_usd === null).length} missing
            at baseline.
          </p>
        </>
      ) : (
        <section>
          <small>Bias gap · If missing = zero / What the data support</small>
          <h2>{h}h observation pending</h2>
          <p>
            {minutes
              ? minutes + " min until the window opens."
              : "Awaiting a published reading."}{" "}
            Window {utc(w.target_at)} to {utc(w.closes_at)}.
          </p>
          <a href={link(c.id, 0, T)}>Read the observed baseline →</a>
          <Credits />
        </section>
      )}
      <div className="controls">
        <label>
          Cohort{" "}
          <select
            value={c.id}
            onChange={(e) => (location.hash = link(e.target.value, h, T))}
          >
            {manifest.cohorts.map((o) => (
              <option key={o.id}>{o.id}</option>
            ))}
          </select>
        </label>
        <label>
          Observation{" "}
          <select
            value={h}
            onChange={(e) => (location.hash = link(c.id, +e.target.value, T))}
          >
            {[0, 1, 6, 24].map((x) => (
              <option key={x} value={x}>
                {x}h
              </option>
            ))}
          </select>
        </label>
        <label>
          Threshold{" "}
          <select
            value={T}
            onChange={(e) => (location.hash = link(c.id, h, +e.target.value))}
          >
            {[500, 1000, 5000].map((x) => (
              <option key={x} value={x}>
                ${x.toLocaleString("en")}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p>
        {c.N} pools frozen at {utc(c.t0)} · {c.provider} · First page,
        previously unseen addresses
      </p>
      {h > 0 && s && (
        <label>
          Reporting denominator
          <select value={group} onChange={(e) => setGroup(e.target.value)}>
            <option value="all">All frozen addresses</option>
            <option value="baseline_above">Baseline-qualified group</option>
          </select>
        </label>
      )}
      {(!phase || (entry && failed === entry.path)) && (
        <p>Phase 2 evidence unavailable in this archive.</p>
      )}
      {ledger ? (
        <>
          {card ? <Venues c={card} /> : <h2>DEX distribution</h2>}
          <p>
            {Object.entries(dex)
              .map(([k, v]) => k + " (" + v + ")")
              .join(" · ")}
          </p>
          <label>
            Show{" "}
            <select value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="all">All members</option>
              <option value="known">Known readings</option>
              <option value="unknown">Without a valid reading</option>
            </select>
          </label>
          <table>
            <thead>
              <tr>
                <th>Pool</th>
                <th>DEX</th>
                <th>USD reserve</th>
              </tr>
            </thead>
            <tbody>
              {c.members
                .filter(
                  (m) =>
                    filter === "all" ||
                    (filter === "known") ===
                      (observation(m, h)?.read_status === "ok"),
                )
                .map((m) => (
                  <tr key={m.address}>
                    <td>
                      <a href={"#/pool/" + m.address}>
                        {m.reported_name ?? m.address}
                      </a>
                    </td>
                    <td>
                      {m.dex_id ?? "Unknown"}
                      <br />
                      <a href={"https://solscan.io/account/" + m.address}>
                        Solscan
                      </a>{" "}
                      ·{" "}
                      <a
                        href={
                          "https://www.geckoterminal.com/solana/pools/" +
                          m.address
                        }
                      >
                        GeckoTerminal
                      </a>
                      {card?.flags[m.address] &&
                        (() => {
                          const f = card.flags[m.address];
                          return (
                            <details>
                              <summary>Threshold checks at +{h}h</summary>Sharp
                              reserve decline (1h Rh/R0 ≤ 0.20): {f.decline};
                              ratio {f.ratio ?? "—"}. Low observed activity
                              (trailing 1h buys + sells &lt; 5 or volume &lt;
                              $100): {f.activity}; buys {f.buys ?? "—"}, sells{" "}
                              {f.sells ?? "—"}, USD {f.volume ?? "—"}.
                            </details>
                          );
                        })()}
                      {card?.rpc.rows[m.address] && (
                        <small>
                          {" "}
                          {card.rpc.rows[m.address].status} · slot{" "}
                          {card.rpc.slot ?? "—"} · {card.rpc.response_at} · lag{" "}
                          {card.rpc.rows[m.address].delay_seconds ?? "—"} s
                        </small>
                      )}
                      {m.observations.some(
                        (o) => o.dex_id && m.dex_id !== o.dex_id,
                      ) && <small>Reported DEX changed after discovery.</small>}
                    </td>
                    <td>
                      {observation(m, h)?.reserve_usd?.toLocaleString("en") ??
                        (w.status === "pending" ? "Pending" : "Unknown")}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
          <Credits />
        </>
      ) : (
        <p>
          <a href={"#/cohort/" + c.id + "?h=" + h + "&T=" + T}>
            Inspect all {c.N} pool records →
          </a>
        </p>
      )}
    </>
  );
}
