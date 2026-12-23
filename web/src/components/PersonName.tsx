import type { PersonRef } from "../lib/types";
import { nameOf, seriesVar } from "../lib/people";

/** A person's name with their color swatch — color is never the only cue (narrow: the initial stands in). */
export default function PersonName({ people, k, initial }: { people: PersonRef[]; k: string; initial?: boolean }) {
  const name = nameOf(people, k);
  return (
    <span className="pname" title={name}>
      <span className="swatch" style={{ background: seriesVar(people, k) }} aria-hidden="true" />
      {initial
        ? <><span className="wide-only">{name}</span><span className="narrow-only" aria-label={name}>{name[0]}</span></>
        : name}
    </span>
  );
}
