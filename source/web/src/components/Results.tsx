import { pct, Summary } from "../contracts";
export function Credits() {
  return (
    <p className="credits">
      <a href="https://www.coingecko.com/en/api">Powered by CoinGecko API</a> ·{" "}
      <a href="https://www.geckoterminal.com">
        On-chain data provided by GeckoTerminal
      </a>
    </p>
  );
}
export function Results({ s }: { s: Summary }) {
  return (
    <section>
      <h2>
        {s.A} of {s.N} pools reached ${s.T.toLocaleString("en")} at {s.h}h
      </h2>
      <div className="band" aria-hidden>
        {[s.A, s.B, s.U].map((n, i) => (
          <i key={i} style={{ flex: n }} />
        ))}
      </div>
      <div className="counts">
        <span>
          <b>{s.A}</b> At or above
        </span>
        <span>
          <b>{s.B}</b> Below
        </span>
        <span>
          <b>{s.U}</b> Unknown
        </span>
      </div>
      <p>
        Full cohort range{" "}
        <strong>
          {pct(s.lower)} – {pct(s.upper)}
        </strong>{" "}
        · Coverage {pct(s.coverage)}
      </p>
      <p>
        Known readings only <strong>{pct(s.known_only)}</strong> ({s.A}/
        {s.A + s.B})
      </p>
      <Credits />
    </section>
  );
}
