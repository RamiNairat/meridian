import { useState } from "react";
import { Plan, useLoad, num, money, pct, short, date } from "./shared";
import { Plot } from "./plot";
type Period = {
  net: number;
  margin: number;
  margin_pct: number | null;
  units: number;
  investment: number;
  turns: number | null;
  stockouts: number | null;
  on_time: number | null;
  arrivals: number;
  wape: number | null;
  scored: number;
  days: number;
  rows: number;
};
type Amount = { revenue: number; margin: number; units: number };
type Product = Amount & {
  sku: string;
  name: string;
  cv: number | null;
  segment: string;
};
type Review = {
  current: Period | null;
  previous: Period | null;
  products: Product[];
  stores: (Amount & { store: string })[];
  trend: (Amount & { day: string })[];
};
const defaults = {
  start: "2025-08-04",
  end: "2025-08-31",
  store: "",
  sku: "",
  department: "",
  supplier: "",
  a: "80",
  b: "95",
  x: "0.5",
  y: "1",
};
const advice: Record<string, string> = {
  AX: "Protect availability with frequent reviews and standing orders.",
  AY: "Reserve supplier capacity and adjust buffers for calendar peaks.",
  AZ: "Review large orders manually before committing cash.",
  BX: "Use stable reorder points and consolidated purchases.",
  BY: "Review weekly and adjust buffers to recent errors.",
  BZ: "Test smaller packs and monitor aged stock.",
  CX: "Batch routine orders to reduce handling.",
  CY: "Set a modest cap and replenish alongside priority items.",
  CZ: "Use demand-triggered orders and review assortment.",
};
const kpis: [keyof Period, string, "cash" | "rate" | "count" | "turn"][] = [
  ["net", "Net revenue", "cash"],
  ["margin", "Gross margin", "cash"],
  ["margin_pct", "Margin rate", "rate"],
  ["units", "Net units", "count"],
  ["investment", "Closing investment", "cash"],
  ["turns", "Inventory turns", "turn"],
  ["stockouts", "Stockout frequency", "rate"],
  ["on_time", "On-time delivery", "rate"],
  ["wape", "Forecast WAPE", "rate"],
];
function Cells({ r }: { r: Amount }) {
  return (
    <>
      <td>{money(r.revenue)}</td>
      <td>{money(r.margin)}</td>
      <td>{num(r.units)}</td>
    </>
  );
}
export function Overview({ p }: { p: Plan }) {
  const [q, set] = useState(defaults),
    [group, focus] = useState(""),
    [reverse, flip] = useState(false);
  const update = (field: string, value: string) => {
    set({ ...q, [field]: value });
    focus("");
  };
  const valid =
    q.start >= "2024-03-01" &&
    q.start <= q.end &&
    q.end <= "2025-08-31" &&
    +q.a > 0 &&
    +q.a < +q.b &&
    +q.b < 100 &&
    Number.isInteger(+q.a) &&
    Number.isInteger(+q.b) &&
    +q.x > 0 &&
    +q.x < +q.y;
  const { data: r, loading } = useLoad<Review>(
    "overview?" + new URLSearchParams(valid ? q : defaults),
  );
  const c = r?.current,
    b = r?.previous;
  const products =
    r?.products?.filter((x) => !group || x.segment === group) || [];
  const prior = c && b && c.days === b.days ? b : null;
  return (
    <div className="analysis">
      <section className="panel selectors executive">
        {(["store", "department", "supplier", "sku"] as const).map(
          (field, j) => (
            <label key={field}>
              {["Store", "Department", "Supplier", "Product"][j]}
              <select
                value={q[field]}
                onChange={(e) => update(field, e.target.value)}
              >
                <option value="">All</option>
                {[...new Set(p.rows.map((r) => r[field]))].sort().map((v) => (
                  <option key={v} value={v}>
                    {field === "sku"
                      ? p.rows.find((r) => r.sku === v)?.name
                      : v}
                  </option>
                ))}
              </select>
            </label>
          ),
        )}
        {(["start", "end"] as const).map((field) => (
          <label key={field}>
            {field === "start" ? "From" : "Through"}
            <input
              type="date"
              min="2024-03-01"
              max="2025-08-31"
              value={q[field]}
              onChange={(e) => update(field, e.target.value)}
            />
          </label>
        ))}
        <button
          onClick={() => {
            set(defaults);
            focus("");
            flip(false);
          }}
        >
          Reset filters
        </button>
      </section>
      <details className="tune">
        <summary>
          ABC–XYZ · revenue {q.a} / {q.b}% · CV {q.x} / {q.y}
        </summary>
        <p>
          Rank by net revenue. Assign A and B while prior cumulative positive
          revenue share stays below each cutoff. Classify daily gross units by
          population standard deviation divided by mean. X and Y include the
          upper cutoff. Z exceeds both. One day or zero mean leaves variability
          unclassified.
        </p>
        <div className="inline wrap">
          {(["a", "b", "x", "y"] as const).map((k, i) => (
            <label key={k}>
              {["A share %", "B cumulative %", "X max CV", "Y max CV"][i]}
              <input
                type="number"
                step={i < 2 ? 1 : 0.05}
                value={q[k]}
                onChange={(e) => update(k, e.target.value)}
              />
            </label>
          ))}
        </div>
      </details>
      {!valid ? (
        <p role="alert">
          Select dates in the warehouse range, two increasing whole percentages
          between 0 and 100, and increasing positive CV limits.
        </p>
      ) : !r ? (
        loading
      ) : !c ? (
        <p role="status">
          No matching products. Clear a filter or reset to all stores.
        </p>
      ) : (
        <>
          <div className="split wrap">
            <h3>
              {q.start.slice(0, 4) === q.end.slice(0, 4)
                ? short(q.start)
                : q.start}{" "}
              – {short(q.end)}, {q.end.slice(0, 4)} · {c.days} days
            </h3>
            <small>
              {prior
                ? "Prior " + date(q.start, -c.days) + " to " + date(q.start, -1)
                : "No complete prior period"}{" "}
              · {num(c.rows)} item-days
            </small>
          </div>
          <div className="panel kpis">
            {kpis.map(([key, title, kind]) => {
              const show = (n: number | null) =>
                n == null
                  ? "—"
                  : kind === "cash"
                    ? money(n)
                    : kind === "rate"
                      ? pct(n)
                      : kind === "turn"
                        ? num(n, 2) + "×"
                        : num(n);
              return (
                <div key={key}>
                  <small>{title}</small>
                  <strong>{show(c[key])}</strong>
                  <small>Prior {prior ? show(prior[key]) : "—"}</small>
                </div>
              );
            })}
          </div>
          <div className="duo">
            <section className="panel pad">
              <h2>
                Daily performance <span>CAD</span>
              </h2>
              <Plot
                title="Sales and gross margin in CAD"
                labels={["Net revenue", "Gross margin"]}
                rows={r.trend.map((t) => ({
                  x: short(t.day),
                  values: [t.revenue / 100, t.margin / 100],
                }))}
                format={(v) => money(v * 100)}
              />
            </section>
            <section className="panel pad">
              <h2>Store performance</h2>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Store</th>
                      <th>Revenue</th>
                      <th>Margin</th>
                      <th>Units</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.stores.map((s) => (
                      <tr key={s.store}>
                        <td>
                          <button
                            className="link"
                            onClick={() =>
                              update("store", q.store ? "" : s.store)
                            }
                          >
                            {s.store}
                            {q.store ? " ×" : ""}
                          </button>
                        </td>
                        <Cells r={s} />
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>
                Select a store or product to filter the whole view. Delivery
                reliability covers {num(c.arrivals)} received lines. WAPE uses{" "}
                {num(c.scored)} scored item-days.
              </p>
              <details>
                <summary>Metric definitions</summary>
                <p>
                  Turns divide period cost of goods sold by mean daily closing
                  investment. Stockouts count active item-days with no stock
                  left before returns, including exact sell-through. On-time
                  means received within quoted lead time. Global forecasts cover
                  eligible products in the last 56 days only. A dash marks
                  unavailable ratios.
                </p>
              </details>
            </section>
          </div>
          <div className="duo">
            <section className="panel pad">
              <div className="split wrap">
                <h2>
                  {reverse ? "Bottom" : "Top"} products · {group || "All"} (
                  {products.length})
                </h2>
                <button onClick={() => flip(!reverse)}>
                  {reverse ? "Highest" : "Lowest"} revenue first
                </button>
              </div>
              <div className="scroll ranked">
                <table>
                  <thead>
                    <tr>
                      <th>Product</th>
                      <th>Revenue</th>
                      <th>Margin</th>
                      <th>Units</th>
                      <th>CV</th>
                      <th>Class</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(reverse ? products.reverse() : products).map((t) => (
                      <tr key={t.sku}>
                        <td>
                          <button
                            className="link"
                            onClick={() => update("sku", q.sku ? "" : t.sku)}
                          >
                            {t.name}
                            {q.sku ? " ×" : ""}
                          </button>
                        </td>
                        <Cells r={t} />
                        <td>{num(t.cv, 2)}</td>
                        <td>{t.segment}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="panel pad">
              <h2>
                ABC–XYZ <span>Products</span>
              </h2>
              <small>
                Revenue priority ↓ &nbsp; · &nbsp; Demand variability →
              </small>
              <div className="matrix">
                {Object.keys(advice).map((k) => {
                  const n = r.products.filter((t) => t.segment === k).length;
                  return (
                    <button
                      key={k}
                      disabled={!n}
                      aria-pressed={group === k}
                      onClick={() => focus(group === k ? "" : k)}
                    >
                      {k} <b>{n}</b>
                    </button>
                  );
                })}
              </div>
              <p>
                {group
                  ? group + " · " + advice[group]
                  : "Select a class to narrow the product list and see its replenishment guidance."}
              </p>
              {r.products.some((t) => t.segment.endsWith("?")) && (
                <small>? · Insufficient daily demand history</small>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
