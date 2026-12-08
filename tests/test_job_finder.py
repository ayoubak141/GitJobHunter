import pytest
import json
import tempfile
import os
from unittest.mock import patch, mock_open, MagicMock
from datetime import datetime, timedelta
import asyncio
import aiohttp

# Import the functions we want to test
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from job_finder import (
    Config, load_config, load_seen_jobs, save_seen_jobs,
    sanitize_text, health_check, cleanup_old_jobs,
    fetch_feed_async, send_discord_notification,
    send_telegram_notification, send_notifications,
    parse_keywords, matches_keywords, write_action_outputs,
    send_email_notification, send_slack_notification,
)


class TestConfig:
    """Test configuration class"""

    def test_config_defaults(self):
        """Test that default config values are set correctly"""
        assert Config.CONFIG_FILE == "config.json"
        assert Config.SEEN_JOBS_FILE == "seen_jobs.json"
        assert Config.MAX_JOBS_PER_RUN == 50
        assert Config.REQUEST_TIMEOUT == 30
        assert Config.MAX_RETRIES == 3


class TestUtilityFunctions:
    """Test utility functions"""

    def test_sanitize_text_normal(self):
        """Test text sanitization with normal text"""
        result = sanitize_text("Software Engineer")
        assert result == "Software Engineer"

    def test_sanitize_text_html(self):
        """Test text sanitization with HTML entities"""
        result = sanitize_text("Software &amp; Hardware Engineer")
        assert result == "Software Hardware Engineer"

    def test_sanitize_text_dangerous_chars(self):
        """Test text sanitization with dangerous characters"""
        result = sanitize_text("Test <script>alert('xss')</script> Job")
        assert result == "Test scriptalert('xss')/script Job"

    def test_sanitize_text_empty(self):
        """Test text sanitization with empty input"""
        result = sanitize_text("")
        assert result == "N/A"

    def test_sanitize_text_none(self):
        """Test text sanitization with None input"""
        result = sanitize_text(None)
        assert result == "N/A"

    def test_sanitize_text_long(self):
        """Test text sanitization with long text"""
        long_text = "A" * 600
        result = sanitize_text(long_text)
        assert len(result) == 500


class TestHealthCheck:
    """Test health check functionality"""

    @patch.dict(os.environ, {'DISCORD_WEBHOOK_URL': 'https://discord.com/webhook'})
    @patch('os.path.exists')
    def test_health_check_success(self, mock_exists):
        """Test health check with all requirements met"""
        mock_exists.return_value = True
        Config.DISCORD_WEBHOOK_URL = 'https://discord.com/webhook'

        issues = health_check()
        assert len(issues) == 0

    @patch.dict(os.environ, {}, clear=True)
    @patch('os.path.exists')
    def test_health_check_missing_webhook(self, mock_exists):
        """Test health check with missing webhook URL"""
        mock_exists.return_value = True
        Config.DISCORD_WEBHOOK_URL = None

        issues = health_check()
        assert "No output configured. Set DISCORD_WEBHOOK_URL, SLACK_WEBHOOK_URL or both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID." in issues

    @patch.dict(os.environ, {'DISCORD_WEBHOOK_URL': 'https://discord.com/webhook'})
    @patch('os.path.exists')
    def test_health_check_missing_config(self, mock_exists):
        """Test health check with missing config file"""
        mock_exists.return_value = False
        Config.DISCORD_WEBHOOK_URL = 'https://discord.com/webhook'

        issues = health_check()
        assert any("Config file" in issue for issue in issues)


