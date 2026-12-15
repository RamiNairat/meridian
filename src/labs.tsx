import { useState, useEffect } from "react";
import {
  api,
  Warning,
  solverLabel,
  Plan,
  Totals,
  num,
  money,
  pct,
  short,
  useLoad,
} from "./shared";
import { Plot } from "./plot";

type Score = {
  wape: number;
  bias: number;
  mae: number;
  rmse: number;
  coverage: number;
  width: number;
  mase: number | null;
  series: number;
};
type Fold = {
  start: string;
  end: string;
  winner: string;
  metrics: Record<string, Score>;
  segments: Record<string, Record<string, Score>>;
};
type Study = {
  folds: Fold[];
  timing: Record<string, { train_ms: number; predict_ms: number }>;
  censoring?: {
    demand: number;
    lost: number;
    latent_wape: number;
    observed_wape: number;
  };
};
type Path = {
  id: number;
  label: string;
  model: string;
  group: string;
  actual: number[];
  point: number[];
  low: number[];
  high: number[];
};
function ModelPlot({
  source,
  name,
  fold,
  group,
}: {
  source: string;
  name: string;
  fold: Fold;
  group: string;
}) {
  const { data, loading } = useLoad<Path[]>(
    "research/" + source + "/paths?method=" + encodeURIComponent(name),
  );
  const [id, select] = useState(-1);
  if (!data) return loading;
  const paths = data.filter((t) => !group || t.group === group),
    p = paths.find((t) => t.id === id) || paths[0];
  if (!p) return <p>No scored products in this group.</p>;
  const points = p.actual.map((a, i) => ({
    x: short(fold.start, i),
    values: [a, p.point[i]],
    band: [p.low[i], p.high[i]],
  }));
  const error = points.reduce(
    (n, r) => n + Math.abs(r.values[0] - r.values[1]),
    0,
  );
  const hits = points.filter(
    (r) => r.values[0] >= r.band[0] && r.values[0] <= r.band[1],
  ).length;
  return (
    <>
      <div className="split wrap">
        <h2>
          Daily sales <span>Units</span>
        </h2>
        <select
          aria-label="Scored product"
          value={p.id}
          onChange={(e) => select(+e.target.value)}
        >
          {paths.map((t) => (
            <option key={t.id} value={t.id}>
              {t.label}
            </option>
          ))}
        </select>
      </div>
      <Plot
        title="Daily actual and predicted sales"
        rows={points}
        labels={["Observed", "Forecast"]}
      />
      <p>
        {p.model} · {p.group} · MAE {num(error / 28, 2)} units · {hits} of 28
        observations inside the band.
      </p>
    </>
  );
}
export function ForecastLab() {
  const [source, change] = useState("demo"),
    [name, pick] = useState("Global"),
    [group, segment] = useState("");
  const { data: r, loading } = useLoad<Study>("research/" + source);
  if (!r) return loading;
  const last = r.folds[4],
    scores = group ? last.segments[group] : last.metrics;
  const z = scores[name],
    c = r.censoring;
  return (
    <div className="analysis">
      <div className="panel selectors">
        <label>
          Study
          <select
            value={source}
            onChange={(e) => {
              change(e.target.value);
              segment("");
            }}
          >
            <option value="demo">GTA · original</option>
            <option value="fresh">GTA · fresh seed</option>
            <option value="uci">UCI · UK retail</option>
          </select>
        </label>
        <label>
          Final demand segment
          <select value={group} onChange={(e) => segment(e.target.value)}>
            <option value="">All products</option>
            {Object.keys(last.segments).map((g) => (
              <option key={g}>{g}</option>
            ))}
          </select>
        </label>
        <label>
          Model or selector
          <select value={name} onChange={(e) => pick(e.target.value)}>
            {Object.keys(scores).map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </label>
        <div>
          <small>Final evaluation · {z.series} series</small>
          <b>
            {last.start} – {last.end}
          </b>
        </div>
      </div>
      <div className="duo">
        <section className="panel pad">
          <ModelPlot source={source} name={name} fold={last} group={group} />
        </section>
        <section className="panel pad">
          <div className="eyebrow">{name} · Final window</div>
          <h2>
            {pct(z.wape)} WAPE <span>· {pct(z.bias)} signed bias</span>
          </h2>
          <p>
            Global selected <b>{last.winner}</b> using the preceding three
            windows. Positive bias means overforecasting.
          </p>
          <h3>Rolling WAPE · all products</h3>
          <div className="bars">
            {r.folds.map((f, i) => {
              const s = f.metrics[name];
              return (
                <div key={i}>
                  <span>
                    {short(f.start)} · {i < 3 ? "Inner" : "Outer"}
                  </span>
                  <div>
                    <div
                      style={{
                        width:
                          (100 * (s?.wape || 0)) /
                            Math.max(
                              1,
                              ...r.folds.map((f) => f.metrics[name]?.wape || 0),
                            ) +
                          "%",
                      }}
                    />
                  </div>
                  <b>{s ? pct(s.wape) : "Training"}</b>
                </div>
              );
            })}
          </div>
          <small>
            {c
              ? num(c.lost) +
                " of " +
                num(c.demand) +
                " latent units lost. Global WAPE was " +
                pct(c.observed_wape) +
                " on observed sales and " +
                pct(c.latent_wape) +
                " on hidden demand."
              : "Exploratory only. The audit already examined this UCI period. Stock availability is unknown."}
          </small>
        </section>
      </div>
      <section className="panel pad">
        <div className="split wrap">
          <h2>
            Model comparison{" "}
            <span>Final window · {group || "All products"}</span>
          </h2>
          <small>Choose a row to inspect the forecast</small>
        </div>
        <div className="scroll">
          <table aria-label="Challengers">
            <thead>
              <tr>
                {[
                  "Method",
                  "WAPE",
                  "Bias",
                  "MAE",
                  "RMSE",
                  "MASE",
                  "80% hit",
                  "Width",
                  "Fit ms",
                  "Predict ms",
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(scores)
                .sort(
                  (a, b) => (a[1].wape ?? Infinity) - (b[1].wape ?? Infinity),
                )
                .map(([m, s]) => (
                  <tr key={m} className={name === m ? "highlight" : ""}>
                    <td>
                      <button
                        className="link"
                        aria-pressed={name === m}
                        onClick={() => pick(m)}
                      >
                        {m}
                      </button>
                    </td>
                    <td>{pct(s.wape)}</td>
                    <td>{pct(s.bias)}</td>
                    <td>{num(s.mae, 2)}</td>
                    <td>{num(s.rmse, 2)}</td>
                    <td>{num(s.mase, 2)}</td>
                    <td>{pct(s.coverage)}</td>
                    <td>{num(s.width, 2)}</td>
                    <td>{num(r.timing[m]?.train_ms ?? null, 3)}</td>
                    <td>{num(r.timing[m]?.predict_ms ?? null, 3)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        <p>
          Errors and band width use daily units. MASE uses weekly differences.
          Times average five full-panel runs. Selectors reuse existing
          predictions. The Order plan still uses the original Models benchmark
          for replay comparability.
        </p>
        <details>
          <summary>Selection and intervals</summary>
          <p>
            Global minimizes pooled absolute error. Segment needs five series.
            SKU needs 12 selling days and more than a 5% improvement over its
            segment choice. Sparse groups fall back to Global. Segments use the
            last 84 days. Fewer than half selling days means intermittent,
            otherwise variation above the mean means volatile. Bands pool scaled
            past errors by group and horizon. Calibration and selection share
            data.
          </p>
        </details>
      </section>
    </div>
  );
}
type Point = Totals & { premium: number | null; risk: number; status: string };
type Frontier = { feasibility: string; points: Point[]; target: number };
type Outcome = {
  weeks?: {
    date: string;
    status: string;
    diagnostics?: {
      method: string;
      objective: string;
      elapsed_seconds: number;
      gap: number | null;
      utilization: number | null;
      objective_value: number;
      termination: string;
    };
  }[];
  contribution: number;
  fill: number;
  lost: number;
  spend: number;
  ending: number;
  pipeline: number;
  seconds: number;
};
type Delta = {
  median: number | null;
  mean: number;
  lower: number;
  upper: number;
  wins: number;
  losses: number;
  ties: number;
};
type Trial = {
  seed: number;
  budget: number;
  delay: number;
  holding: number;
  volatility: number;
  stock_ratio: number;
  service: number;
  optimized: Outcome;
  greedy: Outcome;
  rule: Outcome;
  proportional: Outcome;
};
type Experiment = {
  n: number;
  narrative: string;
  all_optimal: boolean;
  period: string[];
  trials: Trial[];
  results: Record<string, { means: Outcome; delta: { contribution: Delta } }>;
  history: (Trial & { start: string })[];
};
const methods = {
  optimized: "Optimizer",
  greedy: "Greedy",
  rule: "Cover rule",
  proportional: "Proportional",
};
function solverGap(value?: number | null) {
  if (value == null || !Number.isFinite(value)) return "—";
  if (value === 0) return "0%";
  return value < 0.000001 ? "<0.0001%" : (100 * value).toFixed(4) + "%";
}

function Trials() {
  const [mode, changeMode] = useState("research");
  const { data: r, loading } = useLoad<Experiment>(
    "research/experiment?mode=" + mode,
  );
  const control = (
    <label>
      Experiment
      <select
        aria-label="Experiment"
        value={mode}
        onChange={(e) => {
          changeMode(e.target.value);
          set(-1);
        }}
      >
        <option value="research">Strict research</option>
        <option value="interactive">Operational</option>
        <option value="stress">Forced fallback</option>
      </select>
    </label>
  );
  const [index, set] = useState(-1);
  if (!r)
    return (
      <section className="panel pad">
        {control}
        {loading}
      </section>
    );
  if (!r.n)
    return (
      <section className="panel pad">
        {control}
        <p>{r.narrative}</p>
      </section>
    );
  const t = r.trials[index],
    diff = r.results.greedy.delta.contribution;
  return (
    <section className="panel pad">
      <div className="split wrap">
        <h2>
          Paired simulation <span>{r.period.join(" – ")}</span>
        </h2>
        {control}
        <select
          aria-label="Trial"
          value={index}
          onChange={(e) => set(+e.target.value)}
        >
          <option value="-1">Mean of {r.n} scenarios</option>
          {r.trials.map((v, i) => (
            <option key={i} value={i}>
              Seed {v.seed} · {money(v.budget)}
            </option>
          ))}
        </select>
      </div>
      <p>
        {t
          ? money(t.budget) +
            " weekly · Northline +" +
            t.delay +
            "d · " +
            t.holding +
            "¢ holding · " +
            pct(t.service) +
            " quantile · shock σ " +
            t.volatility +
            " · " +
            pct(t.stock_ratio) +
            " starting stock"
          : "Fixed research design with independent seeds. Results stay unchanged when you edit the live plan."}
      </p>
      <div className="scroll">
        <table aria-label="Trial outcomes">
          <thead>
            <tr>
              {[
                "Policy",
                "Contribution",
                "Fill",
                "Lost units",
                "Spend",
                "Closing units",
                "Inbound",
                "Time ms",
                "Optimizer minus policy",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(Object.keys(methods) as (keyof typeof methods)[]).map((m) => {
              const v = t ? t[m] : r.results[m].means;
              return (
                <tr key={m}>
                  <td>{methods[m]}</td>
                  <td>
                    {v.contribution == null ? "—" : money(v.contribution)}
                  </td>
                  <td>{pct(v.fill)}</td>
                  <td>{num(v.lost, 1)}</td>
                  <td>{v.spend == null ? "—" : money(v.spend)}</td>
                  <td>{num(v.ending, 1)}</td>
                  <td>{num(v.pipeline, 1)}</td>
                  <td>{v.seconds == null ? "—" : num(v.seconds * 1000, 1)}</td>
                  <td>
                    {money(
                      (t ? t.optimized : r.results.optimized.means)
                        .contribution - v.contribution,
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {t && (
        <div className="scroll">
          <table aria-label="Weekly solver diagnostics">
            <thead>
              <tr>
                {[
                  "Review",
                  "Solver",
                  "Status",
                  "Termination",
                  "Gap",
                  "Budget used",
                  "Increment · CAD",
                  "Solve ms",
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {t.optimized.weeks?.map((w) => {
                const d = w.diagnostics;
                return (
                  <tr key={w.date}>
                    <td>{w.date}</td>
                    <td>{d?.method || "—"}</td>
                    <td>{solverLabel(w.status)}</td>
                    <td>{d?.termination || "—"}</td>
                    <td>{solverGap(d?.gap)}</td>
                    <td>{pct(d?.utilization ?? null)}</td>
                    <td>{d ? money(d.objective_value) : "—"}</td>
                    <td>{d ? num(d.elapsed_seconds * 1000, 2) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {!r.all_optimal && (
        <Warning>
          This experiment includes unproven or missing decisions. It cannot
          replace the certified benchmark.
        </Warning>
      )}
      <p>{r.narrative}</p>
      <small>
        Median contribution difference{" "}
        {diff.median == null ? "—" : money(diff.median)}. Relative scale uses
        the absolute mean greedy contribution. One draw per factor combination
        limits inference. A statistical difference alone does not justify
        additional compute.
      </small>
      <details>
        <summary>Five overlapping replay windows</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Start</th>
                <th>Optimizer</th>
                <th>Greedy</th>
                <th>Difference</th>
              </tr>
            </thead>
            <tbody>
              {r.history.map((h) => (
                <tr key={h.start}>
                  <td>{h.start}</td>
                  <td>{money(h.optimized.contribution)}</td>
                  <td>{money(h.greedy.contribution)}</td>
                  <td>
                    {money(h.optimized.contribution - h.greedy.contribution)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
export function PolicyLab({
  p,
  apply,
}: {
  p: Plan;
  apply: (premium: number) => void;
}) {
  const [target, set] = useState(85),
    [index, pick] = useState(0),
    [response, show] = useState<Frontier>(),
    [error, fail] = useState("");
  useEffect(() => {
    const ctl = new AbortController();
    show(undefined);
    fail("");
    const timer = setTimeout(
      () =>
        api<Frontier>("frontier?target=" + target / 100, p.params, ctl.signal)
          .then((v) => {
            if (!ctl.signal.aborted) show(v);
          })
          .catch((e) => {
            if (!ctl.signal.aborted) fail(String(e));
          }),
      150,
    );
    return () => {
      clearTimeout(timer);
      ctl.abort();
    };
  }, [p, target]);
  const point = response?.points[index];
  return (
    <div className="analysis">
      <section className="panel selectors">
        <div>
          <small>Weekly budget</small>
          <b>{money(p.params.budget)}</b>
        </div>
        <div>
          <small>Northline delay</small>
          <b>+{p.params.delay} days</b>
        </div>
        <div>
          <small>Holding per night</small>
          <b>{p.params.holding}¢</b>
        </div>
        <div>
          <small>Request quantile</small>
          <b>{pct(p.params.service)}</b>
        </div>
        <label>
          Fill threshold · {target}%
          <input
            type="range"
            min={0}
            max={100}
            value={target}
            onChange={(e) => set(+e.target.value)}
          />
        </label>
        <strong role="status">
          {error || response?.feasibility || "Solving…"}
        </strong>
      </section>
      {response && point && (
        <>
          {response.points.some((v) => v.status !== "Optimal") && (
            <Warning>
              Some candidates used a feasible fallback. Optimality is unproven
              for those points.
            </Warning>
          )}
          <div className="duo">
            <section className="panel pad">
              <h2>
                Service trade-off{" "}
                <span>Contribution in CAD by service weight</span>
              </h2>
              <Plot
                selected={index}
                title="Expected contribution by additional dollars per unit"
                rows={response.points.map((t) => ({
                  x:
                    t.premium === null
                      ? "Max"
                      : money(t.premium).replace(".00", ""),
                  detail:
                    t.fill == null
                      ? "Fill undefined"
                      : num(t.fill * 100, 3) + "% fill",
                  values: [t.contribution / 100],
                }))}
                labels={["Expected contribution"]}
                format={(v) => money(v * 100)}
                tight
              />
              <small>
                Each step values another filled unit more highly. Max optimizes
                fill alone. The horizontal scale lists discrete scenarios.
              </small>
            </section>
            <section className="panel pad">
              <label>
                Service weight
                <select value={index} onChange={(e) => pick(+e.target.value)}>
                  {response.points.map((v, i) => (
                    <option key={i} value={i}>
                      {v.premium === null
                        ? v.status === "Optimal"
                          ? "Maximum fill"
                          : "Fill candidate"
                        : money(v.premium) + " / extra unit"}{" "}
                      · {pct(v.fill)} fill
                    </option>
                  ))}
                </select>
              </label>
              <h2 style={{ marginTop: 16 }}>
                {money(point.contribution)} <span>expected contribution</span>
              </h2>
              <p>
                {money(point.spend)} invested · {pct(point.fill)} fill ·{" "}
                {pct(point.risk)} mean line risk of any shortage.{" "}
                {solverLabel(point.status)}.
              </p>
              {point.premium !== null && (
                <button
                  className="primary"
                  onClick={() => apply(point.premium!)}
                >
                  Use in order plan
                </button>
              )}
              <p>
                Cash, whole packs, capped requests and lead times constrain
                orders. The threshold tests feasibility. A service weight is a
                soft preference and never enters reported profit.
              </p>
            </section>
          </div>
          <section className="panel pad">
            <h2>Candidate plans</h2>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Weight / unit",
                      "Contribution",
                      "Fill",
                      "Spend",
                      "Shortage risk",
                      "Lost units",
                      "Solver",
                    ].map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {response.points.map((t, i) => (
                    <tr key={i} className={index === i ? "highlight" : ""}>
                      <td>
                        <button
                          className="link"
                          aria-pressed={index === i}
                          onClick={() => pick(i)}
                        >
                          {t.premium === null ? "Max fill" : money(t.premium)}
                        </button>
                      </td>
                      <td>{money(t.contribution)}</td>
                      <td>
                        {t.fill == null ? "—" : num(t.fill * 100, 3) + "%"}
                      </td>
                      <td>{money(t.spend)}</td>
                      <td>{pct(t.risk)}</td>
                      <td>{num(t.lost, 2)}</td>
                      <td>{solverLabel(t.status)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
      <Trials />
    </div>
  );
}
