import { n, sc, week } from "../lib/format";
import { nameOf, seriesVar } from "../lib/people";
import type { Season } from "../lib/types";

export default function Weeks({ s }: { s: Season }) {
  const ppl = s.people;
  const keys = ppl.map((p) => p.key);
  const rows = [...s.weeks].reverse();
  return (
    <div className="page">
      <section className="card">
        <h2>{s.year} weeks</h2>
        <p className="sub">Newest first · score = steps ÷ daily goal ({ppl.map((p) => `${p.name} ${n(s.divisors[p.key])}`).join(", ")}) · margin = steps above or below a tie</p>
        <div className="table-wrap">
          <table className="data weeks">
            <thead>
              <tr>
                <th>Week (Sun–Sat)</th>
                {ppl.map((p) => <th key={p.key} colSpan={3}>{p.name}</th>)}
                <th>Winner</th><th>Record</th>
              </tr>
              <tr className="subhead">
                <th></th>
                {ppl.map((p) => ["Steps", "Score", "Margin"].map((h) => <th key={p.key + h}>{h}</th>))}
                <th></th><th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((w) => (
                <tr key={w.week_end} className={w.complete ? "" : "pending"}>
                  <td>{week(w.week_end)}</td>
                  {keys.map((k) => (
                    <FragmentCells key={k} steps={w.steps[k]} score={w.scores[k]} margin={w.margins[k]}
                                   goal={(w.scores[k] ?? 0) >= s.goal_score} />
                  ))}
                  <td>
                    {w.complete ? (w.winner
                      ? <><span className="swatch" style={{ background: seriesVar(ppl, w.winner) }} aria-hidden="true" />{nameOf(ppl, w.winner)}</>
                      : "Tie") : <span className="muted">waiting</span>}
                  </td>
                  <td className="muted">{keys.map((k) => w.record[k]).join("–")}{w.record.ties ? `–${w.record.ties}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="fine muted">● = averaged the daily goal that week (score ≥ 7.00)</p>
      </section>
    </div>
  );
}

function FragmentCells({ steps, score, margin, goal }: { steps?: number; score?: number; margin?: number; goal: boolean }) {
  return (
    <>
      <td>{n(steps)}</td>
      <td>{sc(score)}{goal && <span className="goal-dot" title="averaged the daily goal"> ●</span>}</td>
      <td className={margin == null ? "" : margin > 0 ? "pos" : margin < 0 ? "neg" : ""}>
        {margin == null ? "—" : `${margin > 0 ? "+" : ""}${n(margin)}`}
      </td>
    </>
  );
}
