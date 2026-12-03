import { Cohort, Member, dataRoot, observation, utc } from "../contracts";
import { Credits } from "../components/Results";
const gt = "https://www.geckoterminal.com/solana/pools/";
export function Pool({ c, m }: { c: Cohort; m: Member }) {
  const bars = m.ohlcv?.values ?? [];
  const low = Math.min(...bars.map((r) => r[3])),
    high = Math.max(...bars.map((r) => r[2]));
  const y = (n: number) =>
    high === low ? 40 : 76 - (70 * (n - low)) / (high - low);
  return (
    <>
      <small>Individual pool · Solana</small>
      <h1>{m.reported_name ?? "Pool evidence"}</h1>
      <p>
        <a href={gt + m.address}>{m.address} ↗</a> ·{" "}
        <a href={"https://solscan.io/account/" + m.address}>Solscan account</a>
      </p>
      <p>
        {m.dex_id} · <a href={"#/cohort/" + c.id}>Frozen cohort ledger</a>
      </p>
      <h2>Observed USD reserve</h2>
      <table>
        <thead>
          <tr>
            <th>Window</th>
            <th>Reserve</th>
            <th>Observation evidence</th>
          </tr>
        </thead>
        <tbody>
          {[0, -1, 1, 6, 24].map((h) => {
            const o = observation(m, h);
            return (
              <tr key={h}>
                <td>{h === -1 ? "Early recheck" : h + "h"}</td>
                <td>
                  {o?.reserve_usd?.toLocaleString("en") ??
                    o?.read_status ??
                    c.windows[h]?.status.replace("mature", "Unknown") ??
                    "Unavailable"}
                  {o?.change_pct != null && h !== 0 && (
                    <small> ({o.change_pct.toFixed(1)}% from baseline)</small>
                  )}
                </td>
                <td>
                  {o ? (
                    <>
                      <a href={dataRoot + "sources/" + o.fetch_id + ".json"}>
                        {utc(o.observed_at)}
                      </a>
                      {o.migration_to && (
                        <p>
                          <a href={gt + encodeURIComponent(o.migration_to)}>
                            Reported migration
                          </a>
                        </p>
                      )}
                    </>
                  ) : (
                    utc(c.windows[h]?.target_at ?? c.t0)
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <h2>One-minute price candles</h2>
      {bars.length ? (
        <>
          <svg
            viewBox={"0 0 " + bars.length * 35 + " 82"}
            width={bars.length * 35}
            height="82"
            role="img"
            aria-label="Minute candle price ranges"
          >
            {bars.map(([t, o, h, l, c], i) => (
              <g key={t} stroke={c >= o ? "#21665b" : "#ad5139"}>
                <title>
                  {utc(new Date(t * 1000).toISOString())} · Close {c}
                </title>
                <line x1={i * 35 + 16} x2={i * 35 + 16} y1={y(h)} y2={y(l)} />
                <rect
                  x={i * 35 + 10}
                  width="12"
                  y={Math.min(y(o), y(c))}
                  height={Math.max(1, Math.abs(y(o) - y(c)))}
                  fill="currentColor"
                />
              </g>
            ))}
          </svg>
          <p>
            {bars.length} observed candles ·{" "}
            <a href={dataRoot + "sources/" + m.ohlcv?.fetch_id + ".json"}>
              Price evidence
            </a>
          </p>
        </>
      ) : (
        <p>No archived candles for this pool.</p>
      )}
      <Credits />
    </>
  );
}
