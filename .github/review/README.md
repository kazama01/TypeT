# Type T pull request reviews

Post `/review high` in the PR conversation as a standalone comment. A maintainer with write access can request a review of a same-repository PR targeting `main`, including a draft. Editing a comment does not start another run.

| Command | What happens |
| --- | --- |
| `/review high` | Review every eligible changed line on the first run. Subsequent runs check edits and directly related files. |
| `/review high full` | Run a fresh full review even on the same commit. This can spend the full cost again. |
| `/review` | Use the configured default effort. Append `full` to force a new pass. |

Explicit effort levels are `low`, `medium`, `high` and `xhigh`. An optional `reasoning` can follow the level. An explicit level applies to every stage.

## One review for the whole diff

1. The trusted workflow on `main` reads GitHub's PR file list and unified patches. Each changed line gets a stable number within this run, including removed lines. The check compares the number of parsed anchors with GitHub's changed-line count.
2. The reviewer packs patches into batches of up to 90,000 characters of labeled source. Large files continue in later batches. Small modified files can also supply up to 30,000 bytes of supplemental source across the run. Batches run two at a time with up to four simultaneous API calls.
3. For a large or sensitive PR, Astra plans once. Sol checks logic and Terra checks rules and tests in each batch. Both provide interface notes. Astra checks the combined findings and cross-file interactions in one final pass. This pass uses source around the findings, declarations, interface notes and open review threads. A single batch goes to verification in full.
4. The workflow checks the base and head before starting, between waves and before publication. It publishes one GitHub review, with deduplicated inline findings, verification steps, coverage and estimated cost. An incomplete file list, missing or truncated eligible patch, failed API call, invalid anchor or changed revision prevents publication. Earlier completed API requests may still incur charges.

Coverage counts the changed lines sent for review. It cannot guarantee detection of every defect. There is no six-finding limit. API context, output and GitHub publication limits still apply. The models do not execute the Windows app.

### Follow-up coverage

The posted review includes a hidden receipt containing hashes of paths and patches. Reuse requires a completed review by GitHub Actions on this PR with the same base revision, model, effort configuration and rules. Older sampled reviews cannot be reused.

A change brings its directly referenced modules and consumers in the PR diff back into scope. Matching uses file names, module references and import statements. It can miss dynamic or transitive dependencies. Use `/review high full` after broad refactors. A removed entry from the previous diff also triggers a full pass. An unchanged follow-up reports reuse with zero model calls. Existing unresolved threads still apply.

### Coverage and cost

Supported inputs include Python, C#, JavaScript, YAML, shell, PowerShell, JSON, TOML, Markdown, `.gitignore` and `requirements.txt`. Unsupported and metadata-only files are counted separately and their paths appear in the workflow log. Dependency folders such as `vendor` and `.venv` are excluded. A supported file with changed lines and no available text patch stops the run.

| Adaptive route | Models |
| --- | --- |
| Sensitive paths, multiple batches, at least 8 files or at least 400 changed lines | Astra plan, parallel Sol and Terra per batch, Astra verification |
| At most 2 files and 60 changed lines, unless sensitive | Terra |
| Other changes | Sol and Terra in parallel |

A single-model override reviews each batch with that model. It also consolidates multi-batch results with the same model. With adaptive routing, seven batches require 16 calls. The first full pass can cost more than a sampled review. Output budgets are 20,000 tokens per reviewer, 32,000 for multi-batch verification, and 2,500 for planning or 8,000 with an explicit effort. Estimated prices come from [the local rate table](orchestration.cjs). Estimates are not spending caps.

### Operations

Set Actions secret `OPENAI_API_KEY` to a project key with Responses API access. The workflow loads scripts and rules from the trusted base only. It sends PR text to OpenAI with storage disabled and never executes PR code. Run `node --test .github/review/*.test.cjs` locally for offline tests. The separate PR test job uses read-only permissions and no API key.

| Actions variable | Default | Options |
| --- | --- | --- |
| RESPONSES_REVIEW_MODEL | adaptive | adaptive or a single model in orchestration.cjs |
| RESPONSES_REVIEW_EFFORT | medium | low, medium, high, xhigh |
| RESPONSES_REVIEW_DISABLED | false | true pauses the reviewer |

Automatic reviews run when a same-repository PR targeting `main` opens, reopens or receives new commits. The workflow skips forks and events triggered by Dependabot. Automatic reviews use the configured effort and can incur API charges.

GitHub [blocks `pull_request_target` by default on public repositories](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target). In Type T, the [Type T review triggers policy](https://github.com/kazama01/TypeT/settings/actions/rules/39327) allows `pull_request_target` and `issue_comment` specifically for `.github/workflows/responses-review.yml`. If automatic reviews fail before any jobs start, check this policy under **Settings → Actions → Policies**. Keep both events enabled so maintainers can also use `/review`.

The draft check recognizes unresolved root comments from native Codex and marked GitHub Actions comments. Only a maintainer resolves conversations and marks a PR ready.
