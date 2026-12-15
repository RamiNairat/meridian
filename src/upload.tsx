import { useState } from "react";
import { Dialog, api, money, Warning } from "./shared";
const fields = ["date", "store", "sku", "units", "price"];
type Preview = {
  status?: string;
  columns: string[];
  errors: { row: number; error: string }[];
  preview: [number, string, string, string, number, number][];
  rows: number;
};
export function Upload({ close }: { close: (ok: boolean) => void }) {
  const [append, extend] = useState(false);
  const [text, set] = useState(""),
    [map, change] = useState<Record<string, string>>({}),
    [result, view] = useState<Preview>();
  const [error, fail] = useState(""),
    [busy, wait] = useState(false);
  async function preview(
    text: string,
    mapping: Record<string, string>,
    commit = false,
  ) {
    wait(true);
    fail("");
    try {
      const data = await api<Preview>("import", {
        text,
        mapping,
        commit,
        append,
      });
      view(data);
      if (commit && !data.errors.length) close(true);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  return (
    <Dialog
      wide
      title="Import sales · CAD"
      close={() => {
        if (!busy) close(false);
      }}
    >
      <p>
        UTF-8 CSV, up to 1 MB and 20,000 rows. Negative units represent returns.
        Price is CAD per unit. Upload only sales fields. The original file stays
        on this server.
      </p>
      <label>
        Import mode
        <select
          aria-label="Import mode"
          disabled={busy}
          value={append ? "append" : "snapshot"}
          onChange={(e) => extend(e.target.value === "append")}
        >
          <option value="snapshot">New isolated snapshot</option>
          <option value="append">Append later dates to my active sales</option>
        </select>
      </label>
      <input
        type="file"
        aria-label="Sales CSV"
        accept=".csv"
        disabled={busy}
        onChange={async (e) => {
          const f = e.target.files?.[0];
          view(undefined);
          change({});
          fail("");
          if (!f) return;
          if (f.size > 1000000) return fail("Maximum file size is 1 MB.");
          try {
            const value = new TextDecoder("utf-8", {
              fatal: true,
              ignoreBOM: true,
            }).decode(await f.arrayBuffer());
            set(value);
            preview(value, {});
          } catch {
            fail("Choose a UTF-8 file.");
          }
        }}
      />
      {busy && <p>Reading sales…</p>}
      {error && <Warning>{error}</Warning>}
      {result && (
        <>
          <div className="mapping">
            {fields.map((k) => (
              <label key={k}>
                {k}
                <select
                  disabled={busy}
                  value={map[k] ?? (result.columns.includes(k) ? k : "")}
                  onChange={(e) => {
                    const next = { ...map, [k]: e.target.value };
                    change(next);
                    preview(text, next);
                  }}
                >
                  <option value="">Map field</option>
                  {result.columns.map((x, i) => (
                    <option key={i}>{x}</option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          <h3>{result.rows} source rows · first valid lines</h3>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {["Line", ...fields].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.preview.map((r) => (
                  <tr key={r[0]}>
                    {r.map((v, i) => (
                      <td key={i}>{i === 5 ? money(+v) : v}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!!result.errors.length && (
            <div role="alert">
              <p>
                {result.status === "Rejected" ? "Rejected. " : ""}
                {result.errors.length} issues. Previous data is unchanged.
              </p>
              {result.errors.slice(0, 25).map((x, i) => (
                <p key={i}>
                  Row {x.row} · {x.error}
                </p>
              ))}
            </div>
          )}
          <button
            className="primary"
            disabled={busy}
            onClick={() => preview(text, map, true)}
          >
            Import sales
          </button>
        </>
      )}
    </Dialog>
  );
}
