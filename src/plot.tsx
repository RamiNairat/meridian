import { useState, useRef, useEffect } from "react";
import { num } from "./shared";
type Dot = { x: string; detail?: string; values: number[]; band?: number[] };
export function Plot({
  title,
  labels,
  rows,
  format = (n: number) => num(n, 1),
  tight = false,
  selected,
}: {
  title: string;
  labels: string[];
  rows: Dot[];
  format?: (n: number) => string;
  tight?: boolean;
  selected?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, resize] = useState(550),
    [hover, inspect] = useState<number | null>(null);
  useEffect(() => {
    const watcher = new ResizeObserver(([e]) =>
      resize(Math.max(210, e.contentRect.width)),
    );
    watcher.observe(ref.current!);
    return () => watcher.disconnect();
  }, []);
  if (!rows.length) return <p>No observations</p>;
  const band = !!rows[0].band,
    all = rows.flatMap((d) => [...d.values, ...(d.band || [])]);
  const min = tight ? Math.min(...all) : Math.min(0, ...all),
    max = Math.max(...all);
  const range = max - min || 1,
    low = min - (tight ? range * 0.1 : 0),
    high = max + range * 0.08;
  const left = width < 360 ? 53 : 66,
    right = width - 24;
  const x = (i: number) =>
    left + (right - left) * (rows.length === 1 ? 0.5 : i / (rows.length - 1));
  const y = (n: number) => 195 - (175 * (n - low)) / (high - low);
  const k = Math.min(hover ?? selected ?? rows.length - 1, rows.length - 1),
    d = rows[k];
  const point = (i: number, v: number) => x(i) + "," + y(v);
  const step = Math.ceil(
    rows.length / Math.max(2, Math.floor((width - left) / (tight ? 55 : 85))),
  );
  const series = ["#1e4fcb", "#935109"];
  const spoken =
    d.x +
    (d.detail ? " · " + d.detail : "") +
    " · " +
    labels.map((s, i) => s + " " + format(d.values[i])).join(" · ") +
    (d.band ? " · 80% band " + d.band.map(format).join(" – ") : "");
  return (
    <div className="series" ref={ref}>
      <div className="legend inline wrap">
        {labels.map((s, i) => (
          <span key={s} style={{ color: series[i] }}>
            {s}
          </span>
        ))}
        {band && <span>80% interval</span>}
      </div>
      <svg
        role="slider"
        aria-label={title + " · use arrow keys to inspect values"}
        tabIndex={0}
        aria-valuemin={1}
        aria-valuemax={rows.length}
        aria-valuenow={k + 1}
        aria-valuetext={spoken}
        onKeyDown={(e) => {
          const move: Record<string, number> = {
            ArrowLeft: k - 1,
            ArrowDown: k - 1,
            ArrowRight: k + 1,
            ArrowUp: k + 1,
            Home: 0,
            End: rows.length - 1,
          };
          if (e.key in move) {
            e.preventDefault();
            inspect(Math.max(0, Math.min(rows.length - 1, move[e.key])));
          }
        }}
        onPointerMove={(e) =>
          inspect(
            Math.max(
              0,
              Math.min(
                rows.length - 1,
                Math.round(
                  ((e.clientX -
                    e.currentTarget.getBoundingClientRect().left -
                    left) /
                    (right - left)) *
                    (rows.length - 1),
                ),
              ),
            ),
          )
        }
        onPointerLeave={() => inspect(null)}
        viewBox={"0 0 " + width + " 225"}
      >
        {Array.from({ length: 5 }, (_, i) => {
          const n = low + ((high - low) * i) / 4;
          return (
            <g key={i}>
              <path
                stroke="#dfe4ed"
                d={"M" + left + " " + y(n) + "H" + right}
              />
              <text x={left - 8} y={y(n) + 4} textAnchor="end">
                {max >= 10000 ? num(n / 1000, 2) + "k" : num(n, tight ? 2 : 1)}
              </text>
            </g>
          );
        })}
        {rows.map(
          (r, i) =>
            i % step === 0 && (
              <text key={i} x={x(i)} y={216} textAnchor="middle">
                {r.x}
              </text>
            ),
        )}
        {band && (
          <polygon
            fill="#dae6ff"
            points={[
              ...rows.map((r, i) => point(i, r.band![0])),
              ...rows.map((r, i) => point(i, r.band![1])).reverse(),
            ].join(" ")}
          />
        )}
        {labels.map((s, j) => (
          <polyline
            key={s}
            points={rows.map((r, i) => point(i, r.values[j])).join(" ")}
            stroke={series[j]}
            strokeWidth={2.4}
            strokeDasharray={j ? "6 3" : ""}
            strokeLinejoin="round"
            fill="none"
          />
        ))}
        <path
          d={"M" + x(k) + " 14V195"}
          stroke="#677da5"
          strokeDasharray="3 3"
        />
        {labels.map((s, j) => (
          <circle
            key={s}
            cx={x(k)}
            cy={y(d.values[j])}
            r={4}
            fill={series[j]}
            stroke="white"
          />
        ))}
      </svg>
      <div className="readout">{spoken}</div>
    </div>
  );
}
