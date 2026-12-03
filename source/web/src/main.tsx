import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { CardModel, Cohort, Manifest, Summary, read, utc } from "./contracts";
import { Credits } from "./components/Results";
import Report from "./pages/Report";
import { Pool } from "./pages/Pool";
import { Brief } from "./pages/Brief";
import "./style.css";

import { Hero } from "./components/Hero";
import { Matrix } from "./components/Matrix";
type Screen = {
  routeKey: string;
  manifest: Manifest;
  cohort?: Cohort;
  brief?: Summary;
  card?: CardModel;
};
function App() {
  const [hash, setHash] = useState(location.hash),
    [loaded, setScreen] = useState<Screen>(),
    [error, setError] = useState(""),
    [clock, setClock] = useState(Date.now());
  useEffect(() => {
    const update = () => setHash(location.hash);
    addEventListener("hashchange", update);
    const timer = setInterval(() => setClock(Date.now()), 30000);
    return () => {
      removeEventListener("hashchange", update);
      clearInterval(timer);
    };
  }, []);
  const [route, query] = (hash.slice(1) || "/").split("?"),
    [, page = "", id = ""] = route.split("/");
  const params = new URLSearchParams(query);
  const h = [0, 1, 6, 24].includes(Number(params.get("h") ?? 1))
    ? Number(params.get("h") ?? 1)
    : 1;
  const T = [500, 1000, 5000].includes(Number(params.get("T")))
    ? Number(params.get("T"))
    : 1000;
  const selected = params.get("c");
  const routeKey = JSON.stringify([page, id, selected]);
  const screen = loaded?.routeKey === routeKey ? loaded : undefined;
  useEffect(() => {
    let active = true;
    setScreen(undefined);
    setError("");
    async function load() {
      const manifest = await read<Manifest>("manifest.json");
      const data: Screen = { manifest, routeKey };
      if (page === "release") {
        if (!/^[a-zA-Z0-9_-]+$/.test(id)) throw Error("Invalid revision");
        data.card = await read<CardModel>("releases/" + id + "/card.json");
      } else if (page === "brief") {
        if (!/^[a-zA-Z0-9_-]+$/.test(id)) throw Error("Invalid revision");
        data.brief = await read<Summary>("briefs/" + id + ".json");
      } else if (page === "method") {
        /* Health is in the manifest. */
      } else if (page === "pool") {
        const path = manifest.pool_index[id];
        if (!path) throw Error("Pool unavailable");
        data.cohort = await read<Cohort>(path);
      } else if (page === "" || page === "cohort") {
        const wanted = page === "cohort" ? id : selected;
        const entry = wanted
          ? manifest.cohorts.find((x) => x.id === wanted)
          : (manifest.cohorts.find(
              (x) => manifest.phase2?.cohorts[x.id]?.qualified,
            ) ?? manifest.cohorts[0]);
        if (!entry) throw Error("Cohort unavailable");
        data.cohort = await read<Cohort>(entry.path);
      } else throw Error("Page unavailable");
      if (active) setScreen(data);
    }
    load().catch((e) => {
      if (active) setError(String(e.message));
    });
    return () => {
      active = false;
    };
  }, [page, id, selected]);
  const m = screen?.manifest,
    c = screen?.cohort;
  return (
    <>
      <nav>
        <a href="#/">After the Launch</a>
        <a href="#/method">Method & data health</a>
      </nav>
      <main>
        {error ? (
          <p role="alert">{error}</p>
        ) : !screen || !m ? (
          <p>Loading archived observations…</p>
        ) : (
          <>
            {screen.card ? (
              <Hero c={screen.card} />
            ) : page === "method" ? (
              <>
                <small>Research notes</small>
                <h1>Method & data health</h1>
                <p>
                  We freeze up to 20 previously unseen Solana pool addresses
                  from page one of the new-pools feed. Pilots use their actual
                  start time. Scheduled cohorts sample the first five minutes of
                  a UTC hour. DEX identifies the trading venue.
                </p>
                <h2>Reading the interval</h2>
                <p>
                  At 1, 6 and 24 hours we allow ten minutes to obtain a
                  same-address reserve reading. Zero is observed. Missing rows,
                  nulls and exhausted requests remain unknown. The lower bound
                  counts observed qualifying pools. The upper bound also counts
                  all unknowns. Known-only uses the observed denominator.
                </p>
                <p>
                  Estimated USD reserves can move with prices. A pool
                  observation cannot establish trading depth, fraud, withdrawal
                  or the fate of a token.
                </p>
                <h2>Collection health</h2>
                <p>
                  Metric v{m.metric_version} · {m.errors} request errors ·{" "}
                  {m.missed.length} missed discovery windows · Last successful
                  response{" "}
                  {m.last_success ? utc(m.last_success) : "unavailable"}
                </p>
                <ul>
                  {m.cohorts.map((x) => (
                    <li key={x.id}>
                      <a href={"#/cohort/" + x.id}>{x.id}</a> · sampled{" "}
                      {utc(x.t0)} · delay {x.delay_seconds.toFixed(1)} s
                    </li>
                  ))}
                </ul>
                <Matrix phase={m.phase2} />
                <Credits />
              </>
            ) : page === "brief" && screen.brief ? (
              <Brief s={screen.brief} />
            ) : page === "pool" && c ? (
              <Pool c={c} m={c.members.find((m) => m.address === id)!} />
            ) : c ? (
              <Report
                key={c.id}
                c={c}
                manifest={m}
                h={h}
                T={T}
                ledger={page === "cohort"}
              />
            ) : null}
            {page === "" && <Matrix phase={m.phase2} />}
            <footer>
              {clock - Date.parse(m.generated_at) >
              m.stale_after_minutes * 60000
                ? "Historical snapshot"
                : "Published snapshot"}{" "}
              · {utc(m.generated_at)}
            </footer>
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {location.pathname.includes("/embed/cohort/") ? (
      <main>
        <h1>Embed not found</h1>
        <p>This cohort or revision is unavailable.</p>
      </main>
    ) : (
      <App />
    )}
  </React.StrictMode>,
);
