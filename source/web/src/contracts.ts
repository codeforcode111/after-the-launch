export type Summary = {
  A: number;
  B: number;
  U: number;
  N: number;
  lower: number | null;
  upper: number | null;
  known_only: number | null;
  coverage: number | null;
  pair_count: number;
  median_change: number | null;
  revision: string;
  T: number;
  h: number;
  universe: string;
  as_of: string;
  cohort_id: string;
};
export type Observation = {
  dex_id?: string | null;
  h: number;
  observed_at: string;
  target_at: string;
  reserve_usd: number | null;
  change_pct: number | null;
  fetch_id: number;
  read_status: string;
  migration_to: string | null;
};
export type Member = {
  address: string;
  reported_name: string | null;
  dex_id: string | null;
  created_at: string | null;
  baseline_r_usd: number | null;
  observations: Observation[];
  ohlcv: null | { fetch_id: number; values: number[][] };
};
export type Cohort = {
  id: string;
  t0: string;
  scheduled_at: string;
  provider: string;
  membership_sha: string;
  N: number;
  members: Member[];
  windows: Record<
    number,
    {
      status: string;
      target_at: string;
      closes_at: string;
      summaries: Summary[];
    }
  >;
};
export type Manifest = {
  phase2?: Phase2;
  pool_index: Record<string, string>;
  generated_at: string;
  last_success: string | null;
  metric_version: string;
  missed: string[];
  errors: number;
  stale_after_minutes: number;
  briefs: string[];
  cohorts: {
    id: string;
    path: string;
    t0: string;
    delay_seconds: number;
    mature_1h: boolean;
  }[];
};
export const dataRoot = "./data/v1/";
export const pct = (n: number | null) =>
  n === null
    ? "Unavailable"
    : new Intl.NumberFormat("en", {
        style: "percent",
        maximumFractionDigits: 1,
      }).format(n);
export const utc = (s: string) =>
  new Date(s).toISOString().replace("T", " ").slice(0, 19) + " UTC";
export function observation(m: Member, h: number) {
  const rows = m.observations.filter((o) => o.h === h);
  return rows.find((o) => o.read_status === "ok") ?? rows.at(-1);
}
export async function read<T>(path: string): Promise<T> {
  const r = await fetch(dataRoot + path);
  if (!r.ok || r.headers.get("content-type")?.includes("text/html"))
    throw new Error("Snapshot unavailable (" + r.status + ")");
  return r.json();
}

export type Release = { path: string; archive: string; revision: string };
export type Phase2 = {
  cohorts: Record<
    string,
    {
      qualified: boolean;
      windows: Record<number, string>;
      cards: Record<string, Release>;
    }
  >;
  matrix: {
    id: string;
    scheduled_at: string;
    discovery: string;
    windows: Record<number, string>;
  }[];
  totals?: {
    provider: string;
    h: number;
    T: number;
    universe: string;
    N: number;
    A: number;
    B: number;
    U: number;
    missed_N: number;
  }[];
};
export type Flag = {
  decline: string;
  activity: string;
  ratio: number | null;
  buys: number | null;
  sells: number | null;
  volume: number | null;
};
export type CardModel = Summary & {
  membership_sha: string;
  window_status: string;
  t0: string;
  observed_range: string[];
  target_at: string;
  closes_at: string;
  width_pp: number | null;
  evidence_href: string;
  attribution: string;
  provider: string;
  brief_revision: string;
  observation_providers?: string[];
  venues: (Pick<
    Summary,
    "A" | "B" | "U" | "N" | "lower" | "upper" | "coverage" | "pair_count"
  > & { name: string; median_ratio: number | null })[];
  flags: Record<string, Flag>;
  rpc: {
    status: string;
    checked: number;
    attempted: number;
    U: number;
    eligible: number;
    slot?: number;
    response_at?: string;
    rows: Record<
      string,
      {
        status: string;
        reason: string;
        delay_seconds?: number;
        owner?: string;
        lamports?: number;
      }
    >;
  };
};
