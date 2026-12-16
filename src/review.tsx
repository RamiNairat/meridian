import { useEffect, useState, useRef } from "react";
import { FileUp, RotateCcw, Trash2, ClipboardCheck } from "lucide-react";
import { Warning, api } from "./shared";
import { LoadFiles } from "./reviewFiles";
import { ReviewResult } from "./reviewResult";
import { Template, Result, Local, send } from "./reviewData";

import opening from "./opening.json";
const hosted = import.meta.env.MODE === "hosted";
export function Review() {
  const [hint, showHint] = useState(hosted);
  const [amount, setAmount] = useState("360.00");
  const [template, setTemplate] = useState<Template>(),
    [mode, choose] = useState<"example" | "private" | "empty">("example");
  const [r, set] = useState<Result | undefined>(
      hosted ? (opening as Result) : undefined,
    ),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [budget, cash] = useState("360.00"),
    [receipt, delivery] = useState(true);
  const [started, start] = useState(Date.now);
  const active = useRef<AbortController | null>(null),
    payload = useRef<Local | null>(null);
  const [session, fresh] = useState(0);
  function clear(next: "example" | "private" | "empty") {
    active.current?.abort();
    set(undefined);
    fail("");
    wait(false);
    payload.current = null;
    choose(next);
    fresh((n) => n + 1);
    start(Date.now());
    cash("360.00");
    setAmount("360.00");
    delivery(true);
    if (next === "example") void calculate({ budget: "360.00", receipt: true });
  }
  async function calculate(
    source: Local | { budget: string; receipt: boolean },
    edits: Record<string, number> | null = null,
  ) {
    active.current?.abort();
    const ctl = new AbortController();
    active.current = ctl;
    wait(true);
    fail("");
    set(undefined);
    try {
      const result = await send<Result>(
        "basket" in source ? "calculate" : "example",
        { ...source, edits },
        ctl.signal,
      );
      if (!ctl.signal.aborted) set(result);
    } catch (e) {
      if (!ctl.signal.aborted) fail(String(e));
    } finally {
      if (!ctl.signal.aborted) wait(false);
    }
  }
  useEffect(() => {
    const ctl = new AbortController();
    if (hosted) {
      return () => active.current?.abort();
    }
    api<Template>("review/templates", undefined, ctl.signal)
      .then((t) => {
        if (!ctl.signal.aborted) setTemplate(t);
      })
      .catch(() => {
        if (!ctl.signal.aborted)
          fail("File tools unavailable. Refresh the page to retry.");
      });
    void calculate({ budget: "360.00", receipt: true });
    const leave = () => clear("empty");
    window.addEventListener("pagehide", leave);
    return () => {
      ctl.abort();
      active.current?.abort();
      window.removeEventListener("pagehide", leave);
    };
  }, []);
  const local = mode === "private";
  return (
    <div className={hosted ? "rv rvHosted" : "rv"} key={session}>
      <div className="rvSpread rvTop">
        <div>
          <div className="eyebrow">
            <ClipboardCheck />
            {local
              ? "Private · Local session"
              : mode === "empty"
                ? "No active source"
                : hosted
                  ? "Live demo · Synthetic data"
                  : "Worked example · Synthetic"}{" "}
            · CAD
          </div>
          <h1>Review an order</h1>
        </div>
        <div className="rvButtons">
          {hosted && (
            <a
              className="rvSource"
              href="https://github.com/RamiNairat/meridian"
              target="_blank"
              rel="noreferrer"
            >
              GitHub ↗
            </a>
          )}
          {template && !template.readonly && !local && (
            <button onClick={() => clear("private")}>
              <FileUp />
              Load private files
            </button>
          )}
          <button onClick={() => clear("example")}>
            <RotateCcw />
            {mode === "example" ? "Reset example" : "Worked example"}
          </button>
          {mode !== "empty" && (
            <button onClick={() => clear("empty")}>
              <Trash2 />
              Clear session
            </button>
          )}
        </div>
      </div>
      {hint && mode === "example" && (
        <aside className="rvGuide">
          <span>
            <b>Would you reorder B?</b> Inspect the 12 units due tomorrow, then
            try the scenario without that delivery.
          </span>
          <button type="button" onClick={() => showHint(false)}>
            Got it
          </button>
        </aside>
      )}
      {mode === "empty" && (
        <div role="status" className="panel rvPad">
          Session cleared. Choose a source to begin.
        </div>
      )}
      {mode === "example" && (
        <div className="rvScenario">
          <span>
            {hosted
              ? "56 days of sales · A sells 2 units daily, B and C sell 1 each."
              : "56 days in stock · Constant daily sales of 2, 1 and 1 units for A, B and C."}{" "}
            {template?.readonly ? "Synthetic inputs only." : ""}
          </span>
          <label>
            Scenario
            <select
              value={
                receipt && ["360.00", "240.00"].includes(budget)
                  ? budget
                  : !receipt && budget === "360.00"
                    ? "none"
                    : "custom"
              }
              onChange={(e) => {
                const option = e.target.value;
                const next = {
                  budget: option === "none" ? "360.00" : option,
                  receipt: option !== "none",
                };
                setAmount(next.budget);
                cash(next.budget);
                delivery(next.receipt);
                calculate(next);
              }}
            >
              <option value="360.00">CAD 360 · B receipt due</option>
              <option value="240.00">CAD 240 · B receipt due</option>
              <option value="none">CAD 360 · No deliveries confirmed</option>
              {hosted &&
                !(
                  (receipt && ["360.00", "240.00"].includes(budget)) ||
                  (!receipt && budget === "360.00")
                ) && (
                  <option value="custom" disabled>
                    CAD {budget} · {receipt ? "B receipt due" : "No delivery"}
                  </option>
                )}
            </select>
          </label>
          {hosted && (
            <form
              className="rvBudget"
              onSubmit={(e) => {
                e.preventDefault();
                const value = Number(amount).toFixed(2);
                cash(value);
                calculate({ budget: value, receipt });
              }}
            >
              <label>
                Budget (CAD)
                <input
                  type="number"
                  inputMode="decimal"
                  required
                  min="0"
                  max="1000000"
                  step="0.01"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                />
              </label>
              <button disabled={busy}>Apply</button>
            </form>
          )}
        </div>
      )}
      {busy && (
        <p role="status">
          Checking quantities and reconciling the inventory ledger…
        </p>
      )}
      {error && (
        <Warning>
          {error}{" "}
          {hosted && mode === "example" && (
            <button onClick={() => calculate({ budget, receipt })}>
              Retry
            </button>
          )}
          {payload.current && (
            <button onClick={() => calculate(payload.current!)}>Retry</button>
          )}
        </Warning>
      )}
      {local && template && !payload.current && (
        <LoadFiles
          template={template}
          review={(v) => {
            payload.current = v;
            calculate(v);
          }}
        />
      )}
      {hosted && r?.run === opening.run && (
        <small className="rvProvenance">
          Precomputed opening order · Edits recalculate live.
        </small>
      )}
      {r && (
        <ReviewResult
          r={r}
          key={r.run}
          started={started}
          local={local}
          edit={(q) => calculate(payload.current || { budget, receipt }, q)}
        />
      )}
    </div>
  );
}
