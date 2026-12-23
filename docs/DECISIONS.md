# Decisions

2026-12-22 — initial build (from the planning conversation)

- **Fitbit weeks: Sunday–Saturday** (corrected the same day — the first draft used Monday–Sunday). Keyed by the
  Saturday, shown as a range ("Dec 13–19"). The sheet's Sunday dates are the day AFTER each week (Clayton,
  2026-12-22: "always assume the Sunday date listed is the Sunday after the week ended"; the sheet started as
  Monday–Sunday and the dates were never changed). Every row keeps its season: 2025 = Jan 4 – Dec 27, 2025.
- **Weekly totals only.** No daily entries. A total with no week goes to the latest finished week (on Sunday,
  yesterday's); late entries and explicit weeks ("week of 12/13", "two weeks ago") are normal.
- **Scoring copied from the sheet, margin bug fixed.** Clayton's "lost/won by" used ×12,500 (one row ×12,000);
  each person's margin now uses their own divisor, as Ashley's column always did. Ties: no winner (blank in the
  sheet); the record shows ties separately.
- **Goals per season.** SEASON#<year> freezes each person's daily goal the first time a season is written; the
  PERSON row holds the default for new seasons.
- **Light model, no agent.** Unlike healthagent there is no AgentCore/Strands/Memory: two narrow roles (`parser`
  for text, `reader` for screenshots) called with Bedrock Converse and a forced tool, from the worker Lambda.
  Bare numbers skip the model entirely, so the daily budget stop never blocks the common case.
- **Screenshots aren't stored.** Read in memory and discarded (healthagent keeps uploads 30 days in S3) — so no
  data bucket and no KMS key. Step counts use AWS-owned encryption at rest.
- **One FIFO group.** A few messages a week; strict ordering removes every race (two people completing a week at
  once, Save pressed while a correction is processing).
- **Results post when both are in**, in the channel (not a thread). A later correction edits that post and notes
  it in its thread; an undo that leaves the week incomplete turns the post into "waiting on …".
- **Reminders** Sunday 7 pm Central, then nudges Mon–Wed 7 pm only to whoever is still missing (config + schedule).
- **Who can enter for whom.** Either person can enter for either ("Ashley 80,123"); the reply says who entered it.
  Confirm/Cancel buttons work for the sender or the person it's for.
- **Google sign-in behind a switch** (`GoogleSignIn` template parameter, default "no") so the stack deploys before
  the Google OAuth client exists; flip it to "yes" in `infra/template.yaml` once the SSM values are in.
- **Dashboard is read-only.** Slack is the only input. Login = Google via Cognito, limited to PERSON emails.
- **Evals without a judge.** Exact checks only (intent, person, steps, week). Bedrock calls were blocked during the
  build (new-account verification). Once open, Claude 5.x was "not available for this account"; Haiku 4.5 and
  Nova 2 Lite both scored 25/25 on the text cases — Haiku 4.5 for both roles, Nova 2 Lite as fallback.
- **Spreadsheet import** uses the sheet's saved values (one cell was a formula `=77705+4000`) and recomputes
  everything else. Two 2026 rows (sheet dates Nov 15 and Nov 22 = weeks Nov 8–14 and Nov 15–21) have identical
  numbers for both people — imported as-is; fix with a Slack correction if it was a copy-paste slip.
- **Week threads** (Clayton, 2026-12-22: "posts a message to enter steps and replies to that thread are logged, even
  if they are logged weeks later"). The Sunday reminder is the thread's top message; nudges reply in it; the top
  message is edited to show who's in; the result is a thread reply also sent to the channel. In a thread, a total
  with no week is that week's; an explicit week in the message still wins. A dateless screenshot uses the thread's
  week. `/steps thread <date>` opens one for an older week (used for the missing Dec 6–12 / Dec 13–19 weeks).
- **Dashboard design review (2026-12-22).** Opens on the answer: a named scoreline ("Clayton 25 – 24 Ashley"),
  a one-line "how it works", the last result and the weeks still to enter (`open_weeks` on /api/me). Four
  headline stats per person, the rest under "More stats". Three charts instead of five (race, every week with a
  Score/Steps toggle, margins). Margins in goal-days. Green/violet like the spreadsheet. Weeks table fits a phone.
