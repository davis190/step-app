import { useState } from "react";
import ChartCard from "../components/ChartCard";
import LineChart from "../components/LineChart";
import MarginBars from "../components/MarginBars";
import PersonName from "../components/PersonName";
import Scoreline from "../components/Scoreline";
import Tile from "../components/Tile";
import { day, gd, month, n, pct, plural, sc, week, weekStart, weekTick } from "../lib/format";
import { nameOf, seriesVar } from "../lib/people";
import type { Me, Season as S, Week } from "../lib/types";

export default function Season({ s, me }: { s: S; me: Me }) {
  const ppl = s.people;
  const keys = ppl.map((p) => p.key);
  const [a, b] = keys;
  const color = (k: string) => seriesVar(ppl, k);
  const ws = s.weeks;
  const x = ws.map((w) => w.week_end);
  const done = ws.filter((w) => w.complete);
  const rec = done.length ? done[done.length - 1].record : null;
  const st = s.standings;
  const cur = s.current_streak;
  const isCurrent = s.year === me.seasons[me.seasons.length - 1];
  const over = !isCurrent || done.length >= s.weeks_in_season;
  const lead = rec && s.leader ? Math.abs(rec[a] - rec[b]) : 0;
  const [metric, setMetric] = useState<"score" | "steps">("score");

  const ser = (f: (w: Week, k: string) => number | null | undefined) =>
    ppl.map((p) => ({ key: p.key, name: p.name, color: color(p.key), values: ws.map((w) => f(w, p.key) ?? null) }));
  const table = (cols: string[], f: (w: Week) => (string | number)[]) =>
    ({ columns: ["Week", ...cols], rows: ws.map((w) => [week(w.week_end), ...f(w)]) });
  const gap = (w: { scores: Record<string, number> }) => Math.abs((w.scores[a] ?? 0) - (w.scores[b] ?? 0));

  return (
    <div className="page">
      {/* ── the headline: who's winning, in words ─────────────────────────── */}
      <section className="hero card">
        <div className="eyebrow">{s.year} season · {done.length} of {s.weeks_in_season} weeks decided</div>
        {rec ? <Scoreline people={ppl} counts={rec} ties={rec.ties} /> : <div className="hero-empty">No weeks decided yet</div>}
        <div className="hero-sub">
          {!s.leader ? "All square." : over
            ? `${nameOf(ppl, s.leader)} won the ${s.year} season by ${plural(lead, "week")}.`
            : `${nameOf(ppl, s.leader)} leads by ${plural(lead, "week")}.`}
          {cur.holder && cur.length >= 2 && ` ${nameOf(ppl, cur.holder)} has won ${cur.length} in a row.`}
        </div>
        <p className="how">
          <strong>How it works:</strong> your weekly score is how many days' worth of your daily goal you walked
          (steps ÷ {ppl.map((p) => `${p.name} ${n(s.divisors[p.key])}`).join(" · ")}). 7.00 means you hit your
          goal every day. Higher score wins the week; most weeks won takes the season.
        </p>
      </section>

      {isCurrent && <Latest s={s} me={me} />}

      {/* ── each person: four numbers that matter, the rest one click away ──── */}
      <div className="tiles-2">
        {ppl.map((p) => {
          const x = st[p.key];
          const goal = s.divisors[p.key];
          const streakNow = cur.holder === p.key && cur.length >= 2;
          return (
            <section className="card person" key={p.key}>
              <h2><span className="swatch" style={{ background: color(p.key) }} aria-hidden="true" />{p.name}
                <span className="record">{x.wins}–{x.losses}{x.ties ? `–${x.ties}` : ""}</span></h2>
              <div className="tiles">
                <Tile label="Steps a day" value={n(x.avg_daily)}
                      note={x.avg_daily != null ? `${pct(x.avg_daily / goal)} of the ${n(goal)} goal` : undefined} />
                <Tile label="Goal weeks" value={`${x.goal_weeks} of ${x.weeks}`} note="averaged the goal every day" />
                <Tile label="Best week" value={n(x.best_week?.steps)} note={x.best_week ? week(x.best_week.week_end) : undefined} />
                {streakNow
                  ? <Tile label="Win streak" value={`${cur.length} weeks`} note="and counting" />
                  : <Tile label="Longest win streak" value={plural(x.longest_streak?.length ?? 0, "week")}
                          note={x.longest_streak ? `${day(weekStart(x.longest_streak.start))} – ${day(x.longest_streak.end)}` : undefined} />}
              </div>
              <details className="more">
                <summary>More stats</summary>
                <div className="tiles">
                  <Tile label="Total steps" value={n(x.total_steps)}
                        note={x.projected_total && !over ? `on pace for ${n(x.projected_total)}` : undefined} />
                  <Tile label="Average score" value={sc(x.season_score)} note="7.00 = goal every day" />
                  <Tile label="Distance" value={`≈ ${n(x.miles)} mi`} note={`at ${n(s.steps_per_mile)} steps a mile`} />
                  <Tile label="Lightest week" value={n(x.worst_week?.steps)}
                        note={x.worst_week ? week(x.worst_week.week_end) : undefined} />
                  {streakNow && x.longest_streak && (
                    <Tile label="Longest win streak" value={plural(x.longest_streak.length, "week")}
                          note={`${day(weekStart(x.longest_streak.start))} – ${day(x.longest_streak.end)}`} />
                  )}
                  <Tile label="Average win" value={x.avg_margin_won != null ? `${n(x.avg_margin_won)}` : "—"}
                        note="steps ahead, in weeks won" />
                </div>
              </details>
            </section>
          );
        })}
      </div>

      {/* ── charts: the race, each week, the margins ──────────────────────── */}
      <ChartCard title="The race" sub="Weeks won so far — whoever's line is on top is leading"
                 table={table(ppl.map((p) => p.name).concat("Ties"), (w) => [...keys.map((k) => w.record[k]), w.record.ties])}>
        <LineChart x={x} xLabel={weekTick} xTip={(v) => week(v)} series={ser((w, k) => w.record[k])} yFormat={(v) => `${v}`}
                   valueFormat={(v) => `${v}`} ariaLabel="Weeks won so far" />
      </ChartCard>

      <ChartCard title="Every week"
                 sub={metric === "score" ? "Weekly score — above the dashed line means the daily goal every day"
                                         : "Weekly steps"}
                 controls={
                   <div className="seg" role="group" aria-label="Measure">
                     {(["score", "steps"] as const).map((m) => (
                       <button key={m} className={metric === m ? "on" : ""} aria-pressed={metric === m}
                               onClick={() => setMetric(m)}>{m === "score" ? "Score" : "Steps"}</button>
                     ))}
                   </div>
                 }
                 table={metric === "score"
                   ? table(ppl.map((p) => p.name), (w) => keys.map((k) => sc(w.scores[k])))
                   : table(ppl.map((p) => p.name), (w) => keys.map((k) => w.steps[k] ?? "—"))}>
        {metric === "score"
          ? <LineChart x={x} xLabel={weekTick} xTip={(v) => week(v)} series={ser((w, k) => w.scores[k])}
                       yFormat={(v) => v.toFixed(0)} valueFormat={sc} yFromZero={false} ariaLabel="Weekly score"
                       refLine={{ value: s.goal_score, label: "Goal" }} />
          : <LineChart x={x} xLabel={weekTick} xTip={(v) => week(v)} series={ser((w, k) => w.steps[k])}
                       yFormat={(v) => `${Math.round(v / 1000)}K`} valueFormat={n} ariaLabel="Weekly steps" />}
      </ChartCard>

      {keys.length === 2 && (
        <ChartCard title="Who won each week, and by how much"
                   sub={<>Bars up: {nameOf(ppl, a)} won. Bars down: {nameOf(ppl, b)} won. Height is the winning
                     margin in goal-days — 1.00 is one full day of your goal.</>}
                   table={table(["Winner", "Won by (goal-days)", "Won by (steps)"],
                                (w) => !w.complete ? ["—", "—", "—"] : w.winner
                                  ? [nameOf(ppl, w.winner), gap(w).toFixed(2), n(w.margins[w.winner])]
                                  : ["Tie", "0.00", "0"])}>
          <MarginBars
            xLabel={weekTick} xTip={(v) => week(v)} ariaLabel="Winning margin each week"
            upLabel={`${nameOf(ppl, a)} won ↑`} downLabel={`${nameOf(ppl, b)} won ↓`}
            legend={ppl.map((p) => ({ name: `${p.name} won`, color: color(p.key) }))}
            bars={ws.map((w) => {
              const win = w.winner;
              return {
                x: w.week_end, value: w.complete ? w.scores[a] - w.scores[b] : null,
                color: win ? color(win) : "var(--text-secondary)",
                tip: !w.complete ? ["Not decided yet"]
                  : win ? [`${nameOf(ppl, win)} by ${gd(gap(w))}`,
                           `${n(w.margins[win])} steps · score ${sc(w.scores[a])} – ${sc(w.scores[b])}`]
                  : ["Tie", `score ${sc(w.scores[a])} each`],
              };
            })} />
        </ChartCard>
      )}

      {/* ── records ───────────────────────────────────────────────────────── */}
      <section className="card">
        <h2>Season records</h2>
        <div className="records-grid">
          {s.records.biggest_win && (
            <Tile label="Biggest win" value={<PersonName people={ppl} k={s.records.biggest_win.winner!} />}
                  note={`by ${gd(gap(s.records.biggest_win))} (${n(s.records.biggest_win.margin)} steps) · ${week(s.records.biggest_win.week_end)}`} />
          )}
          {s.records.closest && (
            <Tile label="Closest week"
                  value={s.records.closest.winner ? <PersonName people={ppl} k={s.records.closest.winner} /> : "A tie"}
                  note={`${s.records.closest.winner ? `by ${n(s.records.closest.margin)} steps · ` : ""}${week(s.records.closest.week_end)}`} />
          )}
          {s.records.most_combined && (
            <Tile label="Most steps together" value={n(sum(s.records.most_combined.steps))}
                  note={week(s.records.most_combined.week_end)} />
          )}
          {s.records.fewest_combined && (
            <Tile label="Fewest steps together" value={n(sum(s.records.fewest_combined.steps))}
                  note={week(s.records.fewest_combined.week_end)} />
          )}
          <Tile label="Both hit the goal" value={plural(s.records.both_hit_goal, "week")}
                note={done.length ? `${pct(s.records.both_hit_goal / done.length)} of weeks` : undefined} />
        </div>
      </section>

      <section className="card">
        <h2>By month</h2>
        <p className="sub">Weeks count toward the month they end in</p>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr><th>Month</th>{ppl.map((p) => <th key={p.key}><PersonName people={ppl} k={p.key} /><span className="wide-only"> wins</span></th>)}<th>Ties</th>
                {ppl.map((p) => <th key={`s${p.key}`} className="wide-only">{p.name} avg/week</th>)}</tr>
            </thead>
            <tbody>
              {s.months.map((m) => (
                <tr key={m.month}>
                  <td>{month(m.month)}</td>
                  {keys.map((k) => <td key={k} className={winnerOfMonth(m.wins, k) ? "strong" : ""}>{m.wins[k]}</td>)}
                  <td>{m.ties || ""}</td>
                  {keys.map((k) => <td key={`s${k}`} className="wide-only">{n(m.avg_weekly[k])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

/** Right now: the last result, and every finished week still waiting on someone. */
function Latest({ s, me }: { s: S; me: Me }) {
  const ppl = s.people;
  const last = [...s.weeks].reverse().find((w) => w.complete);
  const open = me.open_weeks;
  const [a, b] = ppl.map((p) => p.key);
  const who = (ks: string[]) => ks.length === ppl.length && ppl.length === 2 ? "both of you" : ks.map((k) => nameOf(ppl, k)).join(" and ");
  return (
    <section className="card latest">
      <div>
        <div className="eyebrow">Last result{last && ` · ${week(last.week_end)}`}</div>
        {last ? (
          <>
            <div className="latest-head">
              {last.winner
                ? <><PersonName people={ppl} k={last.winner} /> won by {gd(Math.abs(last.scores[a] - last.scores[b]))}</>
                : "A tie"}
            </div>
            <ul className="latest-rows">
              {ppl.map((p) => (
                <li key={p.key}>
                  <PersonName people={ppl} k={p.key} />
                  <span className="v">{n(last.steps[p.key])}</span>
                  <span className="muted">score {sc(last.scores[p.key])}{last.scores[p.key] >= s.goal_score && " ✓"}</span>
                </li>
              ))}
            </ul>
          </>
        ) : <p className="muted">No results yet.</p>}
      </div>
      <div>
        <div className="eyebrow">Still to enter</div>
        {open.length ? (
          <>
            <ul className="open-list">
              {open.map((o) => (
                <li key={o.week_end}>
                  <span className="wk">{week(o.week_end)}</span>
                  <span className="muted">waiting on {who(o.missing)}</span>
                </li>
              ))}
            </ul>
            <p className="fine muted">Reply in that week's thread in #step-challenge — late is fine.</p>
          </>
        ) : <div className="latest-head">All caught up ✓</div>}
      </div>
    </section>
  );
}

const sum = (o: Record<string, number>) => Object.values(o).reduce((x, y) => x + y, 0);

function winnerOfMonth(wins: Record<string, number>, k: string) {
  const top = Math.max(...Object.values(wins));
  return top > 0 && wins[k] === top && Object.values(wins).filter((v) => v === top).length === 1;
}
