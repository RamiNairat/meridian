import { useEffect, useState } from "react";
import { api, Plan, Row, money, num, pct, short, Warning } from "./shared";
type Impact = {
  price: number;
  elasticity: number;
  uplift: number;
  sold: number;
  lost: number;
  contribution: number;
};
export function Promotion({ p, r }: { p: Plan; r: Row }) {
  const [discount, set] = useState(10),
    [data, show] = useState<Impact[]>(),
    [error, fail] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    show(undefined);
    fail("");
    api<{ run: string; cases: Impact[] }>(
      "promotion/" + r.id + "/" + discount,
      p.params,
      abort.signal,
    )
      .then((x) => {
        if (!abort.signal.aborted) {
          if (x.run !== p.run)
            fail("Stale plan. Refresh before testing a discount.");
          else show(x.cases);
        }
      })
      .catch((e) => {
        if (!abort.signal.aborted) fail(String(e));
      });
    return () => abort.abort();
  }, [p, r.id, discount]);
  return (
    <>
      <h3>
        Price sensitivity · {short(p.asof, r.lead)} to{" "}
        {short(p.asof, r.lead + 6)}
      </h3>
      <p>
        Hold the {r.packs}-pack decision fixed. Apply a further markdown for
        seven days starting at the scheduled lead time. This experiment never
        changes the plan.
      </p>
      <div className="inline">
        <label htmlFor="discount">Markdown</label>
        <select
          id="discount"
          value={discount}
          onChange={(e) => set(+e.target.value)}
        >
          {[5, 10, 15, 20].map((n) => (
            <option value={n} key={n}>
              {n}%
            </option>
          ))}
        </select>
      </div>
      {error ? (
        <Warning>{error}</Warning>
      ) : !data ? (
        <p>Calculating…</p>
      ) : (
        <>
          <div className="scroll">
            <table aria-label="Promotion sensitivity">
              <thead>
                <tr>
                  {[
                    "Elasticity",
                    "Price",
                    "Demand lift",
                    "Sold",
                    "Short",
                    "Contribution",
                    "Change",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.map((x, i) => (
                  <tr key={i}>
                    <td>{i ? x.elasticity : "Current"}</td>
                    <td>{money(x.price)}</td>
                    <td>{pct(x.uplift)}</td>
                    <td>{num(x.sold, 1)}</td>
                    <td>{num(x.lost, 1)}</td>
                    <td>{money(x.contribution)}</td>
                    <td>{money(x.contribution - data[0].contribution)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            Each demand path is multiplied by (discounted price ÷ current price)
            raised to the assumed elasticity. The range from −0.5 to −2 is
            illustrative. Contribution includes stock constraints and holding
            costs. No cross-product substitution or causal lift is inferred.
          </p>
        </>
      )}
    </>
  );
}
