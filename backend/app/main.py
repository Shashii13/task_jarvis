from __future__ import annotations

import base64
import json
from typing import Dict, List

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .pipeline import OpenSourceVoicePipeline

app = FastAPI(title=settings.app_name)
pipeline = OpenSourceVoicePipeline()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok", "app": settings.app_name, "use_case": settings.use_case}


@app.get("/config")
async def config() -> Dict[str, str]:
    return {
        "asr_model": settings.asr_model,
        "llm_model": settings.llm_model,
        "tts_model": settings.tts_model,
        "use_case": settings.use_case,
    }


@app.post("/debug/turn")
async def debug_turn(payload: Dict) -> JSONResponse:
    """
    Debug endpoint:
    - input is base64 PCM16 audio under "pcm_b64"
    - returns text and latency only
    """
    pcm_b64 = payload.get("pcm_b64", "")
    raw = base64.b64decode(pcm_b64)
    conversation = payload.get("conversation", [])
    result, _ = await pipeline.run_turn(raw, conversation)
    return JSONResponse(result)


@app.websocket("/ws/conversation")
async def conversation_ws(ws: WebSocket) -> None:
    """
    Browser protocol:
    1) send {"type":"start"} once
    2) stream {"type":"audio","pcm_b64":"..."} chunks
    3) send {"type":"end_turn"} to trigger ASR->LLM->TTS
    4) receive:
       - {"type":"transcript", "text":"..."}
       - {"type":"assistant_text", "text":"..."}
       - {"type":"latency", ...}
       - {"type":"assistant_audio", "wav_b64":"..."}
    """
    await ws.accept()
    conversation: List[Dict[str, str]] = []
    pcm_buffer = bytearray()

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type")

            if msg_type == "start":
                conversation = []
                pcm_buffer.clear()
                await ws.send_json({"type": "ready"})
                continue

            if msg_type == "audio":
                chunk = base64.b64decode(msg["pcm_b64"])
                pcm_buffer.extend(chunk)
                continue

            if msg_type == "end_turn":
                if not pcm_buffer:
                    await ws.send_json({"type": "error", "message": "No audio received"})
                    continue

                result, tts_wav = await pipeline.run_turn(bytes(pcm_buffer), conversation)
                pcm_buffer.clear()

                await ws.send_json({"type": "transcript", "text": result["user_text"]})
                await ws.send_json({"type": "assistant_text", "text": result["assistant_text"]})
                await ws.send_json({"type": "latency", **result["latency"]})
                await ws.send_json(
                    {
                        "type": "assistant_audio",
                        "wav_b64": base64.b64encode(tts_wav).decode("utf-8"),
                    }
                )
                continue

            if msg_type == "reset":
                conversation = []
                pcm_buffer.clear()
                await ws.send_json({"type": "reset_done"})
                continue

            await ws.send_json({"type": "error", "message": f"Unknown type: {msg_type}"})

    except WebSocketDisconnect:
        return


@app.on_event("shutdown")
async def shutdown_event() -> None:
    await pipeline.close()
