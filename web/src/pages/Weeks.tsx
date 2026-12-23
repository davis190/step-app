import PersonName from "../components/PersonName";
import { n, sc, week } from "../lib/format";
import { nameOf } from "../lib/people";
import type { Me, Season } from "../lib/types";

interface Row {
  week_end: string; steps: Record<string, number>; scores: Record<string, number>;
  complete: boolean; winner: string | null; gap: number | null; margin: number | null; record: string; missing: string[];
}

export default function Weeks({ s, me }: { s: Season; me: Me }) {
  const ppl = s.people;
  const keys = ppl.map((p) => p.key);
  const [a, b] = keys;
  const rows: Row[] = s.weeks.map((w) => ({
    week_end: w.week_end, steps: w.steps, scores: w.scores, complete: w.complete, winner: w.winner,
    gap: w.complete ? Math.abs(w.scores[a] - w.scores[b]) : null,
    margin: w.winner ? w.margins[w.winner] : null,
    record: keys.map((k) => w.record[k]).join("–") + (w.record.ties ? `–${w.record.ties}` : ""),
    missing: keys.filter((k) => w.steps[k] == null),
  }));
  // finished weeks nobody has entered yet aren't in the season data — show them too, so gaps are visible here
  const have = new Set(rows.map((r) => r.week_end));
  for (const o of me.open_weeks) {
    if (!have.has(o.week_end) && Number(o.week_end.slice(0, 4)) === s.year)
      rows.push({ week_end: o.week_end, steps: {}, scores: {}, complete: false, winner: null, gap: null,
                  margin: null, record: "", missing: o.missing });
  }
  rows.sort((x, y) => y.week_end.localeCompare(x.week_end));
  const goal = (r: Row, k: string) => (r.scores[k] ?? 0) >= s.goal_score;

  return (
    <div className="page">
      <section className="card">
        <h2>{s.year}, week by week</h2>
        <p className="sub">Newest first. Weeks run Sunday–Saturday, like Fitbit. ✓ = averaged the daily goal
          ({ppl.map((p) => `${p.name} ${n(s.divisors[p.key])}`).join(", ")}).</p>
        <div className="table-wrap">
          <table className="data weeks">
            <thead>
              <tr>
                <th>Week</th>
                {ppl.map((p) => <th key={p.key}><PersonName people={ppl} k={p.key} /></th>)}
                {ppl.map((p) => <th key={`s${p.key}`} className="wide-only">{p.name} score</th>)}
                <th className="winner">Winner</th>
                <th title="Winning margin in goal-days (1.00 = one day of your goal)"><span className="wide-only">Won </span>by</th>
                <th className="wide-only">Record</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.week_end} className={r.complete ? "" : "pending"}>
                  <td>{week(r.week_end).replace(/, \d{4}/g, "")}</td>
                  {keys.map((k) => (
                    <td key={k}>{r.steps[k] == null ? <span className="muted">—</span> : n(r.steps[k])}
                      <span className="check" aria-label={goal(r, k) ? "hit the goal" : undefined}>{goal(r, k) ? "✓" : ""}</span></td>
                  ))}
                  {keys.map((k) => <td key={`s${k}`} className="wide-only">{sc(r.scores[k])}</td>)}
                  <td className="winner">
                    {r.complete
                      ? (r.winner ? <PersonName people={ppl} k={r.winner} initial /> : "Tie")
                      : <span className="muted">waiting<span className="wide-only"> on {r.missing.length === keys.length ? "both" : r.missing.map((k) => nameOf(ppl, k)).join(", ")}</span></span>}
                  </td>
                  <td title={r.margin != null ? `${n(r.margin)} steps` : undefined}>{r.gap == null ? "" : r.gap.toFixed(2)}</td>
                  <td className="wide-only muted">{r.record}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="fine muted">Won by = score difference in goal-days: 1.00 is one full day of your daily goal.</p>
      </section>
    </div>
  );
}
