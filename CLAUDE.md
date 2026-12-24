# stepchallenge — Developer Guide

Weekly step challenge between Clayton and Ashley (replaces the "Step Challenge" spreadsheet). Slack bot for input
and results, web dashboard for stats. AWS account `444138913354`, us-east-1; Slack: its own app ("Step Challenge").
Decisions: `docs/DECISIONS.md`. Sister projects (keep patterns aligned): `/Users/clayton/Personal/cholesterol-app`
(healthagent) — SAM + CodePipeline, Python 3.13, SSM secrets, DynamoDB + in-memory twin, Cognito/Google dashboard.

## Rules of the game (domain/scoring.py)
- Week = a Fitbit week, Sunday–Saturday, keyed by its Saturday (WEEK#<saturday>) and shown as "Dec 13–19".
  Season = calendar year of that Saturday.
- The spreadsheet's dates are the Sunday AFTER each week (it began Monday–Sunday and the dates were never
  shifted): sheet date − 1 day = the week's Saturday. `scripts/import_sheet.py` does this.
- Score = weekly steps ÷ daily goal ("divisor": Clayton 12,000, Ashley 10,500; frozen per season in SEASON#<year>).
- Higher score wins; equal scores = tie (no winner). Exact arithmetic (Fraction).
- Margin = (own score − other's) × own divisor. (The sheet's Clayton column used 12,500 — a bug, not copied.)
- Week threads: each week can have one thread in the challenge channel (the Sunday reminder opens it,
  `/steps thread <date>` opens one for any past week). A reply there counts for that week, however late; its top
  message shows who's in, and the result is posted in it (also sent to the channel). WEEKTHREAD#/THREAD# rows.
- Only weekly totals are entered. Late entries are normal: no week given → the latest week that has ended
  (on Sunday — reminder day — that's yesterday's; a Saturday-night entry counts for that day's week). A date in a
  message can be any day of the week ("week of 12/13", "week ending 12/19").

## Layout
- `src/stepchallenge/`
  - `domain/` — no I/O except ledger: `weeks.py` (week math, resolving "latest / N weeks ago / a date"),
    `scoring.py`, `ledger.py` (WEEK/SEASON/HIST rows, idempotent ops, revision checks, undo), `stats.py` (every
    dashboard number + Slack highlights; pure)
  - `parse.py` — bare numbers parsed by code; else the `parser` model; screenshots → `reader` model →
    `interpret()` (code sums daily values, checks dates)
  - `llm.py` — Bedrock Converse with one forced tool call (structured output); fallback model on transient errors
  - `handlers/` — `slack_ingress` (verify + queue), `worker` (messages, buttons, slash, reminders), `web_api`
    (read-only dashboard API), `web_auth` (Cognito pre-sign-up), `cognito_google` + `site_deployer` (custom
    resources, copied from healthagent), `ops_notifier`
  - `people.py` (PERSON rows), `state.py` (event claims, proposals), `messages.py` (all Slack text), `usage.py`
- `web/` — React + Vite + TS dashboard (Season, Weeks, All time). Charts are hand-rolled SVG following the dataviz
  rules: person color by registration order (never by rank) — Clayton green, Ashley violet (the spreadsheet's
  colors; reference-palette slots 6/7, validated as a pair), crosshair tooltips, table view on every chart, dashed
  labelled reference lines, light + dark. Margins on the dashboard are in goal-days (score gap; 1.00 = one day of
  your goal); Slack keeps steps.
- `infra/` — `template.yaml` (app), `pipeline.yaml` (CI/CD), `buildspec.yml`
- `scripts/` — `setup_people.py`, `import_sheet.py`, `dev_api.py` (local dashboard data); `slack/manifest.yaml`
- `evals/` — `run.py` + `cases/text.yaml`; screenshot cases in git-ignored `evals/private/`

## Workflow
- Setup: `uv venv -p 3.13 --python-preference only-managed .venv && uv pip install -p .venv -e '.[dev]'`
- Check: `.venv/bin/ruff check src tests evals scripts && .venv/bin/pytest -q && (cd web && npm run build)`
- Dashboard locally: `.venv/bin/python -m scripts.dev_api "Step Challenge 2025.xlsx"` and
  `(cd web && VITE_API_TARGET=http://127.0.0.1:8787 VITE_DEV_FAKE_AUTH=1 npm run dev)`
- Deploy: push to `main` on `davis190/step-app` → CodePipeline `stepchallenge` → stack `stepchallenge-prod`.
  Never `sam deploy` by hand.
- Git remote uses the `github.com-davis190` SSH alias (the default `github.com` key is a work account).
- AWS CLI: `AWS_PROFILE=444138913354_AWSAdministratorAccess AWS_REGION=us-east-1` (zsh won't word-split a
  `$P` of flags — use env vars).

## Rules
- The model never does arithmetic, picks the week, or decides whether to save: code does. It reports what a
  message/screenshot says, as a forced tool call; `parse.from_model` / `parse.interpret` validate everything.
- Screenshots always need a Save button. Typed totals save at once with Undo — unless they replace a different
  total or look unusual (< 10k or > 250k), then Save/Cancel.
- Every write: an op id from the Slack event/button (redelivery = no-op), revision-checked, HIST row for undo.
- All work runs in ONE SQS FIFO message group — no races between entries, confirmations and result posts.
- Model IDs only in `config/models.yaml`; prices in `config/model_prices.yaml` (never guessed). Run evals before
  changing models or prompts: `AWS_PROFILE=… python -m evals.run [--suite matrix]`.
- Slack IDs, tokens, emails: SSM `/stepchallenge/…` and PERSON rows — never in code, config, git or logs. Logs
  carry ids, intent, model, tokens, durations — no message text, no screenshots (never stored).
- Idle cost near zero: no always-on compute, no KMS keys, no VPC.

## App Hub (https://hub.claytondavis.dev)
Registered as `stepchallenge`. Vendored clients (copy from `davis190/app-hub` `clients/`, keep in sync):
`apphub_usage.py` (model calls → LLM usage; `event()` → Activity: `slack_message`, `slash_command`, `steps_logged`),
`apphub_signin.py` (Cognito pre-token-generation trigger: `login` / `session`; never blocks a sign-in),
`apphub_feedback.py` + `feedback_log.py` (bugs & ideas), `web/src/components/FeedbackLink.tsx`. The bus ARN is read
from SSM `/apphub/usage_bus` (App Hub's StackSet creates it) — no account ids in this repo. Names and counts only.

## Bugs & ideas (App Hub feedback)
When asked "any bugs to fix?", "what's on the list?" or similar: read this app's open items from DynamoDB
`apphub-feedback` in this app's own AWS account (us-east-1). Items: `pk` = `stepchallenge`, `sk` = id (`FB-XXXXXX`),
`text`, `status` (open | done | wontfix | snoozed), `source`, `context` (Slack thread messages, page), `files` (keys in
`s3://apphub-feedback-<account>/stepchallenge/<id>/`). They come from "@step-challenge log this bug …" (or "… log a
feature …"; in a DM no @ needed) in Slack — the whole thread when in one, else the message, with files — the web
footer's "Report a problem or idea", and App Hub. Bugs and ideas aren't split: decide when fixing. Snoozed items
are hidden on purpose until their `snoozed_until` date; list only `open`.
- List open: `aws dynamodb query --table-name apphub-feedback --key-condition-expression "pk = :a" --filter-expression "#s = :o" --expression-attribute-names '{"#s":"status"}' --expression-attribute-values '{":a":{"S":"stepchallenge"},":o":{"S":"open"}}'`
- Files: `aws s3 cp s3://apphub-feedback-<account>/stepchallenge/<id>/ . --recursive`
- After the fix is pushed: `aws dynamodb update-item --table-name apphub-feedback --key '{"pk":{"S":"stepchallenge"},"sk":{"S":"FB-XXXXXX"}}' --update-expression "SET #s = :d, note = :n, updated_at = :t" --expression-attribute-names '{"#s":"status"}' --expression-attribute-values '{":d":{"S":"done"},":n":{"S":"<commit sha>: <what changed>"},":t":{"S":"<ISO time>"}}'`
  (`wontfix` + a note for ones you decide against). Everyone's list, across apps: https://hub.claytondavis.dev/feedback
  (Use the AWS profile from Workflow above.)
