import ChartCard from "../components/ChartCard";
import LineChart from "../components/LineChart";
import Tile from "../components/Tile";
import { compact, day, n, plural, sc, week } from "../lib/format";
import { nameOf, seriesVar } from "../lib/people";
import type { AllTime as A } from "../lib/types";

export default function AllTime({ a }: { a: A }) {
  const ppl = a.people;
  const keys = ppl.map((p) => p.key);
  const years = a.seasons.map((s) => String(s.year));
  const [thisYear, lastYear] = [years[years.length - 1], years[years.length - 2]];
  const weeksIdx = a.yoy.map((r) => String(r.week));
  const h = a.head_to_head;
  return (
    <div className="page">
      <section className="hero card">
        <div className="eyebrow">All time · {plural(a.seasons.length, "season")}</div>
        <div className="hero-figure">
          {keys.map((k, i) => <span key={k}>{i > 0 && <span className="dash"> – </span>}{h[k]}</span>)}
          {h.ties > 0 && <span className="hero-ties"> ({plural(h.ties, "tie")})</span>}
        </div>
        <div className="hero-sub">Head to head, {ppl.map((p) => p.name).join(" – ")}</div>
      </section>

      <div className="tiles-2">
        {ppl.map((p) => (
          <section className="card person" key={p.key}>
            <h2><span className="swatch" style={{ background: seriesVar(ppl, p.key) }} aria-hidden="true" />{p.name}</h2>
            <div className="tiles">
              <Tile label="Lifetime steps" value={compact(a.total_steps[p.key])} />
              <Tile label="Distance" value={`≈ ${n(a.miles[p.key])} mi`} note="estimated" />
              <Tile label="Best week ever" value={compact(a.best_week_ever[p.key]?.steps ?? 0)}
                    note={a.best_week_ever[p.key] ? week(a.best_week_ever[p.key].week_end, true) : undefined} />
              <Tile label="Longest streak" value={`${a.longest_streak_ever[p.key]?.length ?? 0}`}
                    note={a.longest_streak_ever[p.key] ? `ended ${day(a.longest_streak_ever[p.key].end, true)}` : "weeks won in a row"} />
            </div>
          </section>
        ))}
      </div>

      <section className="card">
        <h2>Seasons</h2>
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr><th>Season</th><th>Weeks</th>{ppl.map((p) => <th key={p.key}>{p.name} wins</th>)}<th>Ties</th>
                {ppl.map((p) => <th key={`s${p.key}`}>{p.name} score</th>)}
                {ppl.map((p) => <th key={`t${p.key}`}>{p.name} steps</th>)}<th>Winner</th></tr>
            </thead>
            <tbody>
              {[...a.seasons].reverse().map((s) => (
                <tr key={s.year}>
                  <td>{s.year}</td><td>{s.weeks}</td>
                  {keys.map((k) => <td key={k}>{s.wins[k]}</td>)}<td>{s.ties || ""}</td>
                  {keys.map((k) => <td key={`s${k}`}>{sc(s.season_score[k])}</td>)}
                  {keys.map((k) => <td key={`t${k}`}>{n(s.total_steps[k])}</td>)}
                  <td>{s.leader ? nameOf(ppl, s.leader) : "Tied"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {lastYear && ppl.map((p) => (
        <ChartCard key={p.key} title={`${p.name}: ${thisYear} vs ${lastYear}`} sub="Weekly steps by week of the season"
                   table={{ columns: ["Week", thisYear, lastYear],
                            rows: a.yoy.map((r) => [r.week, r.by_year[thisYear]?.steps[p.key] ?? "—",
                                                     r.by_year[lastYear]?.steps[p.key] ?? "—"]) }}>
          <LineChart x={weeksIdx} xLabel={(v) => `Wk ${v}`} yFormat={compact} valueFormat={n}
                     ariaLabel={`${p.name} weekly steps, ${thisYear} vs ${lastYear}`}
                     series={[
                       { key: thisYear, name: thisYear, color: seriesVar(ppl, p.key),
                         values: a.yoy.map((r) => r.by_year[thisYear]?.steps[p.key] ?? null) },
                       { key: lastYear, name: lastYear, color: "var(--text-secondary)", dashed: true,
                         values: a.yoy.map((r) => r.by_year[lastYear]?.steps[p.key] ?? null) },
                     ]} />
        </ChartCard>
      ))}
    </div>
  );
}