class TestDataManagement:
    """Test data loading and saving functions"""

    def test_load_config_success(self):
        """Test successful config loading"""
        mock_config = {
            "feeds": [
                {
                    "name": "Test Feed",
                    "url": "https://example.com/feed.rss",
                    "source": "Test Source"
                }
            ]
        }

        with patch("builtins.open", mock_open(read_data=json.dumps(mock_config))):
            result = load_config()
            assert len(result) == 1
            assert result[0]["name"] == "Test Feed"

    def test_load_config_file_not_found(self):
        """Test config loading with missing file"""
        with patch("builtins.open", side_effect=FileNotFoundError()):
            result = load_config()
            assert result == []

    def test_load_config_invalid_json(self):
        """Test config loading with invalid JSON"""
        with patch("builtins.open", mock_open(read_data="invalid json")):
            result = load_config()
            assert result == []

    def test_load_seen_jobs_success(self):
        """Test successful seen jobs loading"""
        current_time = datetime.now()
        recent_time = current_time - timedelta(days=5)  # Use recent dates

        mock_data = {
            "https://example.com/job1": recent_time.isoformat(),
            "https://example.com/job2": current_time.isoformat()
        }

        with patch("builtins.open", mock_open(read_data=json.dumps(mock_data))):
            result = load_seen_jobs()
            assert len(result) == 2
            assert "https://example.com/job1" in result

    def test_load_seen_jobs_legacy_format(self):
        """Test seen jobs loading with legacy list format"""
        mock_data = ["https://example.com/job1", "https://example.com/job2"]

        with patch("builtins.open", mock_open(read_data=json.dumps(mock_data))):
            result = load_seen_jobs()
            assert len(result) == 2
            assert "https://example.com/job1" in result

    def test_cleanup_old_jobs(self):
        """Test cleanup of old job entries"""
        current_time = datetime.now()
        old_time = current_time - timedelta(days=35)
        recent_time = current_time - timedelta(days=10)

        seen_jobs = {
            "https://example.com/old": old_time.isoformat(),
            "https://example.com/recent": recent_time.isoformat(),
            "https://example.com/current": current_time.isoformat()
        }

        result = cleanup_old_jobs(seen_jobs, max_age_days=30)
        assert len(result) == 2
        assert "https://example.com/old" not in result
        assert "https://example.com/recent" in result
        assert "https://example.com/current" in result


class TestAsyncFunctions:
    """Test async functions"""

    @pytest.mark.asyncio
    async def test_fetch_feed_async_success(self):
        """Test successful async feed fetching"""
        mock_response = MagicMock()
        mock_response.status = 200

        # Create a proper coroutine for text() method
        async def mock_text():
            return """<?xml version="1.0"?>
        <rss version="2.0">
            <channel>
                <item>
                    <title>Test Job</title>
                    <link>https://example.com/job1</link>
                </item>
            </channel>
        </rss>"""

        mock_response.text = mock_text

        # Create proper async context manager
        class MockAsyncContextManager:
            async def __aenter__(self):
                return mock_response

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                pass

        mock_session = MagicMock()
        mock_session.get.return_value = MockAsyncContextManager()

        feed_config = {
            "name": "Test Feed",
            "url": "https://example.com/feed.rss",
            "params": None
        }

        # Mock feed health data
        feed_health = {
            "Test Feed": {
                "enabled": True,
                "consecutive_failures": 0,
                "total_attempts": 0,
                "total_successes": 0,
                "last_success": None,
                "last_failure": None,
                "last_status_code": None,
                "disabled": False
            }
        }

        result = await fetch_feed_async(mock_session, feed_config, feed_health)
        assert result is not None
        assert len(result.entries) == 1
        assert result.entries[0].title == "Test Job"

    @pytest.mark.asyncio
    async def test_fetch_feed_async_timeout(self):
        """Test async feed fetching with timeout"""
        mock_session = MagicMock()
        mock_session.get.side_effect = asyncio.TimeoutError()

        feed_config = {
            "name": "Test Feed",
            "url": "https://example.com/feed.rss",
            "params": None
        }

        # Mock feed health data
        feed_health = {
            "Test Feed": {
                "enabled": True,
                "consecutive_failures": 0,
                "total_attempts": 0,
                "total_successes": 0,
                "last_success": None,
                "last_failure": None,
                "last_status_code": None,
                "disabled": False
            }
        }

        result = await fetch_feed_async(mock_session, feed_config, feed_health)
        assert result is None


