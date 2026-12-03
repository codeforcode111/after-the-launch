import { CardModel, utc } from "../contracts";
import { Credits } from "./Results";
import { percent, Share } from "./Share";
export function Hero({ c }: { c: CardModel }) {
  const thin = c.N < 10 || (c.coverage ?? 0) < 0.7;
  return (
    <section className="hero">
      <small>
        Bias gap · +{c.h}h · USD {c.T.toLocaleString("en")} ·{" "}
        {c.universe === "all"
          ? "All frozen addresses"
          : "Baseline-qualified group"}
      </small>
      <h2>
        {!c.N
          ? "No enrolled addresses"
          : thin
            ? "Observed reserves at this window"
            : "At +" +
              c.h +
              "h, at least " +
              c.A +
              " of " +
              c.N +
              " pools met $" +
              c.T.toLocaleString("en") +
              "; " +
              c.U +
              " had no valid reading."}
      </h2>
      {c.N > 0 && (
        <>
          <div className="counts">
            <span>
              If missing = zero<b>{percent(c.lower)}</b>
            </span>
            <span>
              What the data support
              <b>
                {percent(c.lower)} – {percent(c.upper)}
              </b>
            </span>
          </div>
          <div
            className="scale"
            aria-label="Observed qualifying share and patterned unknown range"
          >
            <i style={{ width: percent(c.lower) }} />
            <em style={{ width: percent(c.U / c.N) }} />
          </div>
          <div className="ends">
            <span>0%</span>
            <span>100%</span>
          </div>
          <p>
            {!c.U
              ? "All " +
                c.N +
                " pools had readings. Both methods give " +
                percent(c.lower) +
                "."
              : c.U === c.N
                ? "No valid readings. Neither end of the range can be ruled out."
                : null}{" "}
            Patterned range · {c.width_pp?.toFixed(1)} percentage points.
          </p>
          <p>
            {c.A} met · {c.B} below · {c.U} unknown / {c.N} frozen. Coverage{" "}
            {percent(c.coverage)} · Known readings only {c.A}/{c.A + c.B} (
            {percent(c.known_only)}).
          </p>
        </>
      )}
      <small>
        {c.cohort_id} · Discovery {c.provider} · Follow-up {c.observation_providers?.join(", ")??"see sources"} · Window {utc(c.target_at)} to{" "}
        {utc(c.closes_at)} · Cutoff {utc(c.as_of)}
        <br />
        First observed {utc(c.t0)} · Selected readings{" "}
        {c.observed_range.length ? c.observed_range.map(utc).join(" to ") : "—"}
        <br />
        Revision {c.revision} ·{" "}
        <a href={c.evidence_href}>Measurement evidence</a>
      </small>
      <Credits />
      {c.N > 0 && <Share c={c} />}
    </section>
  );
}
export function Venues({ c }: { c: CardModel }) {
  return (
    <>
      <h2>Frozen venue families</h2>
      <table>
        <thead>
          <tr>
            {[
              "Family",
              "N",
              "A/B/U",
              "Range",
              "Coverage",
              "Median Rh/R0 (pairs/N)",
            ].map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {c.venues.map((v) => (
            <tr key={v.name}>
              <td>{v.name}</td>
              <td>{v.N}</td>
              <td>
                {v.A}/{v.B}/{v.U}
              </td>
              <td>
                {percent(v.lower)} – {percent(v.upper)}
              </td>
              <td>{percent(v.coverage)}</td>
              <td>
                {v.median_ratio?.toFixed(2) ?? "—"} ({v.pair_count}/{v.N})
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        Solana mainnet · {c.rpc.status} · {c.rpc.U} unknown, {c.rpc.eligible}{" "}
        eligible, {c.rpc.attempted} sampled, {c.rpc.checked} valid results.
        First ten eligible addresses in byte order. Account existence describes
        the later check only.
      </p>
      <p>
        {(["decline", "activity"] as const)
          .map((k) => {
            const values = Object.values(c.flags).map((f) => f[k]);
            return (
              (k === "decline"
                ? "Sharp reserve decline"
                : "Low observed activity") +
              ": " +
              values.filter((x) => x === "flagged").length +
              "/" +
              values.filter((x) => x !== "not assessed").length +
              " flagged / assessed"
            );
          })
          .join(" · ")}
      </p>
    </>
  );
}
