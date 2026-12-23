export interface PersonRef { key: string; name: string }

export interface Me {
  person: string; name: string; people: PersonRef[]; seasons: number[];
  today: string; timezone: string; latest_week: string;
  open_weeks: OpenWeek[];
}

/** A finished week someone hasn't entered yet (newest first). */
export interface OpenWeek { week_end: string; entered: Record<string, number>; missing: string[] }

export type ByPerson<T> = Record<string, T>;

export interface Week {
  week_end: string;
  steps: ByPerson<number>;
  scores: ByPerson<number>;
  complete: boolean;
  winner: string | null;
  tie: boolean;
  margins: ByPerson<number>;
  record: ByPerson<number> & { ties: number };
  cum_steps: ByPerson<number>;
  season_score: ByPerson<number>;
  rolling4: ByPerson<number>;
}

export interface WeekRef { week_end: string; steps: number }
export interface Streak { length: number; start: string; end: string }

export interface Standing {
  wins: number; losses: number; ties: number; weeks: number; total_steps: number;
  avg_weekly: number | null; avg_daily: number | null; season_score: number | null;
  goal_weeks: number; goal_rate: number | null;
  best_week: WeekRef | null; worst_week: WeekRef | null;
  avg_margin_won: number | null; longest_streak: Streak | null; miles: number;
  projected_total?: number;
}

export interface RecordWeek {
  week_end: string; steps: ByPerson<number>; scores: ByPerson<number>; winner: string | null; margin: number;
}

export interface Month {
  month: string; wins: ByPerson<number>; ties: number; steps: ByPerson<number>; weeks: ByPerson<number>;
  avg_weekly: ByPerson<number | null>;
}

export interface Season {
  year: number; divisors: ByPerson<number>; people: PersonRef[]; weeks: Week[];
  standings: ByPerson<Standing>; current_streak: { holder: string | null; length: number };
  records: { biggest_win: RecordWeek | null; closest: RecordWeek | null; most_combined: RecordWeek | null;
             fewest_combined: RecordWeek | null; both_hit_goal: number };
  months: Month[]; leader: string | null; weeks_in_season: number; goal_score: number; steps_per_mile: number;
}

export interface AllTime {
  people: PersonRef[];
  seasons: { year: number; wins: ByPerson<number>; ties: number; total_steps: ByPerson<number>;
             season_score: ByPerson<number | null>; weeks: number; leader: string | null }[];
  head_to_head: ByPerson<number> & { ties: number };
  total_steps: ByPerson<number>;
  miles: ByPerson<number>;
  best_week_ever: ByPerson<WeekRef>;
  longest_streak_ever: ByPerson<Streak>;
  yoy: { week: number; by_year: Record<string, { week_end: string; steps: ByPerson<number> }> }[];
}