class TestDiscordNotification:
    """Test Discord notification functionality"""

    @patch('requests.post')
    def test_send_discord_notification_success(self, mock_post):
        """Test successful Discord notification"""
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        Config.DISCORD_WEBHOOK_URL = "https://discord.com/webhook"

        new_jobs = [
            {
                "title": "Test Job",
                "link": "https://example.com/job1",
                "source_name": "Test Source",
                "published": "2023-01-01"
            }
        ]

        send_discord_notification(new_jobs)
        assert mock_post.called

    def test_send_discord_notification_no_webhook(self):
        """Test Discord notification with no webhook URL"""
        Config.DISCORD_WEBHOOK_URL = None

        new_jobs = [
            {
                "title": "Test Job",
                "link": "https://example.com/job1",
                "source_name": "Test Source",
                "published": "2023-01-01"
            }
        ]

        # Should not raise an exception
        send_discord_notification(new_jobs)


class TestKeywordFilter:
    """Test keyword include/exclude filtering"""

    def test_parse_keywords(self):
        assert parse_keywords("Python, React ,,go\nRust") == ["python", "react", "go", "rust"]
        assert parse_keywords("") == []
        assert parse_keywords(None) == []

    def test_no_filters_matches_everything(self):
        assert matches_keywords("Senior Java Engineer", [], [])

    def test_include_requires_a_match(self):
        assert matches_keywords("Senior Python Developer", ["python", "go"], [])
        assert not matches_keywords("Senior Java Developer", ["python", "go"], [])

    def test_whole_term_matching(self):
        assert matches_keywords("Go Developer", ["go"], [])
        assert not matches_keywords("Google Ads Manager", ["go"], [])
        assert matches_keywords("C++ Engineer", ["c++"], [])

    def test_case_insensitive(self):
        assert matches_keywords("PYTHON dev", ["python"], [])

    def test_exclude_wins_over_include(self):
        assert not matches_keywords("Senior Python Developer", ["python"], ["senior"])
        assert not matches_keywords("Sales Manager", [], ["sales"])


class TestActionOutputs:
    """Test GitHub Actions outputs"""

    def test_writes_outputs_and_json(self, tmp_path):
        jobs_file = tmp_path / "out" / "jobs.json"
        gh_output = tmp_path / "gh_output"
        jobs = [{"title": "Dev", "link": "https://x.y/1"}]
        with patch.object(Config, "JOBS_OUTPUT_FILE", str(jobs_file)), \
                patch.dict(os.environ, {"GITHUB_OUTPUT": str(gh_output)}):
            write_action_outputs(jobs)
        assert json.loads(jobs_file.read_text()) == jobs
        out = gh_output.read_text()
        assert "new-jobs-count=1" in out
        assert f"jobs-json={jobs_file}" in out

    def test_no_github_output_env_is_safe(self, tmp_path):
        with patch.object(Config, "JOBS_OUTPUT_FILE", ""), \
                patch.dict(os.environ, {}, clear=True):
            write_action_outputs([])  # must not raise


class TestDeliveryResult:
    """send_discord_notification reports whether delivery succeeded"""

    @patch("job_finder.requests.post")
    def test_returns_true_on_success(self, mock_post):
        mock_post.return_value.raise_for_status.return_value = None
        with patch.object(Config, "DISCORD_WEBHOOK_URL", "https://discord.test/webhook"):
            assert send_discord_notification([{"title": "Dev", "link": "https://x.y/1"}]) is True

    @patch("job_finder.requests.post")
    def test_returns_false_on_http_error(self, mock_post):
        import requests as _requests
        mock_post.side_effect = _requests.exceptions.ConnectionError("down")
        with patch.object(Config, "DISCORD_WEBHOOK_URL", "https://discord.test/webhook"):
            assert send_discord_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False

    def test_returns_false_without_webhook(self):
        with patch.object(Config, "DISCORD_WEBHOOK_URL", None):
            assert send_discord_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False


