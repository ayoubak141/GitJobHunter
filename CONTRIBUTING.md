# Contributing to GitJobHunter

Thanks for helping! Small PRs are the easiest to review.

## Setup

```bash
git clone https://github.com/ayoubak141/GitJobHunter.git
cd GitJobHunter
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python -m pytest
```

Run it locally without Discord:

```bash
KEYWORDS="python" SEEN_JOBS_FILE=/tmp/seen.json FEED_HEALTH_FILE=/tmp/health.json python job_finder.py
```

## Adding a feed

1. Check that the feed is a **public RSS/Atom feed** that the site offers for automated readers. Don't add scraped HTML pages.
2. Make sure it returns real job items: `curl -sL <url> | grep -c '<item'`
3. Add it to `config.json` with `name`, `url`, `source` and `category`.
4. Open a PR with the feed and a short note about who it's useful for.

## Adding an output (Slack, email, ...)

- Add a sender function next to `send_discord_notification` and `send_telegram_notification` in `job_finder.py` that returns `True` on success.
- Add optional inputs in `action.yml`, pass them in as env vars, and register the output in `send_notifications()`.
- Add tests in `tests/test_job_finder.py`, mocking the HTTP call.

## Pull requests

- Keep `python -m pytest` green. CI also runs the action itself as a smoke test.
- Describe what you changed and how you tested it.
