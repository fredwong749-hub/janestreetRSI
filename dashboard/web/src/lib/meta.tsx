/** App-wide live metadata for page headers: snapshot id, as-of, running jobs (polls /api/overview). */
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, dataOf, type Result } from "../api/client";
import type { Overview } from "../api/types";
import { useApi } from "../api/useApi";

interface Meta {
  overview: Result<Overview>;
  overviewData: Overview | undefined;
  /** Wall time the overview was last loaded (the header's "as of"). */
  asOf: Date | null;
  reload: () => void;
}

const Ctx = createContext<Meta>({ overview: { state: "loading" }, overviewData: undefined, asOf: null, reload: () => {} });

export const POLL_MS = 10_000;

export function MetaProvider({ children }: { children: ReactNode }) {
  const [overview, reload] = useApi(api.overview, [], { pollMs: POLL_MS });
  const [asOf, setAsOf] = useState<Date | null>(null);
  useEffect(() => {
    if (overview.state === "loaded" || overview.state === "empty") setAsOf(new Date());
  }, [overview]);
  return <Ctx.Provider value={{ overview, overviewData: dataOf(overview), asOf, reload }}>{children}</Ctx.Provider>;
}

export const useMeta = () => useContext(Ctx);

/** Honesty banners (DESIGN §1.8). Pages show the relevant one; the API's own banner text wins when present. */
export const BANNERS = {
  pnl: "All PnL shown here is UNVALIDATED (player side): Rubric D is not passed and no strategy has a scored trial.",
  research: "Hypotheses closed with 0 scored trials, N = 0. No model has passed Gate 0 — \"best\" means best by the pre-registered line, not a validated model.",
  gate0: "No model has passed Gate 0.",
  toy: "Toy strategies (toy_fixed, toy_mixed, infra_d_toy) are the only engine runs; their PnL says nothing about any hypothesis.",
} as const;

export const IS_MOCK = import.meta.env.MODE === "mock";

/** Research banner with the live counts from /api/overview (falls back to the static text while loading). */
export function useResearchBanner(): string {
  const { overviewData: o } = useMeta();
  if (!o) return BANNERS.research;
  const h = o.hypotheses;
  return `${h.closed} hypotheses closed (alive ${h.alive}, held ${h.held}, blocked ${h.blocked}), 0 scored trials, N = ${h.N}. No model has passed Gate 0 — "best" means best by the pre-registered line, not a validated model.`;
}