class TestTelegramNotification:
    """Test Telegram notification functionality"""

    @patch("job_finder.requests.post")
    def test_send_telegram_notification_success(self, mock_post):
        mock_post.return_value.raise_for_status.return_value = None
        jobs = [
            {
                "title": "Python Developer",
                "link": "https://example.com/job1",
                "source_name": "Test Source",
                "published": "2026-12-05",
            }
        ]
        with patch.object(Config, "TELEGRAM_BOT_TOKEN", "123:TEST_TOKEN"), \
                patch.object(Config, "TELEGRAM_CHAT_ID", "987654321"):
            assert send_telegram_notification(jobs) is True

        assert mock_post.call_count == 1
        called_url = mock_post.call_args[0][0]
        payload = mock_post.call_args[1]["json"]
        assert called_url == "https://api.telegram.org/bot123:TEST_TOKEN/sendMessage"
        assert payload["chat_id"] == "987654321"
        assert payload["parse_mode"] == "HTML"
        assert "Python Developer" in payload["text"]

    @patch("job_finder.requests.post")
    def test_send_telegram_escapes_html_titles(self, mock_post):
        mock_post.return_value.raise_for_status.return_value = None
        jobs = [
            {
                "title": "C++ <Senior> & Lead",
                "link": "https://example.com/job?a=1&b=2",
                "source_name": "R&D <Jobs>",
            }
        ]
        with patch.object(Config, "TELEGRAM_BOT_TOKEN", "123:TEST_TOKEN"), \
                patch.object(Config, "TELEGRAM_CHAT_ID", "987654321"):
            assert send_telegram_notification(jobs) is True

        text = mock_post.call_args[1]["json"]["text"]
        assert "C++ &lt;Senior&gt; &amp; Lead" in text
        assert "R&amp;D &lt;Jobs&gt;" in text
        assert "https://example.com/job?a=1&amp;b=2" in text

    @patch("job_finder.time.sleep")
    @patch("job_finder.requests.post")
    def test_send_telegram_splits_long_messages(self, mock_post, mock_sleep):
        mock_post.return_value.raise_for_status.return_value = None
        jobs = [
            {
                "title": f"Senior Distributed Systems Engineer Role #{i} " + ("X" * 120),
                "link": f"https://example.com/jobs/{i}",
                "source_name": "RemoteBoard",
            }
            for i in range(40)
        ]
        with patch.object(Config, "TELEGRAM_BOT_TOKEN", "123:TEST_TOKEN"), \
                patch.object(Config, "TELEGRAM_CHAT_ID", "987654321"), \
                patch.object(Config, "MAX_JOBS_PER_RUN", 50):
            assert send_telegram_notification(jobs) is True

        assert mock_post.call_count > 1
        for call in mock_post.call_args_list:
            assert len(call[1]["json"]["text"]) <= 4096

    @patch("job_finder.requests.post")
    def test_send_telegram_returns_false_on_http_error(self, mock_post):
        import requests as _requests
        mock_post.side_effect = _requests.exceptions.ConnectionError("down")
        with patch.object(Config, "TELEGRAM_BOT_TOKEN", "123:TEST_TOKEN"), \
                patch.object(Config, "TELEGRAM_CHAT_ID", "987654321"):
            assert send_telegram_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False

    @patch("job_finder.requests.post")
    def test_send_telegram_returns_false_when_unconfigured(self, mock_post):
        with patch.object(Config, "TELEGRAM_BOT_TOKEN", None), \
                patch.object(Config, "TELEGRAM_CHAT_ID", None):
            assert send_telegram_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False
        assert not mock_post.called


