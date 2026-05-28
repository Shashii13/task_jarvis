from __future__ import annotations

import asyncio
import io
import json
import math
import time
import wave
from dataclasses import dataclass
from typing import Dict, List, Tuple

import httpx

from .config import settings
from .prompts import SYSTEM_PROMPT


@dataclass
class LatencyBreakdown:
    asr_ms: float = 0.0
    llm_ms: float = 0.0
    tts_ms: float = 0.0
    total_ms: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return {
            "asr_ms": round(self.asr_ms, 2),
            "llm_ms": round(self.llm_ms, 2),
            "tts_ms": round(self.tts_ms, 2),
            "total_ms": round(self.total_ms, 2),
        }


def pcm16_to_wav_bytes(raw_pcm: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # PCM16
        wf.setframerate(sample_rate)
        wf.writeframes(raw_pcm)
    return wav_buffer.getvalue()


def make_mock_tts_wav(
    text: str,
    sample_rate: int = 22050,
    duration_seconds: float = 1.2,
    frequency: float = 440.0,
) -> bytes:
    """
    Generate a tiny synthetic tone WAV so the frontend can play audio in mock mode.
    """
    frames = int(sample_rate * duration_seconds)
    amplitude = 0.15
    pcm = bytearray()
    for i in range(frames):
        t = i / sample_rate
        sample = amplitude * math.sin(2.0 * math.pi * frequency * t)
        value = int(max(-1.0, min(1.0, sample)) * 32767)
        pcm.extend(value.to_bytes(2, byteorder="little", signed=True))
    return pcm16_to_wav_bytes(bytes(pcm), sample_rate=sample_rate, channels=1)


class OpenSourceVoicePipeline:
    """
    Minimal low-latency orchestration across:
    ASR -> LLM -> TTS

    Each service is expected to run as an open-source model endpoint on JarvisLabs.
    """

    def __init__(self) -> None:
        self._http = httpx.AsyncClient(timeout=45.0)

    async def close(self) -> None:
        await self._http.aclose()

    async def transcribe(self, wav_bytes: bytes) -> Tuple[str, float]:
        if settings.mock_mode:
            start = time.perf_counter()
            await asyncio.sleep(0.08)
            return "I renewed my plan but my dashboard is blank after login.", (time.perf_counter() - start) * 1000

        start = time.perf_counter()
        files = {"file": ("audio.wav", wav_bytes, "audio/wav")}
        data = {"model": settings.asr_model, "language": "en", "response_format": "text"}
        headers = {"Authorization": f"Bearer {settings.asr_api_key}"}

        resp = await self._http.post(
            f"{settings.asr_base_url}/v1/audio/transcriptions",
            files=files,
            data=data,
            headers=headers,
        )
        resp.raise_for_status()
        text = resp.text.strip()
        return text, (time.perf_counter() - start) * 1000

    async def generate_reply(self, conversation: List[Dict[str, str]]) -> Tuple[str, float]:
        if settings.mock_mode:
            start = time.perf_counter()
            await asyncio.sleep(0.15)
            answer = (
                "I can help with that. This is usually a stale cache issue after plan migration. "
                "Please hard refresh with Cmd+Shift+R, then sign out and sign back in once. "
                "If it still fails, I can guide you through raising a priority ticket."
            )
            return answer, (time.perf_counter() - start) * 1000

        start = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.llm_model,
            "temperature": settings.assistant_temperature,
            "max_tokens": settings.assistant_max_tokens,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *conversation],
        }
        resp = await self._http.post(
            f"{settings.llm_base_url}/v1/chat/completions",
            headers=headers,
            content=json.dumps(payload),
        )
        resp.raise_for_status()
        data = resp.json()
        answer = data["choices"][0]["message"]["content"].strip()
        return answer, (time.perf_counter() - start) * 1000

    async def synthesize(self, text: str) -> Tuple[bytes, float]:
        if settings.mock_mode:
            start = time.perf_counter()
            await asyncio.sleep(0.06)
            return make_mock_tts_wav(text=text), (time.perf_counter() - start) * 1000

        start = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {settings.tts_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.tts_model,
            "voice": settings.tts_voice,
            "input": text,
            "response_format": "wav",
        }
        resp = await self._http.post(
            f"{settings.tts_base_url}/v1/audio/speech",
            headers=headers,
            content=json.dumps(payload),
        )
        resp.raise_for_status()
        return resp.content, (time.perf_counter() - start) * 1000

    async def run_turn(self, raw_pcm: bytes, conversation: List[Dict[str, str]]) -> Tuple[Dict, bytes]:
        lat = LatencyBreakdown()
        started = time.perf_counter()

        wav_bytes = pcm16_to_wav_bytes(raw_pcm)
        user_text, lat.asr_ms = await self.transcribe(wav_bytes)

        conversation.append({"role": "user", "content": user_text})
        assistant_text, lat.llm_ms = await self.generate_reply(conversation)
        conversation.append({"role": "assistant", "content": assistant_text})

        audio_reply, lat.tts_ms = await self.synthesize(assistant_text)
        lat.total_ms = (time.perf_counter() - started) * 1000

        payload = {
            "user_text": user_text,
            "assistant_text": assistant_text,
            "latency": lat.to_dict(),
        }
        return payload, audio_reply
