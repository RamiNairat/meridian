import { useState } from "react";
import { ArrowRight, History, FileUp, Download, Database } from "lucide-react";
import {
  api,
  solverLabel,
  Plan,
  Warning,
  useLoad,
  pct,
  num,
  money,
  date,
  short,
} from "./shared";
import { Upload } from "./upload";
type Score = {
  mae: number | null;
  wape: number | null;
  bias: number | null;
  n: number;
  series: number;
};
type Fold = {
  start: string;
  end: string;
  metrics: Record<string, Score>;
  segments: Record<string, Record<string, Score>>;
};
type Report = {
  winner: string;
  dataset: string;
  coverage: number;
  width: number;
  eligible: number;
  validation: Record<string, Score>;
  folds: Fold[];
  hash: string;
  failure: { date: string; series: string; actual: number; forecast: number };
  audit?: {
    raw: number;
    sale_lines: number;
    return_lines: number;
    net_pence: number;
    excluded: Record<string, number>;
    zero_days: number;
    selection_end: string;
  };
};
export function Models() {
  const { data, loading } = useLoad<{ demo: Report; uci: Report | null }>(
    "models",
  );
  const [uk, switchTo] = useState(false),
    [segment, setSegment] = useState("All");
  const r = uk ? data?.uci : data?.demo;
  if (!data) return loading;
  if (!r)
    return (
      <Warning>
        Run the UCI evaluation to enable this dataset.{" "}
        <button onClick={() => switchTo(false)}>GTA</button>
      </Warning>
    );
  const last = r.folds[3];
  const score = (f: Fold, m: string) =>
    segment === "All" ? f.metrics[m] : f.segments[m][segment];
  const bad = r.failure;
  return (
    <div className="two">
      <section className="panel block">
        <div className="tabs">
          <button aria-pressed={!uk} onClick={() => switchTo(false)}>
            GTA simulation · CAD
          </button>
          <button aria-pressed={uk} onClick={() => switchTo(true)}>
            UCI Online Retail · GBP
          </button>
        </div>
        <div className="banner">
          <div className="eyebrow">
            Selected on validation · {r.eligible} series
          </div>
          <h2>{r.winner}</h2>
          <p>
            Lowest mean absolute error across three 28-day windows. All models
            use the same products and dates.
          </p>
        </div>
        <h3>
          Validation · {r.folds[0].start} to {r.folds[2].end}
        </h3>
        <Metrics values={r.validation} winner={r.winner} />
        <div className="split">
          <h3>
            Holdout · {last.start} to {last.end}
          </h3>
          <select
            aria-label="Holdout segment"
            value={segment}
            onChange={(e) => setSegment(e.target.value)}
          >
            {["All", "Regular", "Sparse"].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </div>
        <Metrics
          values={Object.fromEntries(
            Object.keys(last.metrics).map((m) => [m, score(last, m)]),
          )}
          winner={r.winner}
        />
        <p>
          Sparse means fewer than 14 selling days in the 28 days before
          validation. A dash indicates an empty sample or undefined ratio.
        </p>
        <details>
          <summary>Review the three validation windows</summary>
          {r.folds.slice(0, 3).map((f) => (
            <div key={f.start}>
              <h3>
                {f.start} to {f.end}
              </h3>
              <Metrics values={f.metrics} winner={r.winner} />
            </div>
          ))}
        </details>
      </section>
      <aside className="panel block">
        <div className="eyebrow">All holdout series</div>
        <h2>{pct(r.coverage)} coverage</h2>
        <p>
          The central 80% prediction band averaged {num(r.width, 1)} units wide.
          It samples intact 28-day validation error paths, scaled to the
          forecast.
        </p>
        <h3>Largest absolute miss</h3>
        <div className="warning">
          {bad.series} on {bad.date} · forecast {num(bad.forecast, 1)} units,
          observed {num(bad.actual)}.
        </div>
        <h3>Scope and limits</h3>
        {r.audit ? (
          <>
            <p>
              The audit inspected this final period. Treat new comparisons as
              exploratory. Observed UK sales only. Top 100 products by selling
              days through {r.audit.selection_end}, minimum 45. Boundary dates
              removed, {r.audit.zero_days} interior dates without sales retained
              as zeros.
            </p>
            <p>
              {num(r.audit.raw)} lines = {num(r.audit.sale_lines)} sales +{" "}
              {num(r.audit.return_lines)} returns +{" "}
              {num(Object.values(r.audit.excluded).reduce((a, b) => a + b, 0))}{" "}
              exclusions. Net £
              {(r.audit.net_pence / 100).toLocaleString("en-GB", {
                minimumFractionDigits: 2,
              })}{" "}
              across retained lines.
            </p>
            <a href="https://doi.org/10.24432/C5BW33">
              Daqing Chen · UCI 352 · CC BY 4.0
            </a>
          </>
        ) : (
          <p>
            Store × SKU gross sales, including scheduled promotions. All series
            with a sale in the 28 days before validation qualify. Stockouts
            suppress observed sales. New lines outside the evaluation still
            receive forecasts.
          </p>
        )}
        <p>
          Boosting rolls predictions forward using calendar, promotion, lag and
          prior-window features. MAE is in units per day. WAPE divides absolute
          errors by actual units. Positive bias means overforecasting.
        </p>
        <small>Source SHA-256 · {r.hash}</small>
      </aside>
    </div>
  );
}
function Metrics({
  values,
  winner,
}: {
  values: Record<string, Score>;
  winner: string;
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {["Model", "MAE", "WAPE", "Bias", "Rows"].map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries(values).map(([m, v]) => (
            <tr className={m === winner ? "highlight" : ""} key={m}>
              <td>{m}</td>
              <td>{num(v.mae, 3)}</td>
              <td>{pct(v.wape)}</td>
              <td>{pct(v.bias)}</td>
              <td>{num(v.n)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
type Result = {
  fill: number;
  spend: number;
  lost: number;
  ending: number;
  pipeline: number;
  reserve: number;
  contribution: number;
  sensitive: number;
  weeks: { date: string; units: number; spend: number; status: string }[];
};
type ReplayData = {
  rule: Result;
  optimized: Result;
  greedy: Result;
  proportional: Result;
  demand: number;
  start: string;
  end: string;
};
export function Replay({ p }: { p: Plan }) {
  const [offset, set] = useState(28),
    [result, reveal] = useState<ReplayData>(),
    [error, fail] = useState(""),
    [loading, wait] = useState(false);
  async function run() {
    wait(true);
    fail("");
    try {
      reveal(await api<ReplayData>("replay/" + offset, p.params));
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const s = p.params;
  return (
    <div className="two">
      <section className="panel block">
        <div className="eyebrow inline">
          <History /> GTA simulation · four weekly decisions
        </div>
        <h2>Return to {short(p.asof, -offset)}, 2025</h2>
        <div className="inline wrap">
          <select
            aria-label="Order date"
            value={offset}
            disabled={loading}
            onChange={(e) => {
              set(+e.target.value);
              reveal(undefined);
            }}
          >
            {[56, 49, 42, 35, 28].map((n) => (
              <option key={n} value={n}>
                {date(p.asof, -n)}
              </option>
            ))}
          </select>
          <button className="primary" disabled={loading} onClick={run}>
            {loading ? "Simulating…" : "Reveal outcomes"} <ArrowRight />
          </button>
        </div>
        {error && <Warning>{error}</Warning>}
        {!result ? (
          <div className="banner">
            <h3>What could the buyer know?</h3>
            <p>
              Sales through {date(p.asof, -offset - 1)}, current inventory,
              outstanding shipments and scheduled promotions. Each policy gets{" "}
              {money(s.budget)} every Monday. Unspent cash expires.
            </p>
            <p>
              Reveal the next 28 days to see the effect of orders arriving after
              demand has already passed.
            </p>
          </div>
        ) : (
          <>
            {result.optimized.weeks.some((w) => w.status !== "Optimal") && (
              <Warning>
                Replay includes feasible fallback orders. Optimality is
                unproven. Review weekly solver statuses below.
              </Warning>
            )}
            <div className="banner">
              <div className="eyebrow">
                {result.start} — {result.end}
              </div>
              <h2>
                {money(
                  result.optimized.contribution - result.greedy.contribution,
                )}{" "}
                difference
              </h2>
              <p>
                Simulated contribution versus greedy allocation on{" "}
                {num(result.demand)} units of demand. Lost units · plan{" "}
                {num(result.optimized.lost)} versus greedy{" "}
                {num(result.greedy.lost)}.
              </p>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Simulated outcome</th>
                    <th>Cover rule</th>
                    <th>Greedy</th>
                    <th>Proportional</th>
                    <th>Plan</th>
                  </tr>
                </thead>
                <tbody>
                  {(
                    [
                      "fill",
                      "lost",
                      "spend",
                      "ending",
                      "pipeline",
                      "reserve",
                      "contribution",
                      "sensitive",
                    ] as const
                  ).map((k, i) => (
                    <tr
                      key={k}
                      className={k === "contribution" ? "highlight" : ""}
                    >
                      <td>
                        {
                          [
                            "Unit fill rate",
                            "Lost units",
                            "Spend",
                            "Ending units",
                            "In transit",
                            "Terminal penalty",
                            "Contribution",
                            "At " + (s.holding + 2) + "¢ holding",
                          ][i]
                        }
                      </td>
                      {[
                        result.rule,
                        result.greedy,
                        result.proportional,
                        result.optimized,
                      ].map((a, j) => (
                        <td key={j}>
                          {i === 0
                            ? pct(a[k])
                            : [1, 3, 4].includes(i)
                              ? num(a[k])
                              : money(a[k])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <h3>Weekly orders</h3>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Review</th>
                    <th>Rule units</th>
                    <th>Plan units</th>
                    <th>Plan spend</th>
                    <th>Solver</th>
                  </tr>
                </thead>
                <tbody>
                  {result.optimized.weeks.map((w, i) => (
                    <tr key={i}>
                      <td>{w.date}</td>
                      <td>{result.rule.weeks[i].units}</td>
                      <td>{w.units}</td>
                      <td>{money(w.spend)}</td>
                      <td>{solverLabel(w.status)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
      <aside className="panel block">
        <div className="eyebrow">Frozen assumptions</div>
        <h2>{money(s.budget)} / week</h2>
        <p>
          Northline +{s.delay} days · {pct(s.service)} request quantile ·{" "}
          {s.holding}¢ daily holding. Change assumptions in Order plan.
        </p>
        <h3>Same starting point</h3>
        <p>
          All four policies receive identical inventory, inbound orders,
          supplier terms and simulated demand. The cover rule funds the lowest
          days of supply first. The optimizer values sales after arrival.
        </p>
        <p>
          Greedy buys positive marginal value per dollar in descending order.
          Proportional splits spend by capped request cost. Plan service weight
          is {money(s.premium)} per unit.
        </p>
        <h3>Independent decisions</h3>
        <p>
          Only the simulator sees hidden demand. Each policy forecasts
          recursively using its own observed sales. Training and validation stop
          before the earliest replay. Returns are excluded during replay.
        </p>
        <h3>At the finish</h3>
        <p>
          Remaining units retain landed cost. A one-week cover deficit after
          firm inbound incurs 10% of missed unit margin, using initial trailing
          sales. Sensitivity adds 2¢ per unit-night to the same paths.
        </p>
      </aside>
    </div>
  );
}

type Period = {
  revenue: number;
  units: number;
  sold: number;
  returned: number;
  margin?: number;
  start: string;
  end: string;
  complete: boolean;
  mix: { sku: string; units: number; revenue: number }[];
};
type Sales = {
  rows: number;
  first: string;
  last: string;
  current: Period;
  prior: Period | null;
};
type Imported = Sales & {
  key: string;
  batches?: string[];
  hash: string;
  start: string;
  end: string;
  net: number;
  units: number;
  returns: number;
  forecast: { sku: string; store: string; daily: number; total: number }[];
};
type Quality = {
  pipeline: { id: string; stage: string; status: string }[];
  demo: Sales;
  meta: {
    hash: string;
    run: string;
    orders: number;
    rows: number;
    units: number;
  };
  readonly: boolean;
  uploads?: {
    active: Imported | null;
    runs: {
      id: string;
      at: string;
      hash: string;
      rows: number;
      status: string;
      errors: { row: number; error: string }[];
    }[];
  };
};
export function DataView() {
  const [seq, refresh] = useState(0),
    [local, switchTo] = useState(false),
    [upload, show] = useState(false);
  const { data, loading } = useLoad<Quality>("data?v=" + seq);
  if (!data) return loading;
  const active = (local && data.uploads?.active) || null;
  const d = active || data.demo;
  const cur = d.current;
  return (
    <div className="two">
      <section className="panel block">
        <div className="split wrap">
          <div className="tabs">
            <button aria-pressed={!active} onClick={() => switchTo(false)}>
              {active ? "Restore GTA demo" : "GTA simulation"}
            </button>
            {data.uploads?.active && (
              <button aria-pressed={!!active} onClick={() => switchTo(true)}>
                My sales
              </button>
            )}
          </div>
          {!data.readonly && (
            <button className="primary" onClick={() => show(true)}>
              <FileUp /> Import CSV
            </button>
          )}
        </div>
        <h2>Net sales · {money(cur.revenue)}</h2>
        <p>
          {cur.start} to {cur.end} · CAD ·{" "}
          {cur.complete ? "28 days" : "partial period"}
          {d.prior
            ? " vs " +
              d.prior.start +
              " to " +
              d.prior.end +
              (d.prior.complete ? "" : " (partial)")
            : ""}
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th>Current</th>
                <th>Prior</th>
              </tr>
            </thead>
            <tbody>
              {(
                ["revenue", "sold", "returned", "units", "margin"] as const
              ).map(
                (k, i) =>
                  cur[k] != null && (
                    <tr key={k}>
                      <td>
                        {
                          [
                            "Net sales",
                            "Gross units",
                            "Returns",
                            "Net units",
                            "Gross margin",
                          ][i]
                        }
                      </td>
                      {[cur, d.prior].map((v, j) => (
                        <td key={j}>
                          {v?.[k] == null
                            ? "—"
                            : i === 0 || i === 4
                              ? money(v[k]!)
                              : num(v[k]!)}
                        </td>
                      ))}
                    </tr>
                  ),
              )}
            </tbody>
          </table>
        </div>
        {active && (
          <>
            <h3>
              Sales forecast · {active.start} to {active.end}
            </h3>
            <p>
              Trailing 28-day gross mean. Missing dates count as zero.
              Purchasing also requires stock, receipts, pack sizes, supply
              limits, landed costs and lead times.
            </p>
            {active.forecast.length ? (
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Store / SKU</th>
                      <th>Daily</th>
                      <th>28 days</th>
                    </tr>
                  </thead>
                  <tbody>
                    {active.forecast.map((f, i) => (
                      <tr key={i}>
                        <td>
                          {f.store} · {f.sku}
                        </td>
                        <td>{f.daily}</td>
                        <td>{f.total}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>No item spans 28 days yet.</p>
            )}
          </>
        )}
        <h3>Top products by current net sales</h3>
        <table>
          <thead>
            <tr>
              <th>SKU</th>
              <th>Net units</th>
              <th>Net sales</th>
            </tr>
          </thead>
          <tbody>
            {cur.mix.map((m) => (
              <tr key={m.sku}>
                <td>{m.sku}</td>
                <td>{num(m.units)}</td>
                <td>{money(m.revenue)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <aside className="panel block">
        <div className="eyebrow inline">
          <Database /> Data quality · {active ? "My sales" : "GTA simulation"}
        </div>
        <h2>
          {num(d.rows)} {active ? "lines" : "daily records"}
        </h2>
        <p>
          {d.first} to {d.last}
        </p>
        {active ? (
          <p>
            {money(active.net)} net sales · {num(active.units)} net units ·{" "}
            {num(active.returns)} returns. Source row counts and revenue
            reconcile.
          </p>
        ) : (
          <p>
            3 stores × 40 SKUs × 549 days. {num(data.meta.units)} gross units
            and {num(data.meta.orders)} supplier order lines. Stock flows,
            source sales, unique keys and receipt dates reconciled.
          </p>
        )}
        <small>
          {active ? "Latest file" : "Dataset"} SHA-256 ·{" "}
          {active?.hash || data.meta.hash}
        </small>
        {active && (
          <small>
            Version · {active.key} · {active.batches?.length || 1}{" "}
            {active.batches?.length === 1 ? "batch" : "batches"}
          </small>
        )}
        {data.pipeline.length > 0 && (
          <details>
            <summary>Pipeline history</summary>
            {data.pipeline.map((r) => (
              <p key={r.id}>
                {r.status} · {r.stage}
                <small>{r.id}</small>
              </p>
            ))}
          </details>
        )}
        {data.readonly ? (
          <p>Read-only demo · Local imports disabled.</p>
        ) : (
          <>
            <h3>Import history</h3>
            <p>
              Uploads are isolated from the GTA plan. Use a sales-only file
              without personal information.
            </p>
            <a href="/api/sample" className="inline">
              <Download /> Download CSV template
            </a>
            {!data.uploads?.runs.length && <p>No files submitted.</p>}
            {data.uploads?.runs.map((x) => (
              <div key={x.id} className="saved">
                <b>
                  {x.status} · {num(x.rows)} rows
                </b>
                <small>
                  {x.at.slice(0, 16)} UTC · {x.hash.slice(0, 12)}
                </small>
                {x.errors.map((e, i) => (
                  <p key={i}>
                    Row {e.row} · {e.error}
                  </p>
                ))}
              </div>
            ))}
          </>
        )}
      </aside>
      {upload && (
        <Upload
          close={(ok) => {
            show(false);
            if (ok) switchTo(true);
            refresh(seq + 1);
          }}
        />
      )}
    </div>
  );
}
