import type { PersonRef } from "../lib/types";
import { plural } from "../lib/format";
import { seriesVar } from "../lib/people";

/** "Clayton 25 – 24 Ashley": each number sits under its owner's name and color, so it's never ambiguous. */
export default function Scoreline({ people, counts, ties }: {
  people: PersonRef[]; counts: Record<string, number>; ties?: number;
}) {
  return (
    <div className="scoreline" aria-label={people.map((p) => `${p.name} ${counts[p.key] ?? 0}`).join(", ")}>
      {people.map((p, i) => (
        <div key={p.key} className={`side ${i ? "right" : ""}`}>
          <div className="who"><span className="swatch" style={{ background: seriesVar(people, p.key) }} aria-hidden="true" />{p.name}</div>
          <div className="num">{counts[p.key] ?? 0}</div>
        </div>
      )).flatMap((el, i) => (i ? [<div key="vs" className="vs" aria-hidden="true">–</div>, el] : [el]))}
      {!!ties && <div className="ties">{plural(ties, "tie")}</div>}
    </div>
  );
}
