import { Phase2, utc } from "../contracts";
import { percent } from "./Share";
export function Matrix({ phase }: { phase?: Phase2 }) {
  if (!phase) return null;
  return (
    <section>
      <h2>Registered observation windows</h2>
      <table>
        <thead>
          <tr>
            {["Discovery UTC", "Sample", "+1h", "+6h", "+24h"].map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {phase.matrix.map((r) => (
            <tr key={r.id}>
              <td>
                {r.id.startsWith("pilot") ? "Pilot · " : ""}
                {r.discovery === "frozen" ? (
                  <a href={"#/cohort/" + r.id}>{utc(r.scheduled_at)}</a>
                ) : (
                  utc(r.scheduled_at)
                )}
              </td>
              <td>{r.discovery}</td>
              {[1, 6, 24].map((h) => (
                <td key={h}>{r.windows[h]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!!phase.totals?.length && (
        <details>
          <summary>
            Pooled counts by discovery source, window and denominator
          </summary>
          {phase.totals.map((t) => (
            <p key={[t.provider, t.h, t.T, t.universe].join("-")}>
              {t.provider} · +{t.h}h · ${t.T} · {t.universe}: {t.A}/{t.N}{" "}
              observed qualifying, {t.U} unknown, {t.B} below; missed-window N=
              {t.missed_N}. Bounds across all due members{" "}
              {percent(t.N + t.missed_N ? t.A / (t.N + t.missed_N) : null)} –{" "}
              {percent(
                t.N + t.missed_N
                  ? (t.A + t.U + t.missed_N) / (t.N + t.missed_N)
                  : null,
              )}
              .
            </p>
          ))}
        </details>
      )}
    </section>
  );
}
