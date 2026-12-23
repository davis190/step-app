import ChartCard from "../components/ChartCard";
import LineChart from "../components/LineChart";
import Scoreline from "../components/Scoreline";
import Tile from "../components/Tile";
import { compact, day, n, plural, sc, week } from "../lib/format";
import PersonName from "../components/PersonName";
import { seriesVar } from "../lib/people";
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
        <div className="eyebrow">All time · weeks won across {plural(a.seasons.length, "season")}</div>
        <Scoreline people={ppl} counts={h} ties={h.ties} />
        <div className="hero-sub">
          Seasons won: {ppl.map((p) => `${p.name} ${a.seasons.filter((s) => s.leader === p.key && s.year < Number(thisYear)).length}`).join(" · ")}
          {" "}(not counting {thisYear}, still in progress).
        </div>
      </section>

      <div className="tiles-2">
        {ppl.map((p) => (
          <section className="card person" key={p.key}>
            <h2><span className="swatch" style={{ background: seriesVar(ppl, p.key) }} aria-hidden="true" />{p.name}</h2>
            <div className="tiles">
              <Tile label="Lifetime steps" value={compact(a.total_steps[p.key])} note={n(a.total_steps[p.key])} />
              <Tile label="Distance" value={`≈ ${n(a.miles[p.key])} mi`} note="estimated" />
              <Tile label="Best week ever" value={n(a.best_week_ever[p.key]?.steps)}
                    note={a.best_week_ever[p.key] ? week(a.best_week_ever[p.key].week_end, true) : undefined} />
              <Tile label="Longest win streak" value={plural(a.longest_streak_ever[p.key]?.length ?? 0, "week")}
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
              <tr><th>Season</th><th>Winner</th>{ppl.map((p) => <th key={p.key}><PersonName people={ppl} k={p.key} /><span className="wide-only"> wins</span></th>)}<th>Ties</th>
                {ppl.map((p) => <th key={`s${p.key}`} className="wide-only">{p.name} avg score</th>)}
                {ppl.map((p) => <th key={`t${p.key}`} className="wide-only">{p.name} steps</th>)}</tr>
            </thead>
            <tbody>
              {[...a.seasons].reverse().map((s) => (
                <tr key={s.year}>
                  <td>{s.year}{String(s.year) === thisYear && <span className="muted"> · so far</span>}</td>
                  <td>{s.leader ? <PersonName people={ppl} k={s.leader} /> : "Tied"}</td>
                  {keys.map((k) => <td key={k}>{s.wins[k]}</td>)}<td>{s.ties || ""}</td>
                  {keys.map((k) => <td key={`s${k}`} className="wide-only">{sc(s.season_score[k])}</td>)}
                  {keys.map((k) => <td key={`t${k}`} className="wide-only">{n(s.total_steps[k])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {lastYear && ppl.map((p) => (
        <ChartCard key={p.key} title={`${p.name}: ${thisYear} vs ${lastYear}`} sub={`Weekly steps, week by week — ${thisYear} solid, ${lastYear} dashed`}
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
