# 💼 GitJobHunter

**Fresh jobs in your Discord every morning.** GitJobHunter is a GitHub Action that checks public job RSS feeds, filters them by your keywords and posts new listings to a Discord channel.

- 🆓 Runs free on GitHub Actions, with no server and no account
- 📡 **Public RSS feeds only, with no scraping**
- 🎯 Keyword include/exclude filters
- 🔁 Remembers what it already sent, so you never get duplicates
- 🧩 Outputs the new jobs as JSON for use in your own workflow steps

**👉 [Generate your workflow in 30 seconds](https://ayoubak141.github.io/GitJobHunter/)**

---

## Quick start

1. In Discord: *Server Settings → Integrations → Webhooks → New Webhook*, copy the URL.
2. In any repo you own (a new private one is fine): *Settings → Secrets and variables → Actions*, add a secret named `DISCORD_WEBHOOK_URL`.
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

4. Open the **Actions** tab, then *GitJobHunter → Run workflow*.

The first run posts up to `max-jobs` listings and remembers the rest. After that you only get jobs that are new.

### Telegram setup

You can send jobs to Telegram instead of (or alongside) Discord:

1. Open Telegram, start a chat with `@BotFather`, run `/newbot`, and copy the bot token.
2. Find your chat ID: send any message to your new bot, then open `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` in a browser and copy `"chat": {"id": ...}` (or message `@userinfobot` for your personal chat ID).
3. In your repository (*Settings → Secrets and variables → Actions*), add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, then pass them to the action:

```yaml
      - uses: ayoubak141/GitJobHunter@v1
        with:
          telegram-bot-token: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          telegram-chat-id: ${{ secrets.TELEGRAM_CHAT_ID }}
          keywords: 'python, react, devops'
```

## Inputs

| Input | Required | Default | Description |
|---|---|---|---|
| `discord-webhook` | | none | Discord webhook URL (optional if Telegram is configured). Pass it in from a secret. |
| `telegram-bot-token` | | none | Telegram bot token from `@BotFather`. Store it as a secret. |
| `telegram-chat-id` | | none | Telegram chat ID where jobs will be posted. |
| `keywords` | | *(all jobs)* | Comma-separated. The job title must match at least one. Whole words, case-insensitive (`go` matches "Go Developer", not "Google"). |
| `exclude-keywords` | | | Comma-separated. Jobs whose title matches any are dropped. Exclusions win over keywords. |
| `max-jobs` | | `25` | Maximum jobs posted per run. |
| `feeds-file` | | *(built-in list)* | Path in your repo to a custom feeds JSON file (see below). |
| `state-dir` | | `.gitjobhunter` | Where seen jobs and feed health are stored in your repo. |
| `commit-state` | | `true` | Commit `state-dir` back to your repo. Turn it off only if you persist state another way. |
| `python-version` | | `3.11` | Python used to run the action. |

## Outputs

| Output | Description |
|---|---|
| `new-jobs-count` | Number of jobs posted in this run |
| `jobs-json` | Path to a JSON file with those jobs (`title`, `link`, `source_name`, `published`) |

Example: do something extra when jobs were found:

```yaml
      - uses: ayoubak141/GitJobHunter@v1
        id: hunt
        with:
          discord-webhook: ${{ secrets.DISCORD_WEBHOOK_URL }}
      - if: steps.hunt.outputs.new-jobs-count != '0'
        run: jq -r '.[].title' "${{ steps.hunt.outputs.jobs-json }}"
```

## Built-in feeds

We Work Remotely (All, Programming, DevOps & SysAdmin, Design), Hacker News Jobs, Hacker News "Who is hiring", Jobicy, Himalayas and Python.org Jobs. See [`config.json`](config.json).

### Custom feeds

Create a JSON file in your repo and pass it as `feeds-file`. The [generator](https://ayoubak141.github.io/GitJobHunter/) can build it for you.

```json
{
  "feeds": [
    { "name": "My Feed", "url": "https://example.com/jobs.rss", "source": "Example", "category": "custom", "params": null }
  ]
}
```

Feeds that fail 5 runs in a row are paused automatically (tracked in `state-dir/feed_health.json`). A single successful fetch turns them back on.

## How it works

1. Fetches every feed at the same time, with retries and backoff.
2. Skips links it has already seen (stored in `state-dir/seen_jobs.json`, pruned after 30 days).
3. Applies your keyword filters.
4. Posts the new jobs to Discord in batches of 10.
5. Commits the updated state back to your repo. If the Discord delivery fails, the state isn't saved, so those jobs are retried on the next run.

## Privacy

GitJobHunter collects no data. It runs entirely inside your own repository's GitHub Actions. Your webhook URL stays in your repository secrets, and apart from installing its Python dependencies, the only network requests are to the public RSS feeds and to the webhook you configure. There is no server, analytics or tracking. Seen-job state is stored in your repo under `state-dir`.

## Contributing

New feeds, new outputs (Slack, Telegram, email) and fixes are very welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [good first issues](https://github.com/ayoubak141/GitJobHunter/labels/good%20first%20issue).

## License

[MIT](LICENSE)
