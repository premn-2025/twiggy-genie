"""Voice: who may use it, what is refused, and what happens when Whisper is busy. No test calls Groq."""
import httpx
import pytest

from agent import voice
from tests.test_auth import sign_up

SPOKEN = {"segments": [{"text": " Get me a dosa.", "no_speech_prob": 0.01}]}


@pytest.fixture
def whisper(monkeypatch):
    """Answers for Whisper, one for each call, as (status, body). Records what was asked."""
    answers, asked = [], []

    async def fake(model, audio, extension, language, prompt):
        asked.append((model, len(audio), extension, language))
        status, body = answers.pop(0)
        if status is None:
            raise httpx.ConnectTimeout("slow")
        return httpx.Response(status, json=body)
    monkeypatch.setattr(voice, "ask_whisper", fake)
    return answers, asked


@pytest.fixture
def speak(http):
    user = sign_up(http, f"voice-{id(http)}@example.com")

    def send(audio=b"sound", kind="audio/webm;codecs=opus", speech="en", headers=None):
        return http.post(f"/api/voice?speech={speech}", content=audio, headers=(headers or user.headers) | {"Content-Type": kind})
    return send


def test_speech_becomes_text(speak, whisper):
    answers, asked = whisper
    answers += [(200, SPOKEN)] * 3
    assert speak().json() == {"text": "Get me a dosa."}
    speak(kind="audio/mp4", speech="hi")
    speak(kind="audio/ogg", speech="hinglish")
    assert asked == [("whisper-large-v3", 5, "webm", "en"), ("whisper-large-v3", 5, "m4a", "hi"), ("whisper-large-v3", 5, "ogg", "en")]


def test_needs_the_users_own_login(http, new_user, speak, whisper):
    assert http.post("/api/voice", content=b"x", headers={"Content-Type": "audio/webm"}).status_code == 401
    assert speak(headers=new_user().headers).json()["code"] == "WEB_LOGIN_REQUIRED"  # an assistant's token
    assert whisper[1] == []


def test_bad_uploads_never_reach_whisper(speak, whisper):
    assert speak(audio=b"x" * (voice.MAX_BYTES + 1)).status_code == 413
    assert speak(kind="application/json").status_code == 415
    assert speak(audio=b"").status_code == 422
    assert speak(speech="fr").status_code == 422
    assert whisper[1] == []


def test_silence_is_not_turned_into_words(speak, whisper):
    prompt = voice.SPEECH["en"][1]
    whisper[0].extend([(200, {"segments": [{"text": " Thank you.", "no_speech_prob": 0.9}]}), (200, {"segments": [{"text": " " + prompt, "no_speech_prob": 0.1}]}), (200, {"segments": []})])
    assert [speak().json()["text"] for _ in range(3)] == ["", "", ""]


def test_falls_back_and_then_says_so(speak, whisper, capsys):
    answers, asked = whisper
    answers += [(429, {}), (200, SPOKEN), (None, None), (500, {"secret": "detail"}), (400, {})]
    assert speak().json()["text"] == "Get me a dosa."
    assert asked[-1][0] == "whisper-large-v3-turbo"
    busy = speak()
    assert busy.status_code == 503 and busy.json()["code"] == "VOICE_BUSY"
    assert speak().json()["code"] == "BAD_AUDIO"
    log = capsys.readouterr().out
    assert "status 429" in log and "secret" not in log


def test_limits_for_each_user(http, speak, whisper, monkeypatch):
    whisper[0].extend([(200, SPOKEN)] * 10)
    monkeypatch.setattr(voice.minute_limit, "limit", 2)
    assert [speak().status_code for _ in range(3)] == [200, 200, 429]
    assert speak(headers=sign_up(http, f"other-{id(http)}@example.com").headers).status_code == 200
    voice.minute_limit.counts = {}
    monkeypatch.setattr(voice.day_limit, "limit", 1)
    assert "today" in speak().json()["message"]
