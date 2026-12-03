import { useState } from "react";
import { CardModel, dataRoot, utc } from "../contracts";

export const percent = (x: number | null) =>
  x === null ? "—" : (100 * x).toFixed(1) + "%";
const pp = (x: number | null) => (x === null ? "—" : x.toFixed(1));
function safe(s: string) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
export function poster(c: CardModel) {
  function line(text: string, y: number, size: number, color = "#143e38") {
    return (
      '<text x="84" y="' +
      y +
      '" font-size="' +
      size +
      '" fill="' +
      color +
      '">' +
      safe(text) +
      "</text>"
    );
  }
  const lo = (c.lower ?? 0) * 1400,
    width = (c.width_pp ?? 0) * 14;
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900" font-family="sans-serif"><defs><pattern id="gap" width="12" height="12" patternUnits="userSpaceOnUse"><rect width="12" height="12" fill="#f3d9a9"/><path d="M-3 3l6 -6M0 12L12 0M9 15l6 -6" stroke="#975c22" stroke-width="3"/></pattern></defs><rect width="1600" height="900" fill="#f8f6f0"/>' +
    line("AFTER THE LAUNCH  /  SOLANA", 90, 28) +
    line(
      "At +" +
        c.h +
        "h, " +
        c.A +
        " of " +
        c.N +
        " pools met $" +
        c.T.toLocaleString("en") +
        ".",
      200,
      64,
    ) +
    line(
      "If missing = zero: " +
        percent(c.lower) +
        "   ·   Evidence range: " +
        percent(c.lower) +
        " – " +
        percent(c.upper),
      320,
      42,
    ) +
    '<rect x="84" y="376" width="1400" height="42" fill="#dbe2dd"/><rect x="84" y="376" width="' +
    lo +
    '" height="42" fill="#237763"/><rect x="' +
    (84 + lo) +
    '" y="376" width="' +
    width +
    '" height="42" fill="url(#gap)"/>' +
    line("0%", 460, 26) +
    '<text x="1484" y="460" text-anchor="end" font-size="26" fill="#143e38">100%</text>' +
    line(
      c.B +
        " below · " +
        c.U +
        " unknown · possible span " +
        pp(c.width_pp) +
        " percentage points · coverage " +
        percent(c.coverage),
      530,
      32,
    ) +
    line(
      c.cohort_id + " · " + c.universe + " · first observed " + utc(c.t0),
      606,
      26,
    ) +
    line(
      "Window " +
        utc(c.target_at) +
        " – " +
        utc(c.closes_at) +
        " · " +
        (c.observation_providers?.join(", ")??c.provider),
      651,
      24,
    ) +
    line(c.revision + " · cutoff " + utc(c.as_of), 697, 21) +
    line(c.attribution, 803, 32) +
    line(
      "Powered by CoinGecko API · coingecko.com/en/api     |     On-chain data provided by GeckoTerminal · geckoterminal.com",
      854,
      22,
    ) +
    "</svg>"
  );
}
async function download(c: CardModel, format: "svg" | "png") {
  const blob = new Blob([poster(c)], { type: "image/svg+xml;charset=utf-8" });
  const source = URL.createObjectURL(blob);
  let file = source;
  try {
    if (format === "png") {
      const image = new Image();
      image.src = source;
      await image.decode();
      const canvas = document.createElement("canvas");
      canvas.width = 1600;
      canvas.height = 900;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw Error();
      ctx.drawImage(image, 0, 0);
      const png = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, "image/png"),
      );
      if (!png) throw Error();
      file = URL.createObjectURL(png);
    }
    const a = document.createElement("a");
    a.download = c.revision + "." + format;
    a.href = file;
    document.body.append(a);
    a.click();
    a.remove();
  } finally {
    setTimeout(() => {
      URL.revokeObjectURL(source);
      if (file !== source) URL.revokeObjectURL(file);
    }, 5000);
  }
}
function absolute(path: string) {
  return new URL(path, document.baseURI).href;
}
export function Share({ c }: { c: CardModel }) {
  const [fallback, setFallback] = useState(""),
    [note, setNote] = useState("");
  const embed = absolute(
    "./embed/cohort/" + c.cohort_id + "/" + c.revision + "/",
  );
  const zip = absolute(dataRoot + "releases/" + c.revision + "/audit.zip");
  const brief = absolute("#/release/" + c.revision);
  const thread = [
    "1/4 " +
      c.cohort_id +
      " (first observed " +
      utc(c.t0) +
      "). At +" +
      c.h +
      "h, " +
      c.A +
      "/" +
      c.N +
      " pools in " +
      c.universe +
      " met $" +
      c.T +
      " in USD reserves.",
    "2/4 " +
      c.B +
      " below, " +
      c.U +
      " unknown. Treating missing as zero gives " +
      percent(c.lower) +
      ". The evidence permits " +
      percent(c.lower) +
      " to " +
      percent(c.upper) +
      ", a span of " +
      pp(c.width_pp) +
      " percentage points.",
    "3/4 Frozen venues: " +
      c.venues
        .filter((v) => v.N)
        .map((v) => v.name + " " + v.N)
        .join(", ") +
      ". Solana mainnet account checks with valid results: " +
      c.rpc.checked +
      ".",
    "4/4 Powered by CoinGecko API https://www.coingecko.com/en/api · On-chain data provided by GeckoTerminal https://www.geckoterminal.com · Fixed brief " +
      brief +
      " · Audit ZIP " +
      zip,
  ].join("\n\n");
  async function copy(s: string) {
    try {
      await navigator.clipboard.writeText(s);
      setFallback("");
      setNote("Copied");
    } catch {
      setFallback(s);
      setNote("Select and copy the text below.");
    }
  }
  async function save(format: "svg" | "png") {
    try {
      await download(c, format);
      setNote(format.toUpperCase() + " ready");
    } catch {
      setNote("Image export unavailable. Use SVG or copy the text.");
    }
  }
  return (
    <>
      <div className="controls">
        <button onClick={() => save("png")}>Download PNG</button>
        <button onClick={() => save("svg")}>Download SVG</button>
        <button
          onClick={() =>
            copy(
              '<iframe title="After the Launch cohort" src="' +
                embed +
                '" width="100%" style="aspect-ratio:16/9;border:0;height:auto"></iframe>',
            )
          }
        >
          Copy embed
        </button>
        <button onClick={() => copy(thread)}>Copy X thread</button>
        <a download href={zip}>
          Audit ZIP
        </a>
      </div>
      <p role="status">{note}</p>
      {fallback && (
        <textarea
          readOnly
          value={fallback}
          onFocus={(e) => e.target.select()}
        />
      )}
    </>
  );
}
