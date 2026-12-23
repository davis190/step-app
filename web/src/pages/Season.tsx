import ChartCard from "../components/ChartCard";
import LineChart from "../components/LineChart";
import MarginBars from "../components/MarginBars";
import Tile from "../components/Tile";
import { compact, day as shortDay, month, n, pct, plural, sc, week, weekStart, weekTick } from "../lib/format";
import { nameOf, seriesVar } from "../lib/people";
import type { Season as S } from "../lib/types";

export default function Season({ s }: { s: S }) {
  const ppl = s.people;
  const keys = ppl.map((p) => p.key);
  const color = (k: string) => seriesVar(ppl, k);
  const ws = s.weeks;
  const x = ws.map((w) => w.week_end);
  const done = ws.filter((w) => w.complete);
  const rec = done.length ? done[done.length - 1].record : null;
  const st = s.standings;
  const cur = s.current_streak;

  const ser = (f: (w: S["weeks"][number], k: string) => number | null | undefined) =>
    ppl.map((p) => ({ key: p.key, name: p.name, color: color(p.key), values: ws.map((w) => f(w, p.key) ?? null) }));

  const table = (cols: string[], f: (w: S["weeks"][number]) => (string | number)[]) =>
    ({ columns: ["Week", ...cols], rows: ws.map((w) => [week(w.week_end), ...f(w)]) });

  const [a, b] = keys;
  return (
    <div className="page">
      <section className="hero card">
        <div>
          <div className="eyebrow">{s.year} season · {plural(done.length, "week")} decided</div>
          {rec ? (
            <div className="hero-figure">
              {keys.map((k, i) => (
                <span key={k}>{i > 0 && <span className="dash"> – </span>}{rec[k]}</span>
              ))}
              {rec.ties > 0 && <span className="hero-ties"> ({plural(rec.ties, "tie")})</span>}
            </div>
          ) : <div className="hero-figure">—</div>}
          <div className="hero-sub">
            {s.leader ? `${nameOf(ppl, s.leader)} leads` : "All square"}
            {cur.holder && cur.length >= 2 && ` · ${nameOf(ppl, cur.holder)} has won ${cur.length} straight`}
          </div>
        </div>
      </section>

      <div className="tiles-2">
        {ppl.map((p) => {
          const x = st[p.key];
          return (
            <section className="card person" key={p.key}>
              <h2><span className="swatch" style={{ background: color(p.key) }} aria-hidden="true" />{p.name}</h2>
              <div className="tiles">
                <Tile label="Record" value={`${x.wins}–${x.losses}${x.ties ? `–${x.ties}` : ""}`} />
                <Tile label="Season score" value={sc(x.season_score)}
                      note={`goal ${n(s.divisors[p.key])}/day = 7.00`} />
                <Tile label="Total steps" value={compact(x.total_steps)}
                      note={x.projected_total ? `on pace for ${compact(x.projected_total)}` : undefined} />
                <Tile label="Avg per day" value={n(x.avg_daily)} note={`${n(x.avg_weekly)} a week`} />
                <Tile label="Goal weeks" value={`${x.goal_weeks}`} note={`${pct(x.goal_rate)} of weeks ≥ 7.00`} />
                <Tile label="Longest streak" value={x.longest_streak ? `${x.longest_streak.length}` : "0"}
                      note={x.longest_streak ? `${shortDay(weekStart(x.longest_streak.start))} – ${shortDay(x.longest_streak.end)}` : "weeks won in a row"} />
                <Tile label="Best week" value={compact(x.best_week?.steps ?? 0)}
                      note={x.best_week ? week(x.best_week.week_end) : undefined} />
                <Tile label="Distance" value={`≈ ${n(x.miles)} mi`} note={`est. at ${n(s.steps_per_mile)} steps/mile`} />
              </div>
            </section>
          );
        })}
      </div>

      <ChartCard title="Weeks won" sub="Running total of weekly wins"
                 table={table(ppl.map((p) => p.name).concat("Ties"), (w) => [...keys.map((k) => w.record[k]), w.record.ties])}>
        <LineChart x={x} xLabel={weekTick} xTip={(v) => week(v)} series={ser((w, k) => w.record[k])} yFormat={(v) => `${v}`}
                   valueFormat={(v) => `${v}`} ariaLabel="Cumulative weeks won" />
      </ChartCard>

      <ChartCard title="Total steps" sub="Running total for the season"
                 table={table(ppl.map((p) => p.name), (w) => keys.map((k) => w.cum_steps[k]))}>
        <LineChart x={x} xLabel={weekTick} xTip={(v) => week(v)} series={ser((w, k) => w.cum_steps[k])} yFormat={compact}
                   valueFormat={compact} ariaLabel="Cumulative steps" />
      </ChartCard>

      <ChartCard title="Weekly score" sub="Weekly steps ÷ daily goal — 7.00 means the goal every day"
                 table={table(ppl.map((p) => p.name), (w) => keys.map((k) => sc(w.scores[k])))}>
        <LineChart x={x} xLabel={weekTick} xTip={(v) => week(v)} series={ser((w, k) => w.scores[k])} yFormat={(v) => v.toFixed(0)}
                   valueFormat={sc} refLine={{ value: s.goal_score, label: `Goal ${s.goal_score.toFixed(2)}` }}
                   yFromZero={false} ariaLabel="Weekly score" />
      </ChartCard>

      <ChartCard title="Weekly steps" sub="Each week, with the 4-week rolling average dashed"
                 table={table(ppl.flatMap((p) => [p.name, `${p.name} (4-wk avg)`]),
                              (w) => keys.flatMap((k) => [w.steps[k] ?? "—", w.rolling4[k]]))}>
        <LineChart x={x} xLabel={weekTick} xTip={(v) => week(v)} yFormat={compact} valueFormat={n} ariaLabel="Weekly steps"
                   series={[...ser((w, k) => w.steps[k]),
                            ...ppl.map((p) => ({ key: `${p.key}-r`, name: `${p.name} 4-wk avg`, color: color(p.key),
                                                 dashed: true, values: ws.map((w) => w.rolling4[p.key] ?? null) }))]} />
      </ChartCard>

      {keys.length === 2 && (
        <ChartCard title="Margin of victory" sub="Score gap each week — up, a win for the first; down, for the second"
                   table={table(["Winner", ...ppl.map((p) => `${p.name} margin`)],
                                (w) => [w.complete ? (w.winner ? nameOf(ppl, w.winner) : "Tie") : "—",
                                        ...keys.map((k) => w.margins[k] ?? "—")])}>
          <MarginBars
            xLabel={weekTick} xTip={(v) => week(v)} ariaLabel="Weekly score gap"
            upLabel={`${nameOf(ppl, a)} won ↑`} downLabel={`${nameOf(ppl, b)} won ↓`}
            legend={ppl.map((p) => ({ name: `${p.name} won`, color: color(p.key) }))}
            bars={ws.map((w) => {
              const gap = w.complete ? w.scores[a] - w.scores[b] : null;
              const win = w.winner;
              return {
                x: w.week_end, value: gap, color: win ? color(win) : "var(--text-secondary)",
                tip: !w.complete ? ["Not decided yet"]
                  : win ? [`${nameOf(ppl, win)} by ${n(w.margins[win])} steps`,
                           `score ${sc(w.scores[a])} – ${sc(w.scores[b])}`]
                  : ["Tie", `score ${sc(w.scores[a])} each`],
              };
            })} />
        </ChartCard>
      )}

      <section className="card">
        <h2>Records</h2>
        <dl className="records">
          {s.records.biggest_win && (
            <><dt>Biggest win</dt>
              <dd>{nameOf(ppl, s.records.biggest_win.winner)} by {n(s.records.biggest_win.margin)} steps · {week(s.records.biggest_win.week_end)}</dd></>
          )}
          {s.records.closest && (
            <><dt>Closest week</dt>
              <dd>{s.records.closest.winner ? `${nameOf(ppl, s.records.closest.winner)} by ${n(s.records.closest.margin)} steps` : "A tie"} · {week(s.records.closest.week_end)}</dd></>
          )}
          {s.records.most_combined && (
            <><dt>Most combined</dt>
              <dd>{n(Object.values(s.records.most_combined.steps).reduce((x, y) => x + y, 0))} steps · {week(s.records.most_combined.week_end)}</dd></>
          )}
          {s.records.fewest_combined && (
            <><dt>Fewest combined</dt>
              <dd>{n(Object.values(s.records.fewest_combined.steps).reduce((x, y) => x + y, 0))} steps · {week(s.records.fewest_combined.week_end)}</dd></>
          )}
          <dt>Both hit goal</dt><dd>{plural(s.records.both_hit_goal, "week")}</dd>
          {ppl.map((p) => st[p.key].worst_week && (
            <span key={p.key} className="contents">
              <dt>{p.name}'s lightest week</dt>
              <dd>{n(st[p.key].worst_week!.steps)} · {week(st[p.key].worst_week!.week_end)}</dd>
            </span>
          ))}
          {ppl.map((p) => st[p.key].avg_margin_won != null && (
            <span key={`m${p.key}`} className="contents">
              <dt>{p.name}'s average winning margin</dt>
              <dd>{n(st[p.key].avg_margin_won)} steps</dd>
            </span>
          ))}
        </dl>
      </section>

      <section className="card">
        <h2>By month</h2>
        <p className="sub">Weeks go to the month they end in</p>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr><th>Month</th>{ppl.map((p) => <th key={p.key}>{p.name} wins</th>)}<th>Ties</th>
                {ppl.map((p) => <th key={`s${p.key}`}>{p.name} avg/week</th>)}</tr>
            </thead>
            <tbody>
              {s.months.map((m) => (
                <tr key={m.month}>
                  <td>{month(m.month)}</td>
                  {keys.map((k) => <td key={k} className={winnerOfMonth(m.wins, k) ? "strong" : ""}>{m.wins[k]}</td>)}
                  <td>{m.ties || ""}</td>
                  {keys.map((k) => <td key={`s${k}`}>{n(m.avg_weekly[k])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function winnerOfMonth(wins: Record<string, number>, k: string) {
  const top = Math.max(...Object.values(wins));
  return top > 0 && wins[k] === top && Object.values(wins).filter((v) => v === top).length === 1;
}
