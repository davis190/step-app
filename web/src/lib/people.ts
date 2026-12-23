import type { PersonRef } from "./types";

/** Color follows the person, never their rank: the first registered person is slot 1, the second slot 2. */
export function seriesVar(people: PersonRef[], key: string): string {
  const i = people.findIndex((p) => p.key === key);
  return `var(--series-${i + 1})`;
}

export const nameOf = (people: PersonRef[], key: string | null | undefined) =>
  people.find((p) => p.key === key)?.name ?? "—";
