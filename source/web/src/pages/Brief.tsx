import { useState } from "react";
import { Summary, pct, utc } from "../contracts";
import { Results } from "../components/Results";
export function Brief({ s }: { s: Summary }) {
  const [notice, setNotice] = useState("");
  const lines = [
    "After the Launch",
    s.cohort_id + " · " + s.universe,
    s.A + " of " + s.N + " pools reached $" + s.T + " at " + s.h + "h.",
    s.B +
      " below · " +
      s.U +
      " unknown · Range " +
      pct(s.lower) +
      " – " +
      pct(s.upper),
    utc(s.as_of),
    "Powered by CoinGecko API · https://www.coingecko.com/en/api",
    "On-chain data provided by GeckoTerminal · https://www.geckoterminal.com",
  ];
  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNotice("Copied");
    } catch {
      setNotice("Select and copy the text below.");
    }
  }
  function save() {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "900");
    svg.setAttribute("height", "320");
    lines.forEach((v, i) => {
      const t = document.createElementNS(svg.namespaceURI, "text");
      t.setAttribute("x", "24");
      t.setAttribute("y", String(35 + i * 40));
      t.setAttribute("font-size", "20");
      t.textContent = v;
      svg.appendChild(t);
    });
    const url = URL.createObjectURL(
      new Blob([new XMLSerializer().serializeToString(svg)], {
        type: "image/svg+xml",
      }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = s.revision + ".svg";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <>
      <small>Archived brief · Revision {s.revision}</small>
      <h1>Pool observation brief</h1>
      <Results s={s} />
      <p>
        {lines[1]} · As of {utc(s.as_of)}
      </p>
      <p>
        <a href={"#/cohort/" + s.cohort_id + "?h=" + s.h + "&T=" + s.T}>
          Open underlying ledger
        </a>{" "}
        · <a href="#/method">Method</a>
      </p>
      <div className="controls">
        <button onClick={() => copy(lines.join("\n") + "\n" + location.href)}>
          Copy text
        </button>
        <button onClick={() => copy(location.href)}>Copy link</button>
        <button onClick={save}>Download SVG</button>
      </div>
      <p role="status">{notice}</p>
      {notice.startsWith("Select") && (
        <textarea readOnly value={lines.join("\n") + "\n" + location.href} />
      )}
    </>
  );
}