class TestMultiOutputDelivery:
    """Seen jobs are only saved when every configured output succeeds"""

    @patch("job_finder.send_telegram_notification", return_value=False)
    @patch("job_finder.send_discord_notification", return_value=True)
    def test_fails_if_one_configured_output_fails(self, mock_discord, mock_telegram):
        with patch.object(Config, "DISCORD_WEBHOOK_URL", "https://discord.test/webhook"), \
                patch.object(Config, "TELEGRAM_BOT_TOKEN", "123:TOKEN"), \
                patch.object(Config, "TELEGRAM_CHAT_ID", "999"):
            assert send_notifications([{"title": "Dev", "link": "https://x.y/1"}]) is False

    @patch("job_finder.send_telegram_notification", return_value=True)
    @patch("job_finder.send_discord_notification", return_value=True)
    def test_succeeds_when_all_configured_outputs_succeed(self, mock_discord, mock_telegram):
        with patch.object(Config, "DISCORD_WEBHOOK_URL", "https://discord.test/webhook"), \
                patch.object(Config, "TELEGRAM_BOT_TOKEN", "123:TOKEN"), \
                patch.object(Config, "TELEGRAM_CHAT_ID", "999"):
            assert send_notifications([{"title": "Dev", "link": "https://x.y/1"}]) is True

    @patch("job_finder.send_telegram_notification", return_value=True)
    @patch("job_finder.send_discord_notification")
    def test_telegram_only_output(self, mock_discord, mock_telegram):
        with patch.object(Config, "DISCORD_WEBHOOK_URL", None), \
                patch.object(Config, "TELEGRAM_BOT_TOKEN", "123:TOKEN"), \
                patch.object(Config, "TELEGRAM_CHAT_ID", "999"):
            assert send_notifications([{"title": "Dev", "link": "https://x.y/1"}]) is True
        assert not mock_discord.called


class TestEmailNotification:
    """SMTP email digest"""

    EMAIL_CONFIG = {
        "SMTP_HOST": "smtp.test",
        "SMTP_PORT": 587,
        "SMTP_USERNAME": "bot@test",
        "SMTP_PASSWORD": "app-password",
        "EMAIL_TO": "me@test",
        "EMAIL_FROM": "bot@test",
    }

    def _patch_config(self, **overrides):
        values = {**self.EMAIL_CONFIG, **overrides}
        patches = [patch.object(Config, k, v) for k, v in values.items()]
        return patches

    @patch("job_finder.smtplib.SMTP")
    def test_sends_one_email_with_text_and_html(self, mock_smtp):
        server = mock_smtp.return_value.__enter__.return_value
        jobs = [
            {"title": "Dev & Ops", "link": "https://x.y/1", "source_name": "A"},
            {"title": "Backend", "link": "https://x.y/2", "source_name": "B"},
        ]
        patches = self._patch_config()
        for p in patches:
            p.start()
        try:
            assert send_email_notification(jobs) is True
        finally:
            for p in patches:
                p.stop()

        mock_smtp.assert_called_once_with("smtp.test", 587, timeout=Config.REQUEST_TIMEOUT)
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("bot@test", "app-password")
        assert server.send_message.call_count == 1
        msg = server.send_message.call_args[0][0]
        assert msg["To"] == "me@test"
        assert msg["From"] == "bot@test"
        assert msg.is_multipart()
        types = [part.get_content_type() for part in msg.iter_parts()]
        assert types == ["text/plain", "text/html"]
        html_part = msg.get_body(preferencelist=("html",)).get_content()
        assert "Dev &amp; Ops" in html_part
        assert "https://x.y/2" in html_part

    @patch("job_finder.smtplib.SMTP")
    def test_skips_login_without_username(self, mock_smtp):
        server = mock_smtp.return_value.__enter__.return_value
        patches = self._patch_config(SMTP_USERNAME=None)
        for p in patches:
            p.start()
        try:
            assert send_email_notification([{"title": "Dev", "link": "https://x.y/1"}]) is True
        finally:
            for p in patches:
                p.stop()
        assert not server.login.called
        assert server.send_message.called

    @patch("job_finder.smtplib.SMTP")
    def test_returns_false_on_smtp_error(self, mock_smtp):
        import smtplib as _smtplib
        mock_smtp.side_effect = _smtplib.SMTPException("auth failed")
        patches = self._patch_config()
        for p in patches:
            p.start()
        try:
            assert send_email_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False
        finally:
            for p in patches:
                p.stop()

    @patch("job_finder.smtplib.SMTP")
    def test_returns_false_when_unconfigured(self, mock_smtp):
        patches = self._patch_config(SMTP_HOST=None)
        for p in patches:
            p.start()
        try:
            assert send_email_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False
        finally:
            for p in patches:
                p.stop()
        assert not mock_smtp.called

    @patch("job_finder.smtplib.SMTP")
    def test_send_notifications_skips_email_without_sender(self, mock_smtp):
        patches = self._patch_config(EMAIL_FROM=None, DISCORD_WEBHOOK_URL=None, TELEGRAM_BOT_TOKEN=None)
        for p in patches:
            p.start()
        try:
            send_notifications([{"title": "Dev", "link": "https://x.y/1"}])
        finally:
            for p in patches:
                p.stop()
        assert not mock_smtp.called
