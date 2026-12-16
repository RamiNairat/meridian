import { createRoot } from "react-dom/client";
import { useEffect, useRef, useState } from "react";
import {
  ClipboardCheck,
  LayoutDashboard,
  ChartSpline,
  SlidersHorizontal,
  Bookmark,
  ChartNoAxesCombined,
  Database,
  Download,
  History,
  Layers,
  ShoppingBasket,
  CalendarDays,
  Check,
  Trash2,
} from "lucide-react";
import { Review } from "./review";
import { Overview } from "./overview";
import { ForecastLab, PolicyLab } from "./labs";
import { Orders } from "./orders";
import { DataView, Models, Replay } from "./views";
import {
  Plan,
  Scenario,
  api,
  initial,
  money,
  request,
  Dialog,
  Warning,
} from "./shared";
import "@fontsource-variable/inter/index.css";
import "./style.css";

type Saved = { name: string; plan: Plan };
const tabs = [
  "Order plan",
  "Replay",
  "Models",
  "Sales & data",
  "Overview",
  "Forecast lab",
  "Policy lab",
];
const icons = [
  ShoppingBasket,
  History,
  ChartNoAxesCombined,
  Database,
  ClipboardCheck,
  LayoutDashboard,
  ChartSpline,
  SlidersHorizontal,
];
const key = "meridian.saved.v1";
function saved(): Saved[] {
  try {
    return JSON.parse(localStorage.getItem(key) || "[]");
  } catch {
    return [];
  }
}
const hosted = import.meta.env.MODE === "hosted";
const routes = [
  "plan",
  "replay",
  "models",
  "data",
  "overview",
  "forecasts",
  "policy",
  "review",
];
function activeTab() {
  const i = routes.indexOf(location.hash.slice(1));
  return i >= 0 ? i : hosted ? 7 : 0;
}
function App() {
  const [tab, go] = useState(activeTab),
    [p, setPlan] = useState<Plan>(),
    [prior, compare] = useState<Plan>();
  const [busy, wait] = useState(true),
    [error, fail] = useState(""),
    [modal, open] = useState(""),
    [name, type] = useState("");
  const [plans, store] = useState(saved),
    [note, toast] = useState("");
  const controller = useRef<AbortController | null>(null);
  async function apply(params: Scenario, reset = false) {
    controller.current?.abort();
    const ctl = new AbortController();
    controller.current = ctl;
    wait(true);
    fail("");
    try {
      const next = await api<Plan>("plan", params, ctl.signal);
      if (!ctl.signal.aborted) {
        compare(
          reset || next.version !== p?.version || p?.run === next.run
            ? undefined
            : p,
        );
        setPlan(next);
      }
    } catch (e) {
      if (!ctl.signal.aborted) fail("Unable to calculate. " + String(e));
    } finally {
      if (!ctl.signal.aborted) wait(false);
    }
  }
  useEffect(() => {
    const sync = () => go(activeTab());
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  useEffect(() => {
    if (tab !== 7 && !p) apply(initial, true);
    if (tab === 7) wait(false);
    return () => controller.current?.abort();
  }, [tab === 7]);
  useEffect(() => {
    const t = setTimeout(() => toast(""), 3600);
    return () => clearTimeout(t);
  }, [note]);
  function persist(updated: Saved[]) {
    try {
      localStorage.setItem(key, JSON.stringify(updated));
      store(updated);
      return true;
    } catch {
      fail(
        "Browser storage unavailable. Export the plan or remove an older saved plan.",
      );
      open("");
      return false;
    }
  }
  async function download() {
    if (!p) return;
    try {
      const file = await request("export", p.params);
      if (file.headers.get("X-Plan-Run") !== p.run)
        throw Error("The plan changed. Reload and review the latest result.");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await file.blob());
      a.download = "meridian-" + p.asof + "-" + p.run + ".csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 3000);
    } catch (e) {
      fail(String(e));
    }
  }
  return (
    <>
      <header className="top">
        <div className="bar">
          <div className="brand">
            <svg viewBox="0 0 36 32" aria-hidden>
              <path
                d="M1 27 12 4h6L7 27zm10 0L22 4h6L17 27zm10 0 7.5-15L36 27z"
                fill="currentColor"
              />
            </svg>
            Meridian
          </div>
          <nav>
            {[4, 0, 1, 6, 5, 2, 3].map((i) => {
              const t = tabs[i];
              const Icon = icons[i];
              return (
                <button
                  key={t}
                  aria-current={tab === i ? "page" : undefined}
                  onClick={() => {
                    if (hosted) location.hash = routes[i];
                    else if (tab === 7)
                      history.replaceState(
                        null,
                        "",
                        location.pathname + location.search,
                      );
                    go(i);
                  }}
                >
                  <Icon />
                  {t}
                </button>
              );
            })}
          </nav>
          <button
            className="rvLaunch"
            aria-current={tab === 7 ? "page" : undefined}
            onClick={() => {
              location.hash = "review";
              go(7);
            }}
          >
            <ClipboardCheck />
            Review an order
          </button>
          <div className="env">
            <Layers />
            {tab === 7 ? (
              "Order review"
            ) : tab === 2 || tab === 5 ? (
              "Sales benchmarks"
            ) : tab === 3 ? (
              "Sales workspace"
            ) : (
              <>
                GTA simulation <i /> CAD
              </>
            )}
          </div>
        </div>
      </header>
      <main>
        {error && tab !== 7 && (
          <Warning>
            {error}{" "}
            <button onClick={() => apply(p?.params || initial)}>Retry</button>
          </Warning>
        )}
        {tab === 7 ? (
          <Review />
        ) : !p ? (
          busy && (
            <div role="status" className="empty">
              Preparing the GTA warehouse and forecast…
            </div>
          )
        ) : (
          <>
            <div className="title">
              <div>
                <div className="eyebrow inline">
                  <CalendarDays />
                  {tab === 4
                    ? "GTA simulation · CAD"
                    : tab === 5
                      ? "Nested validation · 28 days"
                      : tab === 6
                        ? "GTA simulation · Decisions & trials"
                        : tab === 2
                          ? "Order model · Original validation"
                          : tab === 3
                            ? "Local warehouse · CAD"
                            : tab === 1
                              ? "GTA simulation · 28 days"
                              : new Date(p.asof).toLocaleDateString("en-US", {
                                  timeZone: "UTC",
                                  weekday: "long",
                                  year: "numeric",
                                  month: "long",
                                  day: "numeric",
                                })}
                </div>
                <h1>
                  {tab === 1
                    ? "Historical replay"
                    : tab === 2
                      ? "Forecast performance"
                      : tab === 4
                        ? "Executive overview"
                        : tab === 5
                          ? "Forecast lab"
                          : tab === 6
                            ? "Policy lab"
                            : tabs[tab]}
                </h1>
              </div>
              {tab === 0 && (
                <div className="actions">
                  <button onClick={() => open("Saved plans")}>
                    <History /> Saved
                    {plans.length ? " (" + plans.length + ")" : ""}
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => {
                      open("Save plan");
                      type("Plan " + (plans.length + 1));
                    }}
                  >
                    <Bookmark /> Save plan
                  </button>
                  <button
                    disabled={busy}
                    className="primary"
                    onClick={download}
                  >
                    <Download /> Export CSV
                  </button>
                </div>
              )}
            </div>
            {busy && (
              <div className="working" role="status">
                Updating plan…
              </div>
            )}
            {note && (
              <div className="working" role="status">
                <Check />
                {note}
              </div>
            )}
            <div hidden={tab !== 0}>
              <Orders
                p={p}
                prior={prior}
                apply={apply}
                busy={busy}
                reset={() => apply(initial, true)}
              />
            </div>
            {tab === 1 && <Replay key={p.run} p={p} />}
            {tab === 2 && <Models />}
            {tab === 3 && <DataView />}
            {tab === 4 && <Overview p={p} />}
            {tab === 5 && <ForecastLab />}
            {tab === 6 && (
              <PolicyLab
                p={p}
                apply={(premium) => {
                  apply({ ...p.params, premium });
                  if (hosted) location.hash = "plan";
                  go(0);
                }}
              />
            )}
            {modal && (
              <Dialog title={modal} close={() => open("")}>
                {modal === "Save plan" ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (
                        name.trim() &&
                        persist([{ plan: p, name: name.trim() }, ...plans])
                      ) {
                        open("");
                        toast("Plan saved in this browser");
                      }
                    }}
                  >
                    <label>
                      Scenario name
                      <input
                        autoFocus
                        maxLength={50}
                        value={name}
                        onChange={(e) => type(e.target.value)}
                        required
                      />
                    </label>
                    <p>
                      {money(p.params.budget)} · Northline +{p.params.delay}{" "}
                      days · {p.summary.lines} purchase lines. Stored in this
                      browser.
                    </p>
                    <button className="primary" disabled={!name.trim()}>
                      Save snapshot
                    </button>
                  </form>
                ) : (
                  <>
                    <p>
                      Load a snapshot or compare it with your current plan.
                      Comparisons show the saved quantities first.
                    </p>
                    {!plans.length && <p>No saved plans yet.</p>}
                    {plans.map(({ name, plan }, i) => {
                      const stale =
                        p.version !== plan.version ||
                        p.model_version !== plan.model_version ||
                        p.asof !== plan.asof;
                      return (
                        <div className="saved" key={i}>
                          <strong>{name}</strong>
                          <p>
                            {money(plan.params.budget)} · Northline +
                            {plan.params.delay}d · {plan.model} · {plan.asof}
                          </p>
                          <small>
                            {plan.run} · {money(plan.summary.spend)} spent{" "}
                            {stale && "· Older version"}
                          </small>
                          <div className="inline">
                            <button
                              disabled={stale || busy}
                              onClick={() => {
                                setPlan(plan);
                                compare(undefined);
                                open("");
                              }}
                            >
                              Load
                            </button>
                            <button
                              disabled={stale || busy}
                              onClick={() => {
                                compare(plan);
                                open("");
                              }}
                            >
                              Compare
                            </button>
                            <button
                              aria-label={"Delete " + name}
                              onClick={() => {
                                if (confirm("Remove " + name + "?"))
                                  persist(plans.filter((_, j) => j !== i));
                              }}
                            >
                              <Trash2 />
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </>
                )}
              </Dialog>
            )}
          </>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
import "./analysis.css";
import "./review.css";
