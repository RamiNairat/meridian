import { useEffect, useRef, ReactNode, useState } from "react";
import { X, AlertTriangle } from "lucide-react";
export type Scenario = {
  budget: number;
  delay: number;
  service: number;
  holding: number;
  premium: number;
};
export type Totals = {
  spend: number;
  remaining: number;
  objective: number;
  contribution: number;
  fill: number | null;
  lost: number;
  units: number;
  lines: number;
};
export type Row = {
  id: number;
  store: string;
  name: string;
  sku: string;
  supplier: string;
  department: string;
  pack: number;
  cost: number;
  price: number;
  cap: number;
  lead: number;
  stock: number;
  inbound: number[];
  in_transit: number;
  expected: number;
  early: number;
  lost: number;
  risk: number;
  target: number;
  need: number;
  request: number;
  reason: string;
  packs: number;
  units: number;
  spend: number;
  gain: number;
  next_gain: number | null;
  rule: number;
};
export type Plan = {
  version: string;
  model: string;
  model_version: string;
  run: string;
  params: Scenario;
  asof: string;
  summary: Totals;
  rule: Totals;
  greedy: Totals;
  proportional: Totals;
  rows: Row[];
  elapsed: number;
  status: string;
};
export const initial: Scenario = {
  budget: 1500000,
  delay: 0,
  service: 0.9,
  holding: 2,
  premium: 0,
};
export const solverLabel = (status: string) =>
  status
    .replace("deadline before DP", "time limit before exact search")
    .replace("deadline before MILP", "time limit before integer solve")
    .replace("not returned incumbent", "no incumbent")
    .replace("time or iteration limit · validated incumbent", "solver limit")
    .replace("deadline while waiting", "solver time limit")
    .replace("deadline in queue", "queue time limit");
export const money = (v: number) =>
  (v / 100).toLocaleString("en-CA", { currency: "CAD", style: "currency" });
export const num = (v: number | null, d = 0) =>
  v == null ? "—" : v.toLocaleString("en-CA", { maximumFractionDigits: d });
export const pct = (v: number | null) =>
  v == null ? "—" : (v * 100).toFixed(1) + "%";
export const date = (iso: string, offset = 0) =>
  new Date(Date.parse(iso) + offset * 86400000).toISOString().slice(0, 10);
export const short = (iso: string, offset = 0) =>
  new Date(date(iso, offset)).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
export const changed = (a: Row, b: Row) =>
  a.packs !== b.packs || a.lead !== b.lead;
export async function request(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
) {
  const r = await fetch(
    "/api/" + path,
    body !== undefined
      ? {
          method: "POST",
          body: JSON.stringify(body),
          headers: { "Content-Type": "application/json" },
          signal,
        }
      : { signal },
  );
  if (!r.ok)
    throw Error(
      r.status === 413
        ? "File too large. Choose a CSV below 1 MB."
        : r.status === 422
          ? "Check the supplied values."
          : "Request failed (" + r.status + "). Please try again.",
    );
  return r;
}
export async function api<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  return (await request(path, body, signal)).json();
}
export function useLoad<T>(url: string) {
  const [value, set] = useState<{ url: string; data?: T; error?: string }>({
    url: "",
  });
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    set({ url });
    api<T>(url, undefined, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) set({ url, data });
      })
      .catch((e) => {
        if (!controller.signal.aborted) set({ url, error: String(e) });
      });
    return () => controller.abort();
  }, [url, attempt]);
  return {
    data: url === value.url ? value.data : undefined,
    loading: value.error ? (
      <div role="alert">
        {value.error} <button onClick={() => retry(attempt + 1)}>Retry</button>
      </div>
    ) : (
      <p role="status">Loading…</p>
    ),
  };
}
export function Dialog({
  title,
  close,
  children,
  wide = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      onCancel={close}
      aria-label={title}
    >
      <header>
        <h2>{title}</h2>
        <button aria-label="Close" className="icon" onClick={close}>
          <X />
        </button>
      </header>
      <div className="inside">{children}</div>
    </dialog>
  );
}
export function Warning({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="warning">
      <AlertTriangle />
      {children}
    </div>
  );
}
export function Policies({ p }: { p: Plan }) {
  return (
    <>
      <h3>Full plan · protection periods</h3>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Expected outcome</th>
              <th>Cover rule</th>
              <th>Greedy</th>
              <th>Proportional</th>
              <th>Plan</th>
            </tr>
          </thead>
          <tbody>
            {(
              [
                "spend",
                "remaining",
                "units",
                "lost",
                "fill",
                "objective",
                "contribution",
              ] as const
            ).map((k, i) => (
              <tr key={k}>
                <td>
                  {
                    [
                      "Spend",
                      "Remaining",
                      "Ordered units",
                      "Units short",
                      "Unit fill rate",
                      "Increment over no order",
                      "Contribution",
                    ][i]
                  }
                </td>
                {[p.rule, p.greedy, p.proportional, p.summary].map((x, j) => (
                  <td key={j}>
                    {k === "fill"
                      ? pct(x[k])
                      : k === "lost" || k === "units"
                        ? num(x[k], 1)
                        : money(x[k])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Each line covers lead time plus seven days. The cover rule funds the
        lowest days of supply first, up to profitable packs. All four policies
        share costs, pack limits and demand paths.
      </p>
      <p>
        Contribution is sales less landed cost on sold units and{" "}
        {p.params.holding}¢ per unit per night. Ending goods retain landed cost.
        Fill is the share of expected units served. Changing lead times changes
        the dates included in these totals.
      </p>
      <small>
        {solverLabel(p.status)} · Run {p.run} · {Math.round(p.elapsed * 1000)}{" "}
        ms solve
      </small>
    </>
  );
}
