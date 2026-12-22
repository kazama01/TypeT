# Responses PR review

The Responses API is the automatic code reviewer for TypeT. No manual review comment is needed.
The workflow starts once it is on main. It runs on open, reopen and new pushes to
same-repository PRs targeting main, including drafts. Forks and Dependabot are excluded.

### Request another review

Post `/review high` as a standalone top-level PR comment to run all selected stages
with high reasoning. Use low, medium, high or xhigh. A trailing word `reasoning`
is optional. Plain `/review` uses the configured defaults. Each new command can
spend credits even on the same commit. Editing a comment does not trigger a run.
Only users with write access can request a review. Use a new comment for each request.

### Adaptive routing

| Change | Models |
| --- | --- |
| High risk, including desktop actions, capture, microphone, memory, routing and workflows | Astra plans, Sol and Terra review in parallel, Astra verifies |
| At least 8 files, 400 changed lines or a truncated sample | Same four stages |
| At most 2 files and 60 changed lines | Terra |
| Other changes | Sol and Terra in parallel |

Higher rows take precedence. Sol checks logic and regressions. Terra checks repository
rules, integration and tests. Astra receives short patch excerpts for planning and
the full sample with worker findings for verification. Automatic runs use low for
planning, medium for the paired Terra pass and the configured effort elsewhere.
All findings stay inline with local verification steps. The API does not run the desktop app.

Set the GitHub Actions secret `OPENAI_API_KEY` to a project key with Responses API access. Never commit the key. Configure these
Actions repository variables as needed.

| Variable | Default | Options |
| --- | --- | --- |
| RESPONSES_REVIEW_MODEL | adaptive | adaptive or a single model from orchestration.cjs |
| RESPONSES_REVIEW_EFFORT | medium | low, medium, high, xhigh |
| RESPONSES_REVIEW_DISABLED | false | true pauses this reviewer |

The trusted base workflow reads .github/review/rules.md, fetches patch data from GitHub and
sends selected files to OpenAI with storage disabled. It never runs PR code.
The separate test job runs PR tests with read-only permissions and no API key.

Each review samples up to 90,000 characters of supported patches, up to 16,000 per file,
and up to 30,000 bytes of additional source context from changed files. Binary changes and missing patches
are skipped. Each review call allows 20,000 output tokens including reasoning.
Planning allows 2,500 tokens or 8,000 with an explicit effort override. Review comments
report sampled coverage and estimated standard API cost. Check the rate table in
orchestration.cjs against [API pricing](https://openai.com/api/pricing/) when changing models.
The estimate is not a spending cap. OpenAI can charge other available balances
once free credits run out. Check the linked organization's billing settings before enabling paid billing.

The draft check recognizes unresolved root comments from native Codex and marked
GitHub Actions comments. Only a maintainer resolves conversations and marks a PR ready.
Run `node --test .github/review/*.test.cjs` from the repository root for offline tests.
