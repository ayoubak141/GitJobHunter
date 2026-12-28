# GitJobHunter

A GitHub Action that reads public job RSS feeds, keeps the listings that match your keywords and posts the new ones to Discord, Slack or Telegram.

- Runs on GitHub Actions in your own repo. No server, no account.
- Public RSS feeds only. No scraping.
- Include and exclude keyword filters.
- Remembers what it already sent, so you don't get duplicates.
- Outputs the new jobs as JSON for later steps in your workflow.

Generate a workflow file: https://ayoubak141.github.io/GitJobHunter/

<img src="docs/discord-message.png" alt="A GitJobHunter message in Discord listing new jobs with title, source, date and link" width="480">

## Quick start

1. In Discord, go to Server Settings > Integrations > Webhooks > New Webhook and copy the URL.
2. In any repo you own (a new private one is fine), go to Settings > Secrets and variables > Actions and add a secret named `DISCORD_WEBHOOK_URL`.
3. Add `.github/workflows/gitjobhunter.yml`:

```yaml
name: GitJobHunter
on:
  schedule:
    - cron: '0 8 * * *'   # daily at 08:00 UTC
  workflow_dispatch:
permissions:
  contents: write         # needed to save seen jobs
jobs:
  hunt:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: ayoubak141/GitJobHunter@v1
        with:
          discord-webhook: ${{ secrets.DISCORD_WEBHOOK_URL }}
          keywords: 'python, react, devops'
          exclude-keywords: 'senior, sr'
```

4. Open the Actions tab and run the GitJobHunter workflow once by hand.

The first run posts up to `max-jobs` listings and remembers the rest. After that you only get new jobs.

## Slack

Slack works instead of Discord or alongside it. Each run posts one message listing the new jobs (title, source and link).

1. In Slack, create an app at https://api.slack.com/apps, enable **Incoming Webhooks** and add one for the channel you want.
2. Store the webhook URL as a repository secret named `SLACK_WEBHOOK_URL` and pass it in:

```yaml
      - uses: ayoubak141/GitJobHunter@v1
        with:
          slack-webhook: ${{ secrets.SLACK_WEBHOOK_URL }}
          keywords: 'python, react, devops'
```

## Telegram

Telegram works instead of Discord or alongside it.

1. In Telegram, message `@BotFather`, run `/newbot` and copy the bot token.
2. Send any message to your new bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy the `chat.id` value.
3. Add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` as repository secrets and pass them in:

```yaml
      - uses: ayoubak141/GitJobHunter@v1
        with:
          telegram-bot-token: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          telegram-chat-id: ${{ secrets.TELEGRAM_CHAT_ID }}
          keywords: 'python, react, devops'
```

At least one output must be set. If both are set, each run posts to both.

## Inputs

| Input | Default | Description |
|---|---|---|
| `discord-webhook` | | Discord webhook URL. Pass it in from a secret. |
| `slack-webhook` | | Slack incoming webhook URL. Pass it in from a secret. Works alongside or instead of Discord. |
| `telegram-bot-token` | | Telegram bot token. Needs `telegram-chat-id`. |
| `telegram-chat-id` | | Telegram chat that receives the jobs. |
| `keywords` | all jobs | Comma-separated. The title must contain at least one. Whole words, case-insensitive: `go` matches "Go Developer" but not "Google". |
| `exclude-keywords` | | Comma-separated. Titles containing any of these are dropped, even if they match a keyword. |
| `max-jobs` | `25` | Most jobs posted per run. |
| `feeds-file` | built-in list | Path in your repo to a custom feeds JSON file. |
| `state-dir` | `.gitjobhunter` | Where seen jobs and feed health are stored in your repo. |
| `state-storage` | `commit` | `commit` saves `state-dir` with a commit to your repo. `cache` keeps it in the GitHub Actions cache instead. See [Keeping state in the Actions cache](#keeping-state-in-the-actions-cache). |
| `commit-state` | `true` | With `state-storage: commit`, commit `state-dir` back to your repo. Turn off only if you keep state another way. |
| `python-version` | `3.11` | Python version used to run the action. |

## Keeping state in the Actions cache

By default the seen jobs are committed to `state-dir` in your repo, which needs `permissions: contents: write` and adds a commit on each run that finds jobs. With `state-storage: cache` the action keeps `state-dir` in the GitHub Actions cache instead: it restores the newest saved state before the run and saves a new copy after it. No commits are made, so the workflow only needs read access and `actions/checkout` is optional (unless you use `feeds-file`).

```yaml
permissions:
  contents: read
jobs:
  hunt:
    runs-on: ubuntu-latest
    steps:
      - uses: ayoubak141/GitJobHunter@v1
        with:
          discord-webhook: ${{ secrets.DISCORD_WEBHOOK_URL }}
          keywords: 'python, react, devops'
          state-storage: cache
```

The trade-off: GitHub deletes caches that haven't been used for 7 days, and evicts old ones when a repo goes over its cache storage limit. If the workflow is paused or disabled for more than a week, the state is gone and the next run starts fresh, posting up to `max-jobs` listings again as on a first run. Each run saves under a new key (`gitjobhunter-<run id>-<attempt>`) and restores the newest one by the `gitjobhunter-` prefix, so old copies pile up until GitHub removes them. If you run several GitJobHunter workflows in one repo with different settings, use the default `commit` storage, since they would share the cached state.

## Outputs

| Output | Description |
|---|---|
| `new-jobs-count` | Number of jobs posted in this run. |
| `jobs-json` | Path to a JSON file with those jobs (`title`, `link`, `source_name`, `published`). |

Example, running an extra step when jobs were found:

```yaml
      - uses: ayoubak141/GitJobHunter@v1
        id: hunt
        with:
          discord-webhook: ${{ secrets.DISCORD_WEBHOOK_URL }}
      - if: steps.hunt.outputs.new-jobs-count != '0'
        run: jq -r '.[].title' "${{ steps.hunt.outputs.jobs-json }}"
```

## Feeds

Built in: We Work Remotely (All, Programming, DevOps and SysAdmin, Design), Hacker News Jobs, Hacker News "Who is hiring", Jobicy, Himalayas and Python.org Jobs. The list is in [config.json](config.json).

To use your own list, create a JSON file in your repo and pass its path as `feeds-file`. The generator can build this file for you.

```json
{
  "feeds": [
    { "name": "My Feed", "url": "https://example.com/jobs.rss", "source": "Example", "category": "custom", "params": null }
  ]
}
```

A feed that fails 5 runs in a row is paused, and one successful fetch turns it back on. This is tracked in `state-dir/feed_health.json`.

## How it works

1. Fetches all feeds in parallel, with retries.
2. Skips links it has already seen. These are stored in `state-dir/seen_jobs.json` and pruned after 30 days.
3. Applies your keyword filters.
4. Posts the new jobs to each configured output.
5. Commits the updated state to your repo (or saves it to the Actions cache with `state-storage: cache`). If any output fails, the state is not saved and those jobs are retried on the next run.

## Privacy

GitJobHunter collects no data. It runs inside your own repository's GitHub Actions, and your webhook and tokens stay in your repository secrets. Apart from installing its Python dependencies, it only makes requests to the public RSS feeds and to the outputs you configure. There is no server, analytics or tracking.

## Contributing

New feeds, new outputs (Slack, email) and fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [good first issues](https://github.com/ayoubak141/GitJobHunter/labels/good%20first%20issue).

## License

[MIT](LICENSE)