class TestSlackNotification:
    """Slack incoming webhook output"""

    @patch("job_finder.requests.post")
    def test_posts_one_message_with_title_source_and_link(self, mock_post):
        mock_post.return_value.raise_for_status.return_value = None
        jobs = [
            {"title": "Dev <Senior>", "source": "Remote & Co", "link": "https://x.y/1"},
            {"title": "Ops", "source": "Other", "link": "https://x.y/2"},
        ]
        with patch.object(Config, "SLACK_WEBHOOK_URL", "https://hooks.slack.test/abc"):
            assert send_slack_notification(jobs) is True
        assert mock_post.call_count == 1
        args, kwargs = mock_post.call_args
        assert args[0] == "https://hooks.slack.test/abc"
        text = kwargs["json"]["text"]
        assert "<https://x.y/1|Dev &lt;Senior&gt;> — Remote &amp; Co" in text
        assert "<https://x.y/2|Ops> — Other" in text

    @patch("job_finder.requests.post")
    def test_returns_false_on_http_error(self, mock_post):
        import requests as _requests
        mock_post.side_effect = _requests.exceptions.ConnectionError("down")
        with patch.object(Config, "SLACK_WEBHOOK_URL", "https://hooks.slack.test/abc"):
            assert send_slack_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False

    @patch("job_finder.requests.post")
    def test_returns_false_when_unconfigured(self, mock_post):
        with patch.object(Config, "SLACK_WEBHOOK_URL", None):
            assert send_slack_notification([{"title": "Dev", "link": "https://x.y/1"}]) is False
        assert not mock_post.called

    @patch("job_finder.send_slack_notification", return_value=True)
    @patch("job_finder.send_discord_notification")
    def test_slack_only_output_needs_no_discord(self, mock_discord, mock_slack):
        with patch.object(Config, "DISCORD_WEBHOOK_URL", None), \
                patch.object(Config, "TELEGRAM_BOT_TOKEN", None), \
                patch.object(Config, "TELEGRAM_CHAT_ID", None), \
                patch.object(Config, "SLACK_WEBHOOK_URL", "https://hooks.slack.test/abc"):
            assert send_notifications([{"title": "Dev", "link": "https://x.y/1"}]) is True
        assert not mock_discord.called

    @patch("job_finder.send_slack_notification", return_value=False)
    @patch("job_finder.send_discord_notification", return_value=True)
    def test_fails_if_slack_fails_with_discord(self, mock_discord, mock_slack):
        with patch.object(Config, "DISCORD_WEBHOOK_URL", "https://discord.test/webhook"), \
                patch.object(Config, "SLACK_WEBHOOK_URL", "https://hooks.slack.test/abc"):
            assert send_notifications([{"title": "Dev", "link": "https://x.y/1"}]) is False

    def test_health_check_accepts_slack_only(self):
        with patch.object(Config, "DISCORD_WEBHOOK_URL", None), \
                patch.object(Config, "TELEGRAM_BOT_TOKEN", None), \
                patch.object(Config, "TELEGRAM_CHAT_ID", None), \
                patch.object(Config, "SLACK_WEBHOOK_URL", "https://hooks.slack.test/abc"), \
                patch("os.path.exists", return_value=True):
            assert not [i for i in health_check() if "No output configured" in i]


if __name__ == "__main__":
    pytest.main([__file__])
