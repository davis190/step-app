import { useMemo, useState } from "react";
import Legend from "./Legend";
import { niceTicks, useWidth } from "./useWidth";

export interface Series {
  key: string; name: string; color: string; values: (number | null)[]; dashed?: boolean;
}

interface Props {
  x: string[];
  xLabel: (x: string) => string;          // axis ticks
  xTip?: (x: string) => string;           // tooltip title (defaults to xLabel)
  series: Series[];
  yFormat: (v: number) => string;          // axis ticks
  valueFormat: (v: number) => string;      // tooltip + end labels
  refLine?: { value: number; label: string };
  yFromZero?: boolean;
  height?: number;
  ariaLabel: string;
}

const M = { top: 14, bottom: 26, left: 48 };

export default function LineChart({ x, xLabel, xTip, series, yFormat, valueFormat, refLine, yFromZero = true,
                                    height = 240, ariaLabel }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const ih = height - M.top - M.bottom;
  const yScale = useMemo(() => {
    const vals = series.flatMap((s) => s.values.filter((v): v is number => v != null));
    if (refLine) vals.push(refLine.value);
    const lo = yFromZero ? 0 : Math.min(...vals);
    const hi = Math.max(...vals, lo + 1);
    const ticks = niceTicks(yFromZero ? 0 : lo - (hi - lo) * 0.08, hi);
    const [t0, t1] = [ticks[0], ticks[ticks.length - 1]];
    return { ticks, ys: (v: number) => M.top + ih - ((v - t0) / (t1 - t0)) * ih };
  }, [series, refLine, yFromZero, ih]);
  // direct end labels, only when every pair of line ends sits well apart (else legend + tooltip carry it)
  const endYs = series.map((s) => [...s.values].reverse().find((v) => v != null))
    .filter((v): v is number => v != null).map(yScale.ys).sort((a, b) => a - b);
  const labelsFit = !refLine && endYs.every((y, i) => i === 0 || y - endYs[i - 1] >= 26);
  const right = labelsFit ? 84 : refLine ? 64 : 16;
  const iw = width - M.left - right;

  const { ticks, ys, xs } = useMemo(() => {
    const vals = series.flatMap((s) => s.values.filter((v): v is number => v != null));
    if (refLine) vals.push(refLine.value);
    const lo = yFromZero ? 0 : Math.min(...vals);
    const hi = Math.max(...vals, lo + 1);
    const ticks = niceTicks(yFromZero ? 0 : lo - (hi - lo) * 0.08, hi);
    const [t0, t1] = [ticks[0], ticks[ticks.length - 1]];
    const ys = (v: number) => M.top + ih - ((v - t0) / (t1 - t0)) * ih;
    const xs = (i: number) => M.left + (x.length <= 1 ? iw / 2 : (i / (x.length - 1)) * iw);
    return { ticks, ys, xs };
  }, [series, refLine, yFromZero, ih, iw, x.length]);

  const paths = series.map((s) => {
    let d = "";
    let pen = false;
    s.values.forEach((v, i) => {
      if (v == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${xs(i).toFixed(1)},${ys(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  });

  const ends = series.map((s) => {
    const i = s.values.reduce<number>((last, v, j) => (v != null ? j : last), -1);
    return i < 0 ? null : { i, y: ys(s.values[i]!), v: s.values[i]! };
  });

  const xTickEvery = Math.max(1, Math.ceil(x.length / Math.max(2, Math.floor(iw / 70))));

  function pick(clientX: number, el: Element) {
    const r = el.getBoundingClientRect();
    const px = clientX - r.left - M.left;
    const i = Math.round((px / iw) * (x.length - 1));
    setHover(Math.max(0, Math.min(x.length - 1, i)));
  }

  const tipLeft = hover == null ? 0 : xs(hover);
  return (
    <div className="chart" ref={ref}>
      {series.length >= 2 && (
        <Legend items={series.map((s) => ({ name: s.name, color: s.color, kind: s.dashed ? "dash" : "line" }))} />
      )}
      <div className="plot">
        <svg width={width} height={height} role="img" aria-label={ariaLabel} tabIndex={0}
             onPointerMove={(e) => pick(e.clientX, e.currentTarget)} onPointerLeave={() => setHover(null)}
             onFocus={() => setHover((h) => h ?? x.length - 1)} onBlur={() => setHover(null)}
             onKeyDown={(e) => {
               if (e.key === "ArrowLeft") setHover((h) => Math.max(0, (h ?? x.length) - 1));
               if (e.key === "ArrowRight") setHover((h) => Math.min(x.length - 1, (h ?? -1) + 1));
             }}>
          {ticks.map((t) => (
            <g key={t}>
              <line className="grid" x1={M.left} x2={M.left + iw} y1={ys(t)} y2={ys(t)} />
              <text className="tick" x={M.left - 8} y={ys(t)} dy="0.32em" textAnchor="end">{yFormat(t)}</text>
            </g>
          ))}
          <line className="baseline" x1={M.left} x2={M.left + iw} y1={M.top + ih} y2={M.top + ih} />
          {x.map((v, i) => (i % xTickEvery === 0 || i === x.length - 1) && (i === x.length - 1 || x.length - 1 - i >= xTickEvery / 2) ? (
            <text key={v} className="tick" x={xs(i)} y={M.top + ih + 17} textAnchor="middle">{xLabel(v)}</text>
          ) : null)}
          {refLine && (
            <g>
              <line className="refline" x1={M.left} x2={M.left + iw} y1={ys(refLine.value)} y2={ys(refLine.value)} />
              <text className="ref-label" x={M.left + iw + 6} y={ys(refLine.value)} dy="0.32em">{refLine.label}</text>
            </g>
          )}
          {series.map((s, k) => (
            <path key={s.key} d={paths[k]} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round"
                  strokeLinecap="round" strokeDasharray={s.dashed ? "5 4" : undefined} />
          ))}
          {series.map((s, k) => ends[k] && (
            <g key={s.key}>
              <circle cx={xs(ends[k]!.i)} cy={ends[k]!.y} r={4} fill={s.color} className="ring" />
              {labelsFit && (
                <text className="end-label" x={xs(ends[k]!.i) + 8} y={ends[k]!.y} dy="0.32em">
                  <tspan className="end-value">{valueFormat(ends[k]!.v)}</tspan>
                  <tspan x={xs(ends[k]!.i) + 8} dy="1.2em" className="end-name">{s.name}</tspan>
                </text>
              )}
            </g>
          ))}
          {hover != null && (
            <g pointerEvents="none">
              <line className="crosshair" x1={xs(hover)} x2={xs(hover)} y1={M.top} y2={M.top + ih} />
              {series.map((s) => s.values[hover] != null && (
                <circle key={s.key} cx={xs(hover)} cy={ys(s.values[hover]!)} r={4} fill={s.color} className="ring" />
              ))}
            </g>
          )}
        </svg>
        {hover != null && (
          <div className="tooltip" role="status"
               style={{ left: Math.min(Math.max(tipLeft, 80), width - 80), top: M.top }}>
            <div className="tip-title">{(xTip ?? xLabel)(x[hover])}</div>
            {series.map((s) => (
              <div className="tip-row" key={s.key}>
                <svg width="12" height="8" aria-hidden="true">
                  <line x1="1" x2="11" y1="4" y2="4" stroke={s.color} strokeWidth="2" strokeLinecap="round"
                        strokeDasharray={s.dashed ? "3 2" : undefined} />
                </svg>
                <strong>{s.values[hover] == null ? "—" : valueFormat(s.values[hover]!)}</strong>
                <span>{s.name}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
