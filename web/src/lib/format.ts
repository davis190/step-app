const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const n = (x: number | null | undefined) => (x == null ? "—" : Math.round(x).toLocaleString("en-US"));
/** Scores are cut, not rounded, to 2 places: 6.998 shows 6.99, so "7.00" always means the goal was met. */
export const sc = (x: number | null | undefined) =>
  x == null ? "—" : (Math.floor(Math.round(x * 1e6) / 1e4) / 100).toFixed(2);
export const pct = (x: number | null | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`);

export function compact(x: number): string {
  const a = Math.abs(x);
  if (a >= 1_000_000) return `${+(x / 1_000_000).toFixed(a >= 10_000_000 ? 0 : 1)}M`;
  if (a >= 10_000) return `${Math.round(x / 1000)}K`;
  return Math.round(x).toLocaleString("en-US");
}

/** "2026-12-20" → "Dec 20" (or "Dec 20, 2026") — parsed as a calendar date, never through a timezone. */
export function day(iso: string, year = false): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${MONTHS[m - 1]} ${d}${year ? `, ${y}` : ""}`;
}

function parts(iso: string) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}
const iso = (t: Date) => t.toISOString().slice(0, 10);

/** Weeks are Fitbit weeks, Sunday–Saturday, keyed by their Saturday. → the Sunday that starts it. */
export function weekStart(end: string): string {
  const t = parts(end);
  t.setUTCDate(t.getUTCDate() - 6);
  return iso(t);
}

/** "2026-12-19" (a Saturday) → "Dec 13–19"; across months "Nov 29–Dec 5"; across years with both years. */
export function week(end: string, year = false): string {
  const s = weekStart(end);
  const [sy, sm, sd] = s.split("-").map(Number);
  const [ey, em, ed] = end.split("-").map(Number);
  if (sy !== ey) return `${MONTHS[sm - 1]} ${sd}, ${sy}–${MONTHS[em - 1]} ${ed}, ${ey}`;
  const tail = year ? `, ${ey}` : "";
  return sm === em ? `${MONTHS[sm - 1]} ${sd}–${ed}${tail}` : `${MONTHS[sm - 1]} ${sd}–${MONTHS[em - 1]} ${ed}${tail}`;
}

/** Axis tick for a week: its starting Sunday, "Dec 13". */
export const weekTick = (end: string) => day(weekStart(end));

export const month = (ym: string) => MONTHS[Number(ym.split("-")[1]) - 1];
export const plural = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;

/** A score gap in goal-days (1.00 = one full day of your daily goal). */
export const gd = (x: number | null | undefined) =>
  x == null ? "—" : `${Math.abs(x).toFixed(2)} goal-day${Math.abs(x) === 1 ? "" : "s"}`;
