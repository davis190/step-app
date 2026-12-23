# Step Challenge

Clayton vs Ashley, one week at a time. Type your weekly total in Slack (or post a Fitbit *Week* screenshot); when
both are in, the bot posts the result. Stats live at https://steps.claytondavis.dev.

- **Slack:** `#step-challenge` (entries, results, reminders), `#step-ops` (alarms, budget). `/steps status |
  missing | week 2026-12-13 | help`. Buttons: Save / Cancel / Undo.
- **Weeks:** Fitbit weeks, Sunday–Saturday. Reminder Sunday evening for the week that just ended.
- **Scoring:** weekly steps ÷ daily goal (Clayton 12,000, Ashley 10,500); higher score wins the week.
- **Runtime:** AWS serverless in 444138913354 / us-east-1 — API Gateway, Lambda, SQS FIFO, DynamoDB, EventBridge
  Scheduler, Bedrock (Haiku), Cognito + CloudFront for the dashboard.
- **Deploy:** push to `main` → CodePipeline `stepchallenge` → stack `stepchallenge-prod`.

Developer guide: [`CLAUDE.md`](CLAUDE.md) · Decisions: [`docs/DECISIONS.md`](docs/DECISIONS.md)

## Bootstrap (one time)

All commands: `export AWS_PROFILE=444138913354_AWSAdministratorAccess AWS_REGION=us-east-1`.

1. **GitHub:** `davis190/step-app`; CodeConnections connection `davis190-gh` (AVAILABLE).
2. **Google sign-in** (Google Cloud console → OAuth client, Web): store
   `aws ssm put-parameter --name /stepchallenge/web/google_client_id --type SecureString --value <id>` and
   `--name /stepchallenge/google-oauth --type SecureString --value '{"client_secret":"<secret>"}'`.
   Then set `GoogleSignIn` default to `"yes"` in `infra/template.yaml` and push. (Until then the dashboard says
   sign-in isn't set up; everything else works.)
3. **Pipeline:**
   ```bash
   aws cloudformation deploy --stack-name stepchallenge-pipeline --template-file infra/pipeline.yaml \
     --capabilities CAPABILITY_IAM --parameter-overrides \
     ConnectionArn=arn:aws:codeconnections:us-east-1:444138913354:connection/f23f74d7-fb50-429e-9de5-791260a9ce07
   ```
   Its first run creates `stepchallenge-prod`.
4. **DNS:** CNAME `steps.claytondavis.dev` → stack output `SiteDistributionDomain`. In the Google OAuth client add
   origin `https://<WebAuthDomain>` and redirect `https://<WebAuthDomain>/oauth2/idpresponse`.
5. **Slack:** create the app from `slack/manifest.yaml` (REQUEST_URL = output `SlackRequestUrl`), install it, then
   SSM SecureStrings `/stepchallenge/slack/signing_secret`, `/stepchallenge/slack/bot_token`, and String
   `/stepchallenge/slack/team_id`. Create private `#step-challenge` and `#step-ops`, `/invite @step-challenge` in
   both (optionally pin IDs: `/stepchallenge/slack/channel/challenge`, `…/channel/ops`).
6. **People + history:**
   ```bash
   .venv/bin/python -m scripts.setup_people --key clayton --name Clayton --divisor 12000 --order 0 \
     --slack-user <U…> --email <google email>
   .venv/bin/python -m scripts.setup_people --key ashley --name Ashley --divisor 10500 --order 1 \
     --slack-user <U…> --email <google email>
   .venv/bin/python -m scripts.import_sheet "Step Challenge 2025.xlsx" --dry-run   # check
   .venv/bin/python -m scripts.import_sheet "Step Challenge 2025.xlsx"
   ```
7. **Models:** `python -m evals.run --suite matrix` before changing `config/models.yaml`. Add real Fitbit screenshots
   to `evals/private/` (with a `.yaml` sidecar) to test the reader.
