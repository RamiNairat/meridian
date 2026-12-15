import { useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowRight,
  ArrowLeftRight,
  ChevronRight,
  Check,
  Search,
  SlidersHorizontal,
  TriangleAlert,
  Minus,
  Clock3,
  RotateCcw,
  Plus,
  Truck,
} from "lucide-react";
import {
  solverLabel,
  Scenario,
  Row,
  Plan,
  Dialog,
  Policies,
  changed,
  money,
  num,
  pct,
  initial,
  Warning,
} from "./shared";
import { Detail } from "./detail";

export function Orders({
  p,
  prior,
  apply,
  busy,
  reset,
}: {
  p: Plan;
  prior?: Plan;
  apply: (s: Scenario) => void;
  busy: boolean;
  reset: () => void;
}) {
  const s = p.params,
    total = p.summary;
  const [edit, setEdit] = useState(String(s.budget / 100));
  const [show, setShow] = useState(false);
  const [filter, setFilter] = useState("All");
  const [store, setStore] = useState("");
  const [query, setQuery] = useState("");
  const [sort, order] = useState<keyof Row>("gain"),
    [desc, direction] = useState(true);
  const [id, select] = useState<number>();
  const [mobile, setMobile] = useState(false);
  const [opts, settings] = useState(false);
  const [delay, setDelay] = useState(s.delay);
  const [hold, setHold] = useState(s.holding);
  const [service, setService] = useState(s.service);
  useEffect(() => {
    setEdit(String(s.budget / 100));
  }, [s.budget, p.run]);
  useEffect(() => {
    if (!prior && filter === "Changed") setFilter("All");
  }, [prior, filter]);
  const invalid = !/^\d{1,7}(\.\d{1,2})?$/.test(edit) || Number(edit) > 1000000;
  const cents = Math.round(+edit * 100),
    dirty = cents !== s.budget;
  const rows = p.rows.filter(
    (r) =>
      (!store || r.store === store) &&
      [r.name, r.sku, r.supplier, r.store, r.department]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  const modified = (r: Row) => prior && changed(r, prior.rows[r.id]);
  const filters: Record<string, (r: Row) => boolean> = {
    All: () => true,
    Order: (r) => r.packs > 0,
    Deferred: (r) => r.reason === "Deferred",
    ...(prior ? { Changed: (r: Row) => !!modified(r) } : {}),
  };
  const visible = rows.filter(filters[filter] || filters.All).sort((a, b) => {
    const x = a[sort],
      y = b[sort];
    return (
      (typeof x === "number"
        ? x - Number(y)
        : String(x).localeCompare(String(y))) * (desc ? -1 : 1)
    );
  });
  const active = visible.find((r) => r.id === id) || visible[0];
  const delta = prior
    ? p.rows.filter((r) => prior.rows[r.id].packs !== r.packs).length
    : 0;
  const deferred = p.rows.filter((r) => r.reason === "Deferred");
  const skip = deferred.sort((a, b) => b.next_gain! - a.next_gain!)[0];
  const cols: [keyof Row, string][] = [
    ["name", "Product / store"],
    ["stock", "On hand"],
    ["target", "Target"],
    ["packs", "Packs"],
    ["spend", "Spend"],
    ["reason", "Status"],
  ];
  const selectRow = (r: Row) => {
    select(r.id);
    if (window.matchMedia("(max-width: 960px)").matches) setMobile(true);
  };
  function clear() {
    setFilter("All");
    setQuery("");
    setStore("");
    select(undefined);
    order("gain");
    direction(true);
  }
  return (
    <>
      {s.premium > 0 && (
        <p className="accent">
          Service weight · {money(s.premium)} per extra unit filled.
          Contribution excludes this weight.{" "}
          <button className="link" onClick={() => apply({ ...s, premium: 0 })}>
            Return to profit only
          </button>
        </p>
      )}
      <div className="controls panel">
        <form
          className="cash"
          onSubmit={(e) => {
            e.preventDefault();
            if (!invalid && dirty) apply({ ...s, budget: cents });
          }}
        >
          <label htmlFor="cash">Budget · CAD</label>
          <div className="inline">
            <div className="field">
              $
              <input
                id="cash"
                type="text"
                inputMode="decimal"
                value={edit}
                onChange={(e) => setEdit(e.target.value)}
                aria-invalid={invalid}
              />
            </div>
            {dirty ? (
              <button className="primary" disabled={invalid}>
                Apply
              </button>
            ) : (
              <button
                type="button"
                className="tint"
                disabled={s.budget > 99800000}
                onClick={(e) => {
                  e.preventDefault();
                  apply({ ...s, budget: s.budget + 200000 });
                }}
              >
                <Plus />
                2,000
              </button>
            )}
          </div>
          {invalid && (
            <small role="alert">
              Enter $0–1,000,000 with up to two decimals.
            </small>
          )}
        </form>
        <div className="supply">
          <label>Supplier scenario</label>
          <button
            aria-pressed={s.delay > 0}
            className={s.delay ? "delay" : ""}
            onClick={() => apply({ ...s, delay: s.delay ? 0 : 4 })}
          >
            <Truck />
            Northline +{s.delay || 4} days {s.delay > 0 && <Check />}
          </button>
        </div>
        <div className="metric">
          <label>Plan spend</label>
          <strong data-testid="spend">{money(total.spend)}</strong>
          <small>
            {money(total.remaining)} left · {total.lines} lines
          </small>
        </div>
        <div className="metric">
          <label>Expected fill</label>
          <strong>{pct(total.fill)}</strong>
          <small>{num(total.lost, 1)} units short</small>
        </div>
        <div className="metric">
          <label>Expected contribution</label>
          <strong>{money(total.contribution)}</strong>
          <button className="link" onClick={() => setShow(true)}>
            Compare policies <ChevronRight />
          </button>
        </div>
        <div className="tools">
          <button
            title="Policy settings"
            className="icon"
            aria-label="Policy settings"
            onClick={() => {
              setDelay(s.delay);
              setHold(s.holding);
              setService(s.service);
              settings(true);
            }}
          >
            <SlidersHorizontal />
          </button>
          <button
            className="icon"
            aria-label="Reset plan"
            title="Reset plan"
            onClick={() => {
              clear();
              reset();
              setEdit(String(initial.budget / 100));
            }}
          >
            <RotateCcw />
          </button>
        </div>
      </div>
      {dirty && !invalid && (
        <small className="pending">
          Budget unapplied. Totals and exports still use {money(s.budget)}.
        </small>
      )}
      {p.status !== "Optimal" && (
        <Warning>
          {solverLabel(p.status)}. Optimality has not been established.
        </Warning>
      )}
      <div className={"notice " + (prior ? "blue" : "")} aria-live="polite">
        {prior ? (
          <>
            <ArrowLeftRight />
            <span>
              vs {money(prior.params.budget)} · +{prior.params.delay}d &nbsp;{" "}
              <b>{delta} orders changed</b> ·{" "}
              {num(total.units - prior.summary.units)} net units ·{" "}
              {s.delay === prior.params.delay
                ? money(total.contribution - prior.summary.contribution) +
                  " change in expected contribution"
                : "different protection dates · contribution totals are not comparable"}
            </span>
            <button
              onClick={() => {
                clear();
                setFilter("Changed");
              }}
            >
              View changes <ArrowRight />
            </button>
          </>
        ) : skip ? (
          <>
            <TriangleAlert />
            <span>
              <b>{deferred.length} deferred lines.</b> {skip.name} at{" "}
              {skip.store} needs {money(skip.pack * skip.cost)} for one pack.{" "}
              {money(total.remaining)} left.
            </span>
            <button
              onClick={() => {
                clear();
                setFilter("Deferred");
                selectRow(skip);
              }}
            >
              Review deferred <ArrowRight />
            </button>
          </>
        ) : (
          <>
            <Check /> No fully deferred lines due to budget. Review partial
            orders and supplier caps.
          </>
        )}
      </div>
      <div className="workspace" aria-busy={busy}>
        <section className="panel sheet">
          <div className="filters">
            <div className="tabs">
              {Object.entries(filters).map(([name, f]) => (
                <button
                  key={name}
                  aria-pressed={filter === name}
                  onClick={() => {
                    setFilter(name);
                    select(undefined);
                  }}
                >
                  {name} <span>{rows.filter(f).length}</span>
                </button>
              ))}
            </div>
            <div className="inline">
              <div className="field search">
                <Search />
                <input
                  aria-label="Search products"
                  placeholder="Search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </div>
              <select
                aria-label="Filter store"
                value={store}
                onChange={(e) => setStore(e.target.value)}
              >
                <option value="">All stores</option>
                {[...new Set(p.rows.map((r) => r.store))].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="scroll gridscroll">
            <table className="lines">
              <thead>
                <tr>
                  {cols.map(([key, title]) => (
                    <th
                      key={key}
                      aria-sort={
                        sort === key
                          ? desc
                            ? "descending"
                            : "ascending"
                          : "none"
                      }
                    >
                      <button
                        onClick={() => {
                          direction(sort === key ? !desc : key !== "name");
                          order(key);
                        }}
                      >
                        {title}
                        {sort === key && (desc ? <ArrowDown /> : <ArrowUp />)}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.map((r) => (
                  <tr
                    key={r.id}
                    className={active?.id === r.id ? "selected" : ""}
                    onClick={() => selectRow(r)}
                  >
                    <td>
                      <button className="rowlink">{r.name}</button>
                      <small>
                        {r.store} · {r.sku}
                      </small>
                    </td>
                    <td>{r.stock}</td>
                    <td>{r.target}</td>
                    <td>
                      <b className="packs">
                        {prior && prior.rows[r.id].packs !== r.packs && (
                          <s>{prior.rows[r.id].packs} → </s>
                        )}
                        {r.packs}
                      </b>
                      <small>{r.units} units</small>
                    </td>
                    <td>{money(r.spend)}</td>
                    <td>
                      <span className={"badge " + r.reason.split(" ")[0]}>
                        {r.reason === "Full" ? (
                          <Check />
                        ) : r.reason === "Covered" ? (
                          <Minus />
                        ) : r.reason === "Deferred" ? (
                          <Clock3 />
                        ) : (
                          <TriangleAlert />
                        )}
                        {r.reason}
                      </span>
                      {prior && prior.rows[r.id].lead !== r.lead && (
                        <small>
                          {prior.rows[r.id].lead} → {r.lead} days
                        </small>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!visible.length && (
              <div className="empty">
                No matching lines.{" "}
                <button onClick={clear}>Clear filters</button>
              </div>
            )}
          </div>
          <div className="foot">
            <span>
              {visible.length} rows ·{" "}
              {money(visible.reduce((a, r) => a + r.spend, 0))} shown
            </span>
            <span>
              {p.status === "Optimal" ? "Optimal" : "Feasible fallback"} ·
              Filters affect rows only
            </span>
            <button
              className="link"
              onClick={() => {
                order("gain");
                direction(true);
              }}
            >
              Priority sort
            </button>
          </div>
        </section>
        <aside key={active?.id} className="panel detail">
          {active ? (
            <Detail p={p} r={active} prior={prior?.rows[active.id]} />
          ) : (
            <p>Select a product to see its order.</p>
          )}
        </aside>
      </div>
      {mobile && active && (
        <Dialog title="Order detail" close={() => setMobile(false)}>
          <Detail p={p} r={active} prior={prior?.rows[active.id]} />
        </Dialog>
      )}
      {show && (
        <Dialog title="Policy comparison" close={() => setShow(false)}>
          <Policies p={p} />
        </Dialog>
      )}
      {opts && (
        <Dialog title="Policy settings" close={() => settings(false)}>
          <p>
            Weekly review · {money(s.budget)} across three stores. Delays affect
            new Northline orders only.
          </p>
          <label>
            Additional lead time · {delay} days
            <input
              type="range"
              min={0}
              max={10}
              value={delay}
              onChange={(e) => setDelay(+e.target.value)}
            />
          </label>
          <label>
            Request quantile · {pct(service)}
            <input
              type="range"
              min={50}
              max={98}
              value={Math.round(service * 100)}
              onChange={(e) => setService(+e.target.value / 100)}
            />
          </label>
          <p>
            The quantile caps requested packs. It does not guarantee a fill
            rate. Use Policy lab to test an aggregate fill threshold.
          </p>
          <label>
            Daily holding cost · {hold}¢ per unit
            <input
              type="range"
              min={0}
              max={30}
              value={hold}
              onChange={(e) => setHold(+e.target.value)}
            />
          </label>
          <button
            className="primary"
            onClick={() => {
              settings(false);
              apply({ ...s, service, delay, holding: hold });
            }}
          >
            Recalculate
          </button>
        </Dialog>
      )}
    </>
  );
}
