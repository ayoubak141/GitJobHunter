# GitJobHunter v1: Tonight's Plan

**Goal:** ship GitJobHunter as a reusable GitHub Action, published to the Marketplace, plus a static page that generates the workflow YAML. Measurable adoption (repos using it, stars, outside contributors) is the evidence for the Claude for OSS "apply anyway" route.

**Not in tonight's scope:** the `api/` backend, the dashboard, accounts, AI CV matching, and outputs other than Discord.

---

## Current state (checked 2026-12-04)

| Branch | Contents | Decision |
|---|---|---|
| `main` | Only README and LICENSE | Becomes the release branch |
| `solution-with-github-action` | `job_finder.py` (671 lines), `feed_health_manager.py`, tests, `config.json` (13 feeds), daily workflow | **Core of the action** |
| `web-app/frontend` | React 19, Vite and Tailwind; Config and Feeds screens; design system | Reuse the styling and the Config and Feeds screens for the generator |
| `web-app/api` | Hono, Prisma and Postgres on Workers | **Skip** (needs a database, and Prisma on Workers is broken) |

### Feed check (HTTP status codes)
| Status | Feed | Action |
|---|---|---|
| 200 | We Work Remotely: All | keep |
| 200 | We Work Remotely: Programming | keep |
| 200 | Remotive | keep |
| 200 | Hacker News Jobs (hnrss) | keep |
| 200 | HN Who Is Hiring (hnrss) | keep |
| 200 | Eluta.ca | keep (check that the content is valid RSS) |
| 302 | JobServe UK | follow the redirect; keep if the target works |
| 410 | RemoteOK | find the new feed URL or drop it |
| 404 | Indeed | drop |
| 404 | HaulixDaily | drop |
| 403 | Monster | drop |
| 403 | Craigslist | drop |
| 403 | Upwork | drop |

Note: 403 here may be from a user-agent block. Recheck from inside a GitHub runner before the final decision.

---

## Phase 0: Set up the repo (30 min)
- [ ] Merge `solution-with-github-action` into `main`, or rebuild `main` from it
- [ ] Remove `job_finder.log`, `seen_jobs.json` and `feed_health.json` from git and add them to `.gitignore`
- [ ] Update `config.json` to keep only the working feeds from the table above
- [ ] Make sure the tests pass locally: `pytest`

## Phase 1: Make it a reusable action (2 hours)
- [ ] Add `action.yml` at the repo root (composite action):
  - Steps: set up Python 3.11, pip install with a cache, run `job_finder.py`
  - Inputs:
    | Input | Required | Default | Notes |
    |---|---|---|---|
    | `discord-webhook` | yes | none | passed through from a secret |
    | `max-jobs` | no | `25` | maps to `MAX_JOBS_PER_RUN` |
    | `keywords` | no | empty | comma list; job titles must match at least one |
    | `exclude-keywords` | no | empty | comma list; titles matching any are dropped |
    | `feeds-file` | no | the action's own `config.json` | path to the user's own feed config |
    | `state-file` | no | `.gitjobhunter/seen_jobs.json` | stored in the user's repo |
  - Outputs: `new-jobs-count`, `jobs-json` (path to a JSON file of new jobs, for use by later workflow steps)
- [ ] Update `job_finder.py`:
  - Read the inputs from env vars (`INPUT_*` or explicit `env:`)
  - Add the keyword include/exclude filter (case-insensitive, matching on the title)
  - Write the outputs to `$GITHUB_OUTPUT`
  - Resolve file paths against the user's workspace, not the action's folder
- [ ] Remember sent jobs: the action commits `state-file` back to the user's repo. Leave the commit step to the user's workflow (`git-auto-commit-action`) or build it into the action. **Decide: built in (simpler for users).**
- [ ] Add tests for the keyword filter and the outputs

## Phase 2: Test it on a real repo (45 min)
- [ ] Create a public test repo `gitjobhunter-demo` that uses `ayoubak141/GitJobHunter@main`
- [ ] Run it manually (`workflow_dispatch`), check that the Discord message arrives and the state file gets committed
- [ ] Run it a second time and check that no duplicates are sent
- [ ] Split the repo's own workflow: tests run on PRs and pushes, nothing runs on a schedule in the action repo

## Phase 3: YAML generator page (1.5 hours)
- [ ] Copy `web-app/frontend` to `/site` on `main`, and remove the API calls, the Dashboard, Jobs and Status screens
- [ ] One page with:
  - Feed checkboxes (from `config.json`)
  - Keywords and exclude-keywords fields, a max-jobs number and a schedule picker (daily or every 6 hours)
  - A live preview of `.github/workflows/jobs.yml` with a copy button
  - A 3-step guide: create the Discord webhook, add it as the `DISCORD_WEBHOOK_URL` secret, commit the file
- [ ] The generated YAML must include `permissions: contents: write`
- [ ] Deploy to GitHub Pages through a workflow (`actions/deploy-pages`)

## Phase 4: Release (45 min)
- [ ] Rewrite the README:
  - One-line pitch + "public RSS feeds only, no scraping"
  - A 10-line usage YAML at the top
  - An inputs and outputs table, a link to the generator, a screenshot of a Discord message
  - A "Add a feed" guide for contributors
- [ ] Add `CONTRIBUTING.md` and issue templates (new feed, bug)
- [ ] Set `branding` (icon and color) in `action.yml`, which the Marketplace requires
- [ ] Tag `v1.0.0` and move the `v1` tag; publish the release to the Marketplace
- [ ] Open 5 or more `good first issue` tickets: Slack output, Telegram output, email output, new feeds, Actions cache state

## Phase 5: Launch (tomorrow)
- [ ] Post on r/remotejs, r/cscareerquestions (if the rules allow it), Dev.to, and Moroccan developer communities
- [ ] Submit to awesome-actions lists
- [ ] Track weekly: Marketplace usage, the search `"uses: ayoubak141/GitJobHunter"`, stars, outside PRs

---

## Risks
- **Feeds break or get blocked from GitHub's servers:** the feed health tracker already disables a feed after 5 failures; document how to override it.
- **Users forget `contents: write`:** the generator includes it, and the action fails with a clear error message.
- **Committing to user repos is noisy:** later, offer state via the Actions cache as an option.

## Success numbers for the OSS application (3–6 months)
- 200 or more public repos using the action
- 10 or more outside contributors with merged PRs
- Mention a few of the feeds that outside contributors added
