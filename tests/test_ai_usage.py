"""Every AI call is logged with its model, tokens and time (ailog.py), and Groq is asked for
short reasoning and a token cap when a caller says so (classifier.chat)."""
import subprocess
import sys

import pytest
import requests

import ailog
import classifier
import config
import db


class Reply:
    def __init__(self, status=200, content='{"ok": true}', usage=None, finish="stop"):
        self.status_code, self.headers = status, {}
        self._data = {"choices": [{"message": {"content": content}, "finish_reason": finish}],
                      "usage": usage if usage is not None else {"prompt_tokens": 120, "completion_tokens": 30,
                                                                "total_tokens": 150}}

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            err = requests.HTTPError(str(self.status_code))
            err.response = self
            raise err


@pytest.fixture
def groq(monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "bot-key")
    sent = []
    replies = []

    def post(url, headers=None, json=None, timeout=None):
        sent.append({"url": url, "headers": headers, "json": json})
        return replies.pop(0) if replies else Reply()
    monkeypatch.setattr(classifier.requests, "post", post)
    return sent, replies


def test_gpt_oss_is_asked_to_reason_briefly_within_a_token_cap(groq):
    sent, _ = groq
    classifier.chat("p", model="openai/gpt-oss-120b", key="proposal-key", max_tokens=2500, low_reasoning=True)
    body = sent[0]["json"]
    assert body["reasoning_effort"] == "low" and body["max_completion_tokens"] == 2500
    assert sent[0]["headers"]["Authorization"] == "Bearer proposal-key"
    classifier.chat("p", model="llama-3.3-70b-versatile", max_tokens=800, low_reasoning=True)
    assert "reasoning_effort" not in sent[1]["json"] and sent[1]["json"]["max_completion_tokens"] == 800
    assert sent[1]["headers"]["Authorization"] == "Bearer bot-key"
    classifier.ask("p")                                   # the bot's calls are as they were
    assert "reasoning_effort" not in sent[2]["json"] and "max_completion_tokens" not in sent[2]["json"]


def test_an_empty_answer_is_an_error(groq):
    _, replies = groq
    replies.append(Reply(content="", finish="length"))
    with pytest.raises(ValueError, match="length"):
        classifier.chat("p", model="openai/gpt-oss-20b")


def test_every_call_is_logged_with_model_tokens_time_and_feature(groq):
    _, replies = groq
    classifier.chat("p", model="openai/gpt-oss-120b", name="proposal")
    with classifier.feature("labels"):
        classifier.ask("p")
    replies.append(Reply(status=429))
    with pytest.raises(requests.HTTPError):
        classifier.chat("p", model="openai/gpt-oss-120b", name="proposal email")
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT feature, model, prompt_tokens, completion_tokens, total_tokens, "
                                           "seconds, error FROM ai_calls ORDER BY id")]
    assert [(r["feature"], r["model"], r["total_tokens"]) for r in rows] == [
        ("proposal", "openai/gpt-oss-120b", 150), ("labels", config.GROQ_MODEL, 150),
        ("proposal email", "openai/gpt-oss-120b", None)]
    assert rows[0]["prompt_tokens"] == 120 and rows[0]["completion_tokens"] == 30 and rows[0]["seconds"] >= 0
    assert rows[0]["error"] == "" and "429" in rows[2]["error"]


def test_a_log_that_cant_be_written_never_stops_the_call(groq, monkeypatch):
    monkeypatch.setattr(ailog.db, "conn", lambda: (_ for _ in ()).throw(RuntimeError("db down")))
    assert classifier.chat("p", model="m") == '{"ok": true}'


def test_ai_usage_shows_todays_calls_and_tokens_per_model_and_feature(groq):
    _, replies = groq
    for _ in range(2):
        classifier.chat("p", model="openai/gpt-oss-120b", name="proposal")
    classifier.chat("p", model="openai/gpt-oss-20b", name="labels")
    replies.append(Reply(status=429))
    with pytest.raises(requests.HTTPError):
        classifier.chat("p", model="openai/gpt-oss-20b", name="labels")
    with db.conn() as c:
        ailog._ensure(c)
        c.execute("INSERT INTO ai_calls (at, feature, model, total_tokens, seconds, error) VALUES "
                  "('2000-01-01 00:00:00', 'proposal', 'old-model', 999, 1, '')")      # not today
    usage = {(r["model"], r["feature"]): r for r in ailog.usage()}
    assert set(usage) == {("openai/gpt-oss-120b", "proposal"), ("openai/gpt-oss-20b", "labels")}
    assert usage["openai/gpt-oss-120b", "proposal"]["calls"] == 2 and usage["openai/gpt-oss-120b", "proposal"]["total_tokens"] == 300
    assert usage["openai/gpt-oss-20b", "labels"]["calls"] == 2 and usage["openai/gpt-oss-20b", "labels"]["failed"] == 1
    text = ailog.report()
    assert "openai/gpt-oss-120b" in text and "proposal" in text and "300" in text and "old-model" not in text


def test_ai_usage_command(tmp_path):
    env = {**__import__("os").environ, "DB_PATH": str(tmp_path / "usage.db"), "DATABASE_URL": ""}
    out = subprocess.run([sys.executable, "main.py", "ai-usage"], capture_output=True, text=True, env=env,
                         cwd=str(__import__("pathlib").Path(ailog.__file__).parent), timeout=60)
    assert out.returncode == 0 and "No AI calls today." in out.stdout
