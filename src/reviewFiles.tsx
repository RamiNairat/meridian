import { useState, useRef, useEffect } from "react";
import { FileCheck2, ArrowRight, Download } from "lucide-react";
import { Template, Preview, Local, download, csv, send } from "./reviewData";
import { Warning, money } from "./shared";

const confirmations = [
  [
    "landed",
    "Costs include all per-unit landed costs. Net prices exclude selling fees.",
  ],
  [
    "simple",
    "One supplier, CAD, common lead time and full packs. No minimums, freight tiers, bundles, preorders, variable taxes or other order rules.",
  ],
  ["inbound_complete", "All open deliveries known at close are listed."],
  [
    "history_complete",
    "The sales file covers the review history. Availability flags describe historical stock.",
  ],
  ["separate", "The draft is unplaced and excludes committed deliveries."],
  ["no_open", "No open deliveries. Required for header-only inbound."],
  [
    "list_complete",
    "The item list is complete. Treat missing draft lines as zero units.",
  ],
  [
    "missing_zero",
    "The sales calendar is complete. Omitted dates had zero sales. Availability on those dates stays unknown.",
  ],
];
export function LoadFiles({
  template,
  review,
}: {
  template: Template;
  review: (payload: Local) => void;
}) {
  const [preview, set] = useState<Preview>(),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [mapping, map] = useState<Record<string, Record<string, string>>>({});
  const active = useRef<AbortController | null>(null),
    payload = useRef<Local | null>(null);
  const [columns, show] = useState<Preview["files"]>({});
  useEffect(() => () => active.current?.abort(), []);
  function invalidate() {
    active.current?.abort();
    set(undefined);
    fail("");
    payload.current = null;
    wait(false);
  }
  async function check(form: HTMLFormElement) {
    invalidate();
    const ctl = new AbortController();
    active.current = ctl;
    wait(true);
    try {
      const data = new FormData(form);
      const terms: Local["basket"]["terms"] = {
        lead: Number(data.get("lead")),
      };
      for (const key of ["store", "supplier", "asof", "budget", "holding"])
        terms[key] = String(data.get(key)).trim();
      for (const [key] of confirmations) terms[key] = data.has(key);
      const files: Local["basket"]["files"] = {};
      for (const key of Object.keys(template.columns)) {
        const file = data.get(key) as File;
        if (!file.name)
          throw Error(
            "Choose " + key + ".csv, including a header for an empty file.",
          );
        if (file.size > 750000)
          throw Error(key + ".csv exceeds 750,000 bytes.");
        let text = "";
        try {
          text = new TextDecoder("utf-8", { fatal: true }).decode(
            await file.arrayBuffer(),
          );
        } catch {
          throw Error(key + ".csv must use UTF-8.");
        }
        if (ctl.signal.aborted) return;
        files[key] = { text, mapping: mapping[key] || {} };
      }
      const basket = { terms, files };
      const next = await send<Preview>("preview", { basket }, ctl.signal);
      if (ctl.signal.aborted) return;
      set(next);
      show(next.files);
      if (next.preview_id)
        payload.current = { basket, preview_id: next.preview_id };
    } catch (e) {
      if (!ctl.signal.aborted) fail(String(e));
    } finally {
      if (!ctl.signal.aborted) wait(false);
    }
  }
  return (
    <form
      className="rvFiles"
      autoComplete="off"
      onChange={invalidate}
      onSubmit={(e) => {
        e.preventDefault();
        check(e.currentTarget);
      }}
    >
      <section className="panel rvPad">
        <h2>1 · Review details</h2>
        <p>
          Private files stay in this session. Changing tabs clears the review.
          Use product data only. Do not include personal information in any
          column.
        </p>
        <div className="rvFields">
          <label>
            Store
            <input required name="store" maxLength={60} />
          </label>
          <label>
            Supplier
            <input required name="supplier" maxLength={60} />
          </label>
          <label>
            Close of business
            <input required type="date" name="asof" />
          </label>
          <label>
            Budget · CAD
            <input required name="budget" inputMode="decimal" />
          </label>
          <label>
            Lead days · 0–21
            <input
              required
              type="number"
              min={0}
              max={21}
              step={1}
              name="lead"
            />
          </label>
          <label>
            Holding · CAD per unit-night
            <input required inputMode="decimal" name="holding" />
          </label>
        </div>
        <small>
          Weekly reviews · Order date is the next calendar day. Delivery
          precedes sales after the lead time.
        </small>
      </section>
      <section className="panel rvPad">
        <h2>2 · Load four files</h2>
        <p>
          Download filled templates and replace the sample rows. UTF-8 CSV · 750
          KB per file · 1.1 MB combined request. Map alternate headers after
          preview.
        </p>
        <div className="rvFileGrid">
          {Object.entries(template.columns).map(([name, fields]) => {
            const info = columns[name];
            return (
              <div key={name} className="rvFile">
                <div className="rvSpread">
                  <strong>{name}.csv</strong>
                  <button
                    type="button"
                    className="link"
                    aria-label={"Download " + name + " template"}
                    onClick={() =>
                      download(name + ".csv", template.files[name])
                    }
                  >
                    <Download />
                    Template
                  </button>
                </div>
                <small>{fields.join(" · ")}</small>
                <input
                  aria-label={name + ".csv"}
                  name={name}
                  required
                  type="file"
                  accept=".csv,text/csv"
                  onChange={() => {
                    show((prev) =>
                      Object.fromEntries(
                        Object.entries(prev).filter(([k]) => k !== name),
                      ),
                    );
                    map({ ...mapping, [name]: {} });
                  }}
                />
                {info?.columns.length > 0 && (
                  <details
                    key={info.columns.join("|")}
                    open={fields.some(
                      (k) => !info.columns.includes(mapping[name]?.[k] || k),
                    )}
                  >
                    <summary>
                      Map columns · {info.columns.length} headers
                    </summary>
                    {fields.map((k) => (
                      <label className="rvSpread" key={k}>
                        {k}
                        <select
                          aria-label={name + " " + k}
                          value={
                            mapping[name]?.[k] ??
                            (info.columns.includes(k) ? k : "")
                          }
                          onChange={(e) =>
                            map({
                              ...mapping,
                              [name]: { ...mapping[name], [k]: e.target.value },
                            })
                          }
                        >
                          <option value="">Choose column</option>
                          {info.columns.map((n) => (
                            <option key={n}>{n}</option>
                          ))}
                        </select>
                      </label>
                    ))}
                  </details>
                )}
                {preview && info && (
                  <div
                    className="rvScroll"
                    tabIndex={0}
                    role="region"
                    aria-label={name + " preview"}
                  >
                    <table>
                      <thead>
                        <tr>
                          {info.columns.map((n) => (
                            <th key={n}>{n}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {info.preview.map((row, i) => (
                          <tr key={i}>
                            {row.map((v, j) => (
                              <td key={j}>{v}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
      <section className="panel rvPad">
        <h2>3 · Confirm assumptions</h2>
        <p>
          Leave any unsupported condition unchecked for arithmetic checks only.
          The final three boxes apply when relevant.
        </p>
        <div className="rvChecks">
          {confirmations.map(([key, text]) => (
            <label key={key}>
              <input type="checkbox" name={key} />
              {text}
            </label>
          ))}
        </div>
        <button className="primary" disabled={busy}>
          <FileCheck2 />
          {busy ? "Checking…" : "Preview files"}
        </button>
        {error && <Warning>{error}</Warning>}
        {preview && preview.errors.length > 0 && (
          <div role="alert" className="rvErrors">
            <h3>Resolve these rows before review</h3>
            {preview.errors.map((v, i) => (
              <p key={i}>
                {v.file}
                {v.row ? " · row " + v.row : ""} — {v.error}
              </p>
            ))}
            <button
              type="button"
              onClick={() =>
                download(
                  "row-errors.csv",
                  csv([
                    ["file", "row", "error"],
                    ...preview.errors.map((v) => [v.file, v.row, v.error]),
                  ]),
                )
              }
            >
              Download errors
            </button>
            <small>Up to 60 errors per preview.</small>
          </div>
        )}
      </section>
      {preview?.preview_id && (
        <section className="panel rvPad">
          <h2>Original draft · {preview.submitted?.length} items</h2>
          <p>
            Check the submitted quantities before comparing. Reviewing locks
            this draft until the session is cleared.
          </p>
          <div
            className="rvScroll"
            tabIndex={0}
            role="region"
            aria-label="Submitted draft preview"
          >
            <table>
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Draft units</th>
                  <th>Pack size</th>
                  <th>Landed cost</th>
                </tr>
              </thead>
              <tbody>
                {preview.submitted?.map((r) => (
                  <tr key={r.sku}>
                    <td>{r.sku}</td>
                    <td>{r.units ?? "Missing"}</td>
                    <td>{r.pack}</td>
                    <td>{r.cost ? money(r.cost) : "Missing"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.blocked?.map((s) => (
            <p key={s}>{s}</p>
          ))}
          <button
            type="button"
            className="primary"
            onClick={() => {
              if (payload.current) review(payload.current);
            }}
          >
            Review this draft <ArrowRight />
          </button>
        </section>
      )}
    </form>
  );
}
