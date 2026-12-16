import { useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  Download,
  Printer,
  ShieldCheck,
  Pencil,
  Check,
} from "lucide-react";
import { money, num, pct, Warning } from "./shared";
import { Result, Case, csv, download } from "./reviewData";
const dollars = (n: number | null) => (n == null ? "Unknown" : money(n));
const diff = (n: number, fmt: (x: number) => string) =>
  n === 0 ? "No change" : (n < 0 ? "−" : "+") + fmt(Math.abs(n));
const labels: Record<string, string> = {
  draft: "Original draft",
  greedy: "Greedy",
  optimizer: "Optimizer",
  edit: "Your edit",
};
const label = (key: string, r: Result) =>
  key === "optimizer"
    ? r.choice === "optimizer"
      ? "Proposed"
      : "Optimizer"
    : labels[key];
const period = (r: Result) => r.origin + " – " + r.end;
const issueText = (v: Case) => v.issues.join(" ");
function Cases({ r }: { r: Result }) {
  return (
    <div
      className="rvScroll"
      tabIndex={0}
      role="region"
      aria-label="Basket comparison"
    >
      <table>
        <thead>
          <tr>
            <th>Order</th>
            <th>Spend · CAD</th>
            <th>Units served</th>
            <th>Unit fill</th>
            <th>Contribution</th>
            <th>Review status</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(r.cases).map(([k, c]) => (
            <tr key={k} className={k === r.choice ? "rvPick" : ""}>
              <td>
                <strong>{label(k, r)}</strong>
                {k === r.choice && <Check aria-label="Recommended" />}
              </td>
              <td>{dollars(c.spend)}</td>
              <td>{num(c.served, 2)}</td>
              <td>{pct(c.fill)}</td>
              <td>{c.scored ? dollars(c.contribution) : "—"}</td>
              <td>
                {c.issues.length
                  ? "Check required"
                  : !c.scored
                    ? "Checks only"
                    : k === "edit"
                      ? "Feasible · uncertified"
                      : k === "optimizer"
                        ? r.diagnostics.optimal
                          ? "Optimal on grid"
                          : "Feasible fallback"
                        : k === "greedy"
                          ? "Heuristic"
                          : "Feasible"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Impact({ r, plan }: { r: Result; plan: Case }) {
  const base = r.cases.draft;
  const same = base.scored && plan.scored;
  const cost = (plan.spend ?? 0) - (base.spend ?? 0);
  const profit = (plan.contribution ?? 0) - (base.contribution ?? 0);
  const served = (plan.served ?? 0) - (base.served ?? 0);
  return (
    <div className="rvMetrics" aria-label="Review totals">
      <div>
        <span>Original draft</span>
        <strong>{dollars(base.spend)}</strong>
        <small>
          {base.spend == null
            ? dollars(base.known) + " known"
            : base.spend <= r.budget
              ? money(r.budget - base.spend) + " available"
              : money(base.spend - r.budget) + " over budget"}
        </small>
      </div>
      <div>
        <span>{r.cases.edit ? "Edited" : "Recommended"} spend</span>
        <strong>{dollars(plan.spend)}</strong>
        <small>
          {same
            ? diff(cost, money) + " cash committed"
            : plan.spend != null && plan.spend <= r.budget
              ? money(r.budget - plan.spend) + " available"
              : "Check budget"}
        </small>
      </div>
      <div>
        <span>Expected units served</span>
        <strong>{num(plan.served, 2)}</strong>
        <small>
          {same ? diff(served, (v) => num(v, 2)) + " · " : ""}
          {plan.scored ? pct(plan.fill) + " fill" : "Unscored"}
        </small>
      </div>
      <div>
        <span>Projected contribution</span>
        <strong>{plan.scored ? dollars(plan.contribution) : "—"}</strong>
        <small>
          {same ? diff(profit, money) + " vs draft" : "No valid comparison"}
        </small>
      </div>
    </div>
  );
}

function Assumptions({ r }: { r: Result }) {
  return (
    <div className="rvNotes">
      <p>
        <b>Demand.</b> {r.forecast} per item, seed {r.seed}. At least 28 of the
        last 42 days in stock and sales on half of those days. Unknown and
        unavailable dates are excluded. No trend or seasonality adjustment.
      </p>
      <p>
        <b>Order limits.</b> Full packs up to the smaller of the supplier cap
        and the 90th percentile shortage request. Service premium is zero. Only
        the optimizer can certify this grid. Drafts and edits are scored
        directly, even above the request.
      </p>
      <p>
        <b>Economics.</b> Sales margin less {money(r.holding)} per closing unit
        per night. Unsold goods retain landed value. Cash committed is separate.
        No value is assigned to effects beyond {r.end}. All projections are
        uncertain.
      </p>
    </div>
  );
}

function Paper({ r, plan }: { r: Result; plan?: Case }) {
  const n = 5;
  return (
    <section className="rvPaper">
      <h1>Meridian · Order review</h1>
      <p>
        {r.source} · {r.run} · CAD
      </p>
      <h2>
        {r.store} / {r.supplier}
      </h2>
      <p>
        Close {r.asof} · Budget {money(r.budget)} · Lead {r.lead} days · Review
        every 7 days
      </p>
      <p>
        {period(r)} · Receive before sales on {r.arrival}
      </p>
      <Cases r={r} />
      {plan?.scored && r.cases.draft.scored && (
        <p className="rvPrintImpact">
          Compared with draft · Cash committed{" "}
          {diff(plan.spend! - r.cases.draft.spend!, money)} · Served{" "}
          {diff(plan.served! - r.cases.draft.served!, (v) => num(v, 2))} units ·
          Contribution{" "}
          {diff(plan.contribution! - r.cases.draft.contribution!, money)}
        </p>
      )}
      {r.source.startsWith("Synthetic") && (
        <p>
          Worked example · 56 full days at 2, 1 and 1 units per day for A, B and
          C. Illustrative arithmetic only.
        </p>
      )}
      <p>
        Optimizer · {r.status} ·{" "}
        {r.choice === "draft"
          ? "Keep the draft."
          : r.choice
            ? "See suggested changes below."
            : "Mechanical checks only."}{" "}
        {r.cases.edit ? "Edited quantities are uncertified." : ""}
      </p>
      {r.cases.draft.issues.length > 0 && (
        <p>Invalid draft · {issueText(r.cases.draft).slice(0, 155)}</p>
      )}
      {r.cases.edit?.issues.length > 0 && (
        <p>Invalid edit · {issueText(r.cases.edit).slice(0, 155)}</p>
      )}
      {r.blocked.length > 0 && <p>{r.blocked.join(" ").slice(0, 175)}</p>}
      <table>
        <thead>
          <tr>
            <th>SKU</th>
            <th>Stock</th>
            <th>Due</th>
            <th>Cost</th>
            <th>Pack</th>
            <th>Draft</th>
            <th>{r.cases.edit ? "Edit" : "Plan"}</th>
            <th>Original recommendation</th>
          </tr>
        </thead>
        <tbody>
          {r.rows.slice(0, n).map((v, i) => (
            <tr key={v.sku}>
              <td>{v.sku}</td>
              <td>{v.stock}</td>
              <td>{v.inbound}</td>
              <td>{dollars(v.cost)}</td>
              <td>{v.pack}</td>
              <td>{v.draft ?? "—"}</td>
              <td>{plan?.lines[i].units ?? "—"}</td>
              <td>{v.reason.slice(0, 180)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        {r.rows.length > n ? r.rows.length - n + " more items omitted. " : ""}
        See CSV for all lines, issues and assumptions. Review only. No order
        sent.
      </p>
      <Assumptions r={r} />
    </section>
  );
}

function Pilot({ r, started }: { r: Result; started: number }) {
  const [key, select] = useState(""),
    [notes, record] = useState<Record<string, string>>({}),
    [done, saved] = useState(false);
  const choice = r.cases[key];
  function save() {
    const now = new Date();
    const values = r.rows.map((row, i) => {
      const q = choice.lines[i].units;
      const proposed = r.choice ? r.cases[r.choice].lines[i].units : null;
      const action =
        q === row.draft
          ? q === proposed
            ? "unchanged"
            : "declined"
          : q === proposed
            ? "accepted"
            : "modified";
      return [
        r.run,
        r.asof,
        row.sku,
        row.draft,
        proposed,
        key,
        q,
        action,
        notes[row.sku],
        new Date(started).toISOString(),
        now.toISOString(),
        Math.round((now.getTime() - started) / 1000),
        "",
        "",
        "",
        "",
        "",
      ];
    });
    download(
      "pilot-" + r.run + ".csv",
      csv([
        [
          "review_id",
          "asof",
          "sku",
          "draft_units",
          "proposed_units",
          "chosen_case",
          "chosen_units",
          "decision",
          "reason",
          "started_utc",
          "recorded_utc",
          "review_seconds",
          "actual_receipt_dates_and_units",
          "fulfilled_units",
          "observed_stockout_days",
          "closing_units",
          "observed_through",
        ],
        ...values,
      ]),
    );
    saved(true);
  }
  return (
    <details className="panel rvPad">
      <summary>Pilot record · decisions and follow-up</summary>
      <p>
        Save a local record of your choice. Later, complete the five observation
        columns in the downloaded file. Leave unknown outcomes blank. Only the
        chosen basket can have observed results. All alternatives remain
        counterfactual.
      </p>
      <form
        autoComplete="off"
        onSubmit={(e) => {
          e.preventDefault();
          save();
        }}
      >
        <label>
          Chosen order
          <select
            required
            value={key}
            onChange={(e) => {
              select(e.target.value);
              saved(false);
            }}
          >
            <option value="">Choose a feasible order</option>
            {Object.entries(r.cases)
              .filter(([, c]) => c.scored)
              .map(([k]) => (
                <option key={k} value={k}>
                  {label(k, r)}
                </option>
              ))}
          </select>
        </label>
        {choice &&
          r.rows.map((row, i) => (
            <label key={row.sku}>
              {row.sku} · {choice.lines[i].units} units · Decision reason
              <input
                required
                maxLength={250}
                pattern=".*\S.*"
                value={notes[row.sku] || ""}
                onChange={(e) => {
                  record({ ...notes, [row.sku]: e.target.value });
                  saved(false);
                }}
              />
            </label>
          ))}
        <button disabled={!choice}>
          <Download />
          Download pilot record
        </button>
        {done && (
          <small role="status">Local copy created. No submission.</small>
        )}
      </form>
    </details>
  );
}

export function ReviewResult({
  r,
  edit,
  started,
  local,
}: {
  r: Result;
  edit: (units: Record<string, number> | null) => void;
  started: number;
  local: boolean;
}) {
  const recommended = r.choice ? r.cases[r.choice] : undefined;
  const plan = r.cases.edit || recommended;
  const [editing, toggle] = useState(false);
  const [quantities, change] = useState(() =>
    Object.fromEntries(
      r.rows.map((v, i) => [v.sku, String(plan?.lines[i].units ?? 0)]),
    ),
  );
  const [open, expand] = useState<string>("");
  const base = r.cases.draft;
  return (
    <>
      <Paper r={r} plan={plan} />
      <div className="rvScreen">
        <div className="rvContext">
          <span>{local ? "Private files" : "Synthetic"}</span>
          <span>
            <b>{r.store}</b> · {r.supplier}
          </span>
          <span>
            Close <b>{r.asof}</b>
          </span>
          <span>
            Budget <b>CAD {money(r.budget)}</b>
          </span>
          <span>
            Arrives <b>{r.arrival}</b>
          </span>
        </div>
        {base.issues.length > 0 && (
          <Warning>
            Draft needs correction. {issueText(base)} No economic comparison
            with this draft.
          </Warning>
        )}
        {r.blocked.length > 0 && (
          <Warning>
            Checks only. {r.blocked.join(" ")} Known spend {money(base.known)}.
            No recommendation.
          </Warning>
        )}
        {r.diagnostics.optimal === false && (
          <Warning>
            {r.status}. Optimality is unproven. The strongest verified weekly
            candidate was retained.
          </Warning>
        )}
        {r.cases.edit?.issues.length > 0 && (
          <Warning>
            Edited basket is infeasible. {issueText(r.cases.edit)}
          </Warning>
        )}
        <section className="panel rvSummary">
          <div className="rvSpread rvHeading">
            <div>
              <h2>
                {!plan
                  ? "Review the flagged items"
                  : r.cases.edit
                    ? "Your edit · uncertified"
                    : r.choice === "draft"
                      ? "Keep the original draft"
                      : base.scored
                        ? "Suggested changes"
                        : "Feasible alternative"}
              </h2>
              <p>
                {r.lead} lead days + 7 review days ·{" "}
                <span className="rvDates">{period(r)}</span> · Receipts before
                sales
              </p>
            </div>
            <div className="rvButtons">
              <button onClick={() => window.print()} disabled={editing}>
                <Printer />
                Print summary
              </button>
              <button
                className="primary"
                disabled={editing}
                onClick={() => download("review-" + r.run + ".csv", r.csv)}
              >
                <Download />
                Detailed CSV
              </button>
            </div>
          </div>
          {plan && <Impact r={r} plan={plan} />}
          <small className="rvSwipe">
            Scroll the table for contribution and status →
          </small>
          <Cases r={r} />
          <div className="rvMeta">
            <ShieldCheck />
            {r.choice
              ? "Totals reconciled · Optimizer · " +
                (r.diagnostics.method || "") +
                " · " +
                (r.diagnostics.optimal ? "Optimal on request grid" : "Unproven")
              : "Manual review required"}{" "}
            · Run {r.run}
          </div>
        </section>
        <form
          className="panel rvLines"
          autoComplete="off"
          onSubmit={(e) => {
            e.preventDefault();
            edit(
              Object.fromEntries(
                Object.entries(quantities).map(([sku, q]) => [sku, Number(q)]),
              ),
            );
          }}
        >
          <div className="rvSpread rvHeading">
            <div>
              <h2>Draft and changes</h2>
              <p>
                All quantities in units. Open an item to inspect its history and
                costs.
              </p>
            </div>
            {plan && (
              <div className="rvButtons">
                {editing ? (
                  <>
                    <button type="button" onClick={() => toggle(false)}>
                      Cancel
                    </button>
                    <button className="primary">Recalculate edit</button>
                  </>
                ) : (
                  <>
                    {r.cases.edit && (
                      <button type="button" onClick={() => edit(null)}>
                        Discard edit
                      </button>
                    )}
                    <button
                      type="button"
                      key="edit"
                      onClick={() => toggle(true)}
                    >
                      <Pencil />
                      Edit quantities
                    </button>
                  </>
                )}
              </div>
            )}
          </div>
          {editing && (
            <p role="status" className="rvHint">
              Enter whole units. Totals above reflect the last calculation.
              Recalculate to check packs, cash and feasibility. Edits are never
              certified.
            </p>
          )}
          {r.rows.map((row, i) => {
            const before = base.lines[i],
              after = plan?.lines[i];
            const delta =
              after?.units != null && row.draft != null
                ? after.units - row.draft
                : null;
            return (
              <div className="rvRow" key={row.sku}>
                <div className="rvLine">
                  <div>
                    <button
                      className="rvSku"
                      type="button"
                      aria-expanded={open === row.sku}
                      aria-label={"Inspect " + row.sku}
                      aria-describedby={"pack-" + i}
                      onClick={() => expand(open === row.sku ? "" : row.sku)}
                    >
                      <ChevronDown />
                      <span>{row.sku}</span>
                    </button>
                    <small className="rvPackSize" id={"pack-" + i}>
                      {row.pack} per pack
                    </small>
                  </div>
                  <div>
                    <small>Draft</small>
                    <strong>{row.draft ?? "—"}</strong>
                  </div>
                  {plan && (
                    <>
                      <ArrowRight className="rvArrow" />
                      <div>
                        <small>
                          {editing || r.cases.edit ? "Edit" : "Proposed"}
                        </small>
                        {editing ? (
                          <input
                            aria-label={"Units for " + row.sku}
                            type="number"
                            min={0}
                            max={99999}
                            required
                            step={1}
                            value={quantities[row.sku]}
                            onChange={(e) =>
                              change({
                                ...quantities,
                                [row.sku]: e.target.value,
                              })
                            }
                          />
                        ) : (
                          <strong>{after?.units}</strong>
                        )}
                      </div>
                    </>
                  )}
                  <div>
                    <small>
                      {editing ? "Pack cost" : plan ? "Spend Δ" : "Draft cost"}
                    </small>
                    <strong
                      className={!editing && delta && delta < 0 ? "rvLess" : ""}
                    >
                      {editing
                        ? money(row.pack * (row.cost || 0))
                        : delta != null && row.cost
                          ? diff(delta * row.cost, money)
                          : dollars(before.spend)}
                    </strong>
                  </div>
                  <div className="rvWhy">
                    {r.cases.edit && (
                      <b>
                        Recommendation · {recommended?.lines[i].units}{" "}
                        units.{" "}
                      </b>
                    )}
                    {row.reason}
                    {row.receipts.length > 0 && (
                      <small>Open receipts · {row.receipts.join(" · ")}</small>
                    )}
                    {!!row.early && (
                      <small className="rvRisk">
                        {num(row.early, 2)} expected lost units before arrival
                      </small>
                    )}
                    {[
                      ...before.issues,
                      ...(r.cases.edit?.lines[i].issues || []),
                    ].map((msg, j) => (
                      <small key={j} className="rvRisk">
                        {msg}
                      </small>
                    ))}
                  </div>
                </div>
                {open === row.sku && (
                  <div className="rvInspect">
                    <p>
                      On hand {row.stock} · In period {row.inbound} · Later{" "}
                      {row.later} · Cost {dollars(row.cost)} · Net price{" "}
                      {money(row.price)} · Supplier cap {row.cap} packs ·
                      Requested {row.request ?? "—"} packs
                    </p>
                    <p>
                      Last 42 days · {row.available} in stock ({row.positive}{" "}
                      selling, {row.zero} zero) · {row.unavailable} unavailable
                      · {row.missing} missing ({row.missing_sales}) ·{" "}
                      {row.observed} observed in-stock units ·{" "}
                      {num(row.daily, 2)} per in-stock day
                    </p>
                    {Object.entries(r.cases)
                      .filter(([, v]) => v.scored)
                      .map(([k, c]) => (
                        <p key={k}>
                          {label(k, r)} · {money(c.lines[i].spend!)} spent ·{" "}
                          {num(c.lines[i].served!, 2)} served ·{" "}
                          {money(c.lines[i].contribution!)} contribution
                        </p>
                      ))}
                  </div>
                )}
              </div>
            );
          })}
        </form>
        <details className="panel rvPad">
          <summary>Forecast, costs and solver limits</summary>
          <Assumptions r={r} />
        </details>
        {local && r.choice && !editing && <Pilot r={r} started={started} />}
        <small>
          Decision support only. No order is sent.{" "}
          {local
            ? "Downloaded files remain on your device."
            : "Constructed inventory example. No customer savings or predictive performance is implied."}
        </small>
      </div>
    </>
  );
}
