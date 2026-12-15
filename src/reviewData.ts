export type Template = {
  readonly: boolean;
  columns: Record<string, string[]>;
  files: Record<string, string>;
};
export type Issue = { file: string; row: number; error: string };
export type Preview = {
  files: Record<
    string,
    { columns: string[]; preview: string[][]; rows: number }
  >;
  errors: Issue[];
  preview_id?: string;
  blocked?: string[];
  submitted?: {
    sku: string;
    units: number | null;
    cost: number | null;
    pack: number;
  }[];
};
export type Local = {
  basket: {
    terms: Record<string, unknown>;
    files: Record<string, { text: string; mapping: Record<string, string> }>;
  };
  preview_id: string;
};
export type Case = {
  lines: {
    units: number | null;
    spend: number | null;
    issues: string[];
    served?: number;
    contribution?: number;
  }[];
  spend: number | null;
  known: number;
  contribution: number | null;
  served: number | null;
  fill: number | null;
  scored: boolean;
  issues: string[];
};
export type Result = {
  source: string;
  run: string;
  store: string;
  supplier: string;
  asof: string;
  budget: number;
  lead: number;
  holding: number;
  origin: string;
  arrival: string;
  end: string;
  forecast: string;
  seed: number;
  choice: "optimizer" | "draft" | null;
  status: string;
  blocked: string[];
  csv: string;
  diagnostics: { optimal?: boolean; method?: string };
  rows: {
    sku: string;
    stock: number;
    pack: number;
    cap: number;
    price: number;
    cost: number | null;
    inbound: number;
    later: number;
    receipts: string[];
    draft: number | null;
    early: number | null;
    request: number | null;
    available: number;
    unavailable: number;
    missing: number;
    missing_sales: string;
    positive: number;
    zero: number;
    observed: number;
    daily: number | null;
    issues: string[];
    reason: string;
  }[];
  cases: Record<string, Case>;
};
export function download(filename: string, text: string) {
  const a = document.createElement("a");
  const url = URL.createObjectURL(
    new Blob([text], { type: "text/csv;charset=utf-8" }),
  );
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function csv(rows: unknown[][]) {
  return (
    rows
      .map((row) =>
        row
          .map((x) => {
            const value = String(x ?? "");
            return (
              '"' +
              ((/^[\s]*[=+@-]/.test(value) ? "'" : "") + value).replaceAll(
                '"',
                '""',
              ) +
              '"'
            );
          })
          .join(","),
      )
      .join("\r\n") + "\r\n"
  );
}
export async function send<T>(
  action: string,
  body: unknown,
  signal: AbortSignal,
) {
  const r = await fetch("/api/review/" + action, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
    cache: "no-store",
  });
  if (r.status === 413)
    throw Error(
      "Reduce file size. The combined JSON request must be under 1.1 MB.",
    );
  if (!r.ok) {
    const x = await r.json().catch(() => ({}));
    throw Error(
      Array.isArray(x.detail)
        ? x.detail.map((v: Issue) => v.error).join(" · ")
        : x.detail || "Request refused. Check your settings.",
    );
  }
  return (await r.json()) as T;
}
