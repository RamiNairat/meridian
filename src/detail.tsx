import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Box,
  CalendarDays,
  ChevronRight,
  MapPin,
  Truck,
  TriangleAlert,
} from "lucide-react";
import {
  Plan,
  Row,
  date,
  short,
  useLoad,
  money,
  num,
  pct,
  Warning,
  Dialog,
} from "./shared";
import { useState } from "react";
import { Promotion } from "./promotion";

type Series = {
  version: string;
  actual: number[];
  inventory: number[];
  pred: number[];
  lo: number[];
  hi: number[];
  promo: number[];
};
function projection(p: Plan, r: Row, s: Series) {
  let on = r.stock;
  return Array.from({ length: 56 }, (_, i) => {
    const j = i - 28,
      past = j < 0,
      receipt = (r.inbound[j] || 0) + (j === r.lead ? r.units : 0);
    const missing = past ? 0 : Math.max(0, s.pred[j] - on - receipt);
    if (!past) on = Math.max(0, on + receipt - s.pred[j]);
    return {
      day: date(p.asof, j),
      label: short(p.asof, j),
      observed: past ? s.actual[i] : undefined,
      forecast: past ? undefined : s.pred[j],
      band: past ? undefined : [s.lo[j], s.hi[j]],
      stock: past ? s.inventory[i] : +on.toFixed(1),
      receipt: past ? null : receipt,
      missing,
      promo: !past && s.promo[j],
    };
  });
}
type Projection = ReturnType<typeof projection>;
function Chart({
  data,
  inventory = false,
  small = false,
  lead,
}: {
  data: Projection;
  inventory?: boolean;
  small?: boolean;
  lead: number;
}) {
  const ticks = (
    small ? [0, 14, 28, 42, 55] : [0, 7, 14, 21, 28, 35, 42, 49, 55]
  ).map((i) => data[i].label);
  return (
    <div
      className="plot"
      role="group"
      aria-label={
        inventory
          ? "Closing stock and incoming units"
          : "Daily sales through cutoff and 28-day forecast with central 80% interval"
      }
    >
      <ResponsiveContainer width="100%" height={small ? 135 : 194} minWidth={1}>
        <ComposedChart
          data={data}
          margin={{ top: 10, right: 23, bottom: 2, left: 1 }}
          accessibilityLayer
        >
          <CartesianGrid
            vertical={false}
            stroke="#e4e7ed"
            strokeDasharray="3 3"
          />
          <XAxis
            dataKey="label"
            ticks={ticks}
            axisLine={false}
            tickLine={false}
            tickMargin={8}
            tick={{ fontSize: 10, fill: "#53627a" }}
            minTickGap={8}
          />
          <YAxis
            width={26}
            tickLine={false}
            axisLine={false}
            tick={{ fontSize: 10, fill: "#53627a" }}
            allowDecimals={false}
          />
          <Tooltip
            formatter={(v) =>
              Array.isArray(v)
                ? v.map((n) => num(+n, 1)).join("–")
                : num(Number(v), 1)
            }
            contentStyle={{ borderRadius: 8, fontSize: 12 }}
          />
          <ReferenceLine
            x={data[28].label}
            stroke="#8e98ab"
            strokeDasharray="3 3"
          />
          {inventory ? (
            <>
              <Line
                dataKey="stock"
                name="Closing stock"
                type="stepAfter"
                dot={false}
                isAnimationActive={false}
                stroke="#254dca"
                strokeWidth={2}
              />
              <Line
                dataKey="receipt"
                name="Receipts"
                stroke="#b76100"
                dot={false}
                isAnimationActive={false}
                strokeWidth={2}
                strokeDasharray="2 2"
              />
              <ReferenceLine
                x={data[28 + lead].label}
                stroke="#b76100"
                strokeDasharray="5 3"
              />
            </>
          ) : (
            <>
              <Area
                dataKey="band"
                name="80% interval"
                stroke="none"
                fill="#d6e2ff"
                fillOpacity={0.95}
                isAnimationActive={false}
              />
              <Line
                dataKey="observed"
                name="Observed"
                dot={false}
                stroke="#233657"
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Line
                dataKey="forecast"
                name="Forecast"
                strokeDasharray="5 3"
                dot={false}
                stroke="#2355d7"
                strokeWidth={2.3}
                isAnimationActive={false}
              />
            </>
          )}
        </ComposedChart>
      </ResponsiveContainer>
      <div className={inventory ? "legend stocks" : "legend"}>
        <span>{inventory ? "Closing stock" : "Observed"}</span>
        <span>{inventory ? "Receipts" : "Forecast"}</span>
        {!inventory && <span>80% interval</span>}
      </div>
    </div>
  );
}
function rationale(r: Row, p: Plan) {
  const price = money(r.cost * r.pack);
  if (r.reason === "Covered")
    return "Stock and confirmed receipts cover the service target after arrival. Another pack is unnecessary.";
  if (r.reason === "Full")
    return (
      "All " + r.request + " requested packs fit the budget and supply limit."
    );
  if (r.reason === "Supply cap")
    return (
      "The supplier allows " +
      r.cap +
      " packs per review. That leaves " +
      (r.request - r.packs) +
      " of " +
      r.request +
      " requested packs unfilled."
    );
  if (r.reason === "Low return")
    return (
      "The next " +
      price +
      " pack would add " +
      money(r.next_gain!) +
      " after holding costs."
    );
  return (
    (r.packs
      ? r.packs + " of " + r.request + " packs funded. "
      : "No packs funded. ") +
    "The next pack costs " +
    price +
    " for " +
    money(r.next_gain!) +
    " expected gain. Only " +
    money(p.summary.remaining) +
    " remains" +
    (p.status === "Optimal"
      ? " after optimizing the active objective."
      : " in this feasible plan. Optimality is unproven.")
  );
}
export function Detail({ p, r, prior }: { p: Plan; r: Row; prior?: Row }) {
  const { data: s, loading } = useLoad<Series>("series/" + r.id);
  const [expand, set] = useState(false);
  const points = s && s.version === p.version ? projection(p, r, s) : undefined;
  const first = points?.find((x) => x.missing > 0.01);
  const period = r.lead + 7;
  const facts = (
    <dl className="facts">
      <dt>Stock on hand</dt>
      <dd>{r.stock} units</dd>
      <dt>Confirmed inbound</dt>
      <dd>
        {r.inbound
          .map((x, i) => (x ? x + " on " + short(p.asof, i) : ""))
          .filter(Boolean)
          .join(", ") || "None"}
      </dd>
      <dt>New order arrival</dt>
      <dd>
        {short(p.asof, r.lead)} · {r.lead} days
      </dd>
      <dt>Forecast · {period} days</dt>
      <dd>
        {points
          ? num(
              points
                .slice(28, 28 + period)
                .reduce((a, x) => a + x.forecast!, 0),
              1,
            )
          : "…"}{" "}
        units
      </dd>
      <dt>Target · {num(p.params.service * 100)}th percentile</dt>
      <dd>{r.target} units</dd>
      <dt>After-arrival need</dt>
      <dd>
        {r.need} units · {r.request} packs
      </dd>
      <dt>Unit cost / price</dt>
      <dd>
        {money(r.cost)} / {money(r.price)}
      </dd>
      <dt>Incremental contribution</dt>
      <dd>{money(r.gain)}</dd>
      <dt>Stockout risk / expected short</dt>
      <dd>
        {pct(r.risk)} / {num(r.lost, 1)} units
      </dd>
      <dt>Cover rule order</dt>
      <dd>{r.rule} packs</dd>
    </dl>
  );
  return (
    <>
      <div className="eyebrow split">
        <span>Recommendation</span>
        <span>{r.sku}</span>
      </div>
      <h2>{r.name}</h2>
      <div className="sub inline">
        <MapPin />
        {r.store}
        <i /> <Truck />
        {r.supplier}
      </div>
      <div className="orderbox">
        <Box />
        <div>
          <strong>
            {r.packs
              ? "Order " + r.packs + " pack" + (r.packs === 1 ? "" : "s")
              : "No order"}
          </strong>
          <small>
            {r.packs} × {r.pack} units = {r.units} units
          </small>
        </div>
        <strong>{money(r.spend)}</strong>
      </div>
      {prior && (prior.packs !== r.packs || prior.lead !== r.lead) && (
        <p className="accent">
          Previously {prior.packs} packs · {prior.lead} days → {r.packs} packs ·{" "}
          {r.lead} days
        </p>
      )}
      <p className="why">{rationale(r, p)}</p>
      {r.early > 0 && (
        <div className="early">
          <TriangleAlert />
          {num(r.early, 2)} units expected short before {short(p.asof, r.lead)}
        </div>
      )}
      <div className="split section">
        <h3>Daily units</h3>
        <button className="link" onClick={() => set(true)}>
          Forecast detail <ChevronRight />
        </button>
      </div>
      {points ? (
        <Chart small data={points} lead={r.lead} />
      ) : s ? (
        <Warning>Dataset changed. Refresh this page.</Warning>
      ) : (
        loading
      )}
      {facts}
      {expand && points && (
        <Dialog wide title={r.name + " · " + r.store} close={() => set(false)}>
          <div className="inline">
            <CalendarDays />
            <span>
              Last observation {date(p.asof, -1)} · Forecast {p.asof} to{" "}
              {date(p.asof, 27)}
            </span>
          </div>
          <h3>Sales and forecast · daily units</h3>
          <Chart data={points} lead={r.lead} />
          <h3>Inventory with this order · daily units</h3>
          <Chart inventory data={points} lead={r.lead} />
          <p>
            {first
              ? "First projected shortage on " + first.day + "."
              : "No shortage on the point forecast."}{" "}
            Receipts arrive before sales. This projection assumes no further
            reviews or returns.
          </p>
          <p>
            {p.model} had the lowest validation MAE. See Models for errors by
            period and segment. Stockouts cap observed sales. The band samples
            whole 28-day validation error paths and can miss demand spikes.
          </p>
          <p>
            From {p.asof} through {date(p.asof, period - 1)}, mean simulated
            demand is {num(r.expected, 1)} units. The{" "}
            {num(p.params.service * 100)}th percentile is {r.target}. After
            allowing for receipt timing and excluding lost sales before arrival,
            the same percentile of uncovered units is {r.need}. Round up by{" "}
            {r.pack} to request {r.request} packs.
          </p>
          {facts}
          <details>
            <summary>Daily figures · accessible chart data</summary>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Date",
                      "Sales",
                      "Forecast",
                      "80% range",
                      "Receipts",
                      "Stock",
                      "Short",
                      "Promo",
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {points.map((x) => (
                    <tr key={x.day}>
                      <td>{x.day}</td>
                      <td>{x.observed ?? "—"}</td>
                      <td>{num(x.forecast ?? null, 1)}</td>
                      <td>{x.band?.map((v) => num(v, 1)).join("–") || "—"}</td>
                      <td>{x.receipt ?? "—"}</td>
                      <td>{x.stock}</td>
                      <td>{x.forecast == null ? "—" : num(x.missing, 1)}</td>
                      <td>{x.promo ? "Yes" : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
          <Promotion p={p} r={r} />
        </Dialog>
      )}
    </>
  );
}
