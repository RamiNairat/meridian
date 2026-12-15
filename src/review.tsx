import { useEffect, useState, useRef } from "react";
import { FileUp, RotateCcw, Trash2, ClipboardCheck } from "lucide-react";
import { Warning, api } from "./shared";
import { LoadFiles } from "./reviewFiles";
import { ReviewResult } from "./reviewResult";
import { Template, Result, Local, send } from "./reviewData";

export function Review() {
  const [template, setTemplate] = useState<Template>(),
    [mode, choose] = useState<"example" | "private" | "empty">("example");
  const [r, set] = useState<Result>(),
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
    <div className="rv" key={session}>
      <div className="rvSpread rvTop">
        <div>
          <div className="eyebrow">
            <ClipboardCheck />
            {local
              ? "Private · Local session"
              : mode === "empty"
                ? "No active source"
                : "Worked example · Synthetic"}{" "}
            · CAD
          </div>
          <h1>Review an order</h1>
        </div>
        <div className="rvButtons">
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
      {mode === "empty" && (
        <div role="status" className="panel rvPad">
          Session cleared. Choose a source to begin.
        </div>
      )}
      {mode === "example" && (
        <div className="rvScenario">
          <span>
            56 days in stock · Constant daily sales of 2, 1 and 1 units for A, B
            and C. {template?.readonly ? "Synthetic inputs only." : ""}
          </span>
          <label>
            Scenario
            <select
              value={receipt ? budget : "none"}
              onChange={(e) => {
                const option = e.target.value;
                const next = {
                  budget: option === "none" ? "360.00" : option,
                  receipt: option !== "none",
                };
                cash(next.budget);
                delivery(next.receipt);
                calculate(next);
              }}
            >
              <option value="360.00">CAD 360 · B receipt due</option>
              <option value="240.00">CAD 240 · B receipt due</option>
              <option value="none">CAD 360 · No deliveries confirmed</option>
            </select>
          </label>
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
