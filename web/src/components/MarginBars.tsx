import { useState } from "react";
import Legend from "./Legend";
import { niceTicks, useWidth } from "./useWidth";

export interface MarginBar {
  x: string;               // week_end
  value: number | null;    // + first person won by, − second person won by (in score points); null = not decided
  color: string;
  tip: string[];           // tooltip lines (first is the strong value)
}

interface Props {
  bars: MarginBar[];
  xLabel: (x: string) => string;          // axis ticks
  xTip?: (x: string) => string;           // tooltip title + accessible name
  legend: { name: string; color: string }[];
  upLabel: string;
  downLabel: string;
  height?: number;
  ariaLabel: string;
}

const M = { top: 16, right: 12, bottom: 26, left: 48 };

function barPath(x: number, w: number, y0: number, y1: number): string {
  const h = Math.abs(y1 - y0);
  const r = Math.min(4, w / 2, h);
  if (y1 < y0) // up: rounded top, square at the baseline
    return `M${x},${y0}V${y1 + r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 + r}V${y0}Z`;
  return `M${x},${y0}V${y1 - r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 - r}V${y0}Z`;
}

/** Diverging columns from a zero baseline: who won each week and by how much. */
export default function MarginBars({ bars, xLabel, xTip, legend, upLabel, downLabel, height = 220, ariaLabel }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const iw = width - M.left - M.right;
  const ih = height - M.top - M.bottom;
  const max = Math.max(0.5, ...bars.map((b) => Math.abs(b.value ?? 0)));
  const t = niceTicks(0, max, 2);
  const top = t[t.length - 1];
  const ys = (v: number) => M.top + ih / 2 - (v / top) * (ih / 2);
  const band = iw / Math.max(1, bars.length);
  const bw = Math.max(2, Math.min(24, band - 2));
  const every = Math.max(1, Math.ceil(bars.length / Math.max(2, Math.floor(iw / 70))));
  const ticks = [top, top / 2, 0, -top / 2, -top];

  return (
    <div className="chart" ref={ref}>
      <Legend items={legend.map((l) => ({ ...l, kind: "rect" as const }))} />
      <div className="plot">
        <svg width={width} height={height} role="img" aria-label={ariaLabel} onPointerLeave={() => setHover(null)}>
          {ticks.map((v) => (
            <g key={v}>
              <line className={v === 0 ? "baseline" : "grid"} x1={M.left} x2={M.left + iw} y1={ys(v)} y2={ys(v)} />
              <text className="tick" x={M.left - 8} y={ys(v)} dy="0.32em" textAnchor="end">
                {v === 0 ? "0" : Math.abs(v).toFixed(top < 2 ? 1 : 0)}
              </text>
            </g>
          ))}
          <text className="tick axis-note" x={M.left + 4} y={M.top - 4}>{upLabel}</text>
          <text className="tick axis-note" x={M.left + 4} y={M.top + ih + 2} dy="-0.2em">{downLabel}</text>
          {bars.map((b, i) => {
            const cx = M.left + band * i + band / 2;
            const hit = { x: M.left + band * i, w: band };
            return (
              <g key={b.x} tabIndex={0} role="button" aria-label={`${(xTip ?? xLabel)(b.x)}: ${b.tip.join(", ")}`}
                 onPointerEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)}>
                <rect x={hit.x} y={M.top} width={hit.w} height={ih} fill="transparent" />
                {b.value != null && b.value !== 0 && (
                  <path d={barPath(cx - bw / 2, bw, ys(0), ys(b.value))} fill={b.color}
                        className={hover === i ? "bar hovered" : "bar"} />
                )}
                {(i % every === 0) && (
                  <text className="tick" x={cx} y={M.top + ih + 17} textAnchor="middle">{xLabel(b.x)}</text>
                )}
              </g>
            );
          })}
        </svg>
        {hover != null && (
          <div className="tooltip" role="status"
               style={{ left: Math.min(Math.max(M.left + band * hover + band / 2, 90), width - 90), top: M.top }}>
            <div className="tip-title">{(xTip ?? xLabel)(bars[hover].x)}</div>
            <div className="tip-row"><strong>{bars[hover].tip[0]}</strong></div>
            {bars[hover].tip.slice(1).map((l) => <div className="tip-row muted" key={l}>{l}</div>)}
          </div>
        )}
      </div>
    </div>
  );
}
