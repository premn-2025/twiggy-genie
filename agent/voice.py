"""POST /api/voice: turns a short recording into text with Whisper on Groq.

It only returns words. They go into the message box, where the user can edit them before sending.
The audio is held in memory for this one request. It is never written to disk, the database or the log.
"""
import os

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api import auth
from api.auth import web_token
from api.errors import ServiceError

router = APIRouter(prefix="/api/voice")
minute_limit = auth.RateLimit(5)  # for each user
day_limit = auth.RateLimit(30, seconds=86400, message="You have used voice as often as you can today. Please type instead.")  # for each user

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
MODELS = ["whisper-large-v3", "whisper-large-v3-turbo"]  # the first is better at Hindi. Each has its own free limit
MAX_BYTES = 2_000_000  # a minute of speech is about 0.3 MB, or 1 MB on an iPhone
# What browsers record: Chrome, Edge and Brave use webm, Firefox ogg or webm, Safari mp4.
FILE_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/wav": "wav"}
# (language, prompt). The prompt is an example of the spelling we want. In a test with Hindi speech, "en" with a Roman-letter
# prompt was the only setting that wrote Hinglish in Roman letters.
SPEECH = {
    "en": ("en", "Masala dosa, paneer tikka, chicken biryani under ₹300, no peanuts."),
    "hi": ("hi", "मुझे पनीर टिक्का चाहिए, 300 के अंदर, मूंगफली से एलर्जी है।"),
    "hinglish": ("en", "Mujhe kuch teekha chahiye, 300 ke andar. Paneer tikka ya biryani mangao, peanuts mat dena."),
}


class Heard(BaseModel):
    text: str


async def read_audio(request: Request) -> bytes:
    """Read the upload piece by piece, so a huge one is refused before it fills the memory."""
    audio = bytearray()
    async for piece in request.stream():
        audio += piece
        if len(audio) > MAX_BYTES:
            raise ServiceError("TOO_LARGE", "That recording is too long. Keep it under a minute.", 413)
    return bytes(audio)


async def ask_whisper(model: str, audio: bytes, extension: str, language: str, prompt: str) -> httpx.Response:
    async with httpx.AsyncClient(timeout=httpx.Timeout(25, connect=5)) as http:
        return await http.post(URL, headers={"Authorization": f"Bearer {os.environ.get('GROQ_API_KEY', '').strip()}"},
                               files={"file": (f"speech.{extension}", audio)},
                               data={"model": model, "language": language, "prompt": prompt, "temperature": "0", "response_format": "verbose_json"})


def words_in(answer: dict, prompt: str) -> str:
    """The spoken words. In silence Whisper makes some up, or repeats the prompt, so those parts are dropped."""
    text = " ".join(part["text"].strip() for part in answer.get("segments", []) if part.get("no_speech_prob", 0) < 0.6).strip()
    return "" if text in prompt else text[:1000]


@router.post("")
async def transcribe(request: Request, speech: str = "en", token=Depends(web_token)) -> Heard:
    if speech not in SPEECH:
        raise ServiceError("BAD_LANGUAGE", f"speech must be one of: {', '.join(SPEECH)}.", 422)
    extension = FILE_TYPES.get(request.headers.get("content-type", "").partition(";")[0].strip().lower())
    if extension is None:
        raise ServiceError("NOT_AUDIO", "This browser records in a format we can't read. Please type instead.", 415)
    minute_limit.hit(str(token.user_id))
    day_limit.hit(str(token.user_id))
    audio = await read_audio(request)
    if not audio:
        raise ServiceError("NO_AUDIO", "The recording was empty. Please try again.", 422)
    language, prompt = SPEECH[speech]
    for model in MODELS:
        try:
            answer = await ask_whisper(model, audio, extension, language, prompt)
        except httpx.HTTPError as error:
            print(f"voice: {model}: {type(error).__name__}", flush=True)
            continue
        if answer.status_code == 200:
            return Heard(text=words_in(answer.json(), prompt))
        print(f"voice: {model}: status {answer.status_code}", flush=True)
        if answer.status_code == 400:
            raise ServiceError("BAD_AUDIO", "We couldn't read that recording. Please try again, or type instead.", 422)
    raise ServiceError("VOICE_BUSY", "Voice is busy or out of its free quota right now. Please type instead.", 503)
