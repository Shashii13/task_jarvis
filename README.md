# Real-Time Open-Source Voice Assistant (JarvisLabs)

This project implements a real-time conversational voice assistant using an open-source pipeline:

`Streaming ASR -> LLM -> TTS`

Use case implemented: **Customer Support HelpDesk for AcmeCloud** (account access, billing basics, plan changes, support ticket guidance).

---

## 1) Architecture

- **Frontend (`frontend/`)**: browser app that captures microphone audio and streams user turns.
- **Backend (`backend/`)**: FastAPI orchestration service.
- **Model endpoints (JarvisLabs GPUs)**:
  - ASR endpoint (OpenAI-compatible `/v1/audio/transcriptions`)
  - LLM endpoint (OpenAI-compatible `/v1/chat/completions`)
  - TTS endpoint (OpenAI-compatible `/v1/audio/speech`)

Backend turn flow:
1. Receive streamed audio chunks from browser (PCM16).
2. Run ASR on accumulated user turn.
3. Send transcript + grounded system prompt to LLM.
4. Send LLM response text to TTS.
5. Stream result back: transcript, reply text, and synthesized WAV audio.

---

## 2) Open-Source Model Choices

You can swap models as long as endpoints remain API-compatible.

Recommended baseline:
- **ASR**: `openai/whisper-large-v3` (self-hosted open-weight)
- **LLM**: `Qwen/Qwen2.5-7B-Instruct` (or Sarvam/Gemma/Qwen3.6/gpt-oss variant available to you)
- **TTS**: `hexgrad/Kokoro-82M` (or Coqui/Piper/Voxtral TTS equivalent)

The app is model-agnostic via `.env`.

---

## 3) Local Run

### Prerequisites
- Python 3.10+
- Running ASR, LLM, TTS inference endpoints (local or JarvisLabs), or use mock mode

### Setup

1. Copy env:

```bash
cp .env.example .env
```

2. For instant demo without GPUs, set:

```env
MOCK_MODE=true
```

For real inference, keep `MOCK_MODE=false` and fill endpoint URLs/model IDs in `.env`.

3. Start backend:

```bash
chmod +x run_backend.sh run_frontend.sh
./run_backend.sh
```

4. Start frontend:

```bash
./run_frontend.sh
```

5. Open: `http://localhost:5173`

### Mock one-turn smoke test

Run this before opening the browser to verify pipeline behavior:

```bash
cd backend
source .venv/bin/activate
PYTHONPATH=. python scripts/mock_turn_test.py
```

Expected output includes:
- `user_text: ...`
- `assistant_text: ...`
- `latency: {'asr_ms': ..., 'llm_ms': ..., 'tts_ms': ..., 'total_ms': ...}`
- `audio_bytes: <non-zero>`

---

## 4) JarvisLabs Deployment Plan

Provision GPU instances on JarvisLabs:

- **ASR GPU**: deploy a speech-to-text server exposing `/v1/audio/transcriptions`.
- **LLM GPU**: deploy vLLM/TGI exposing OpenAI chat endpoint.
- **TTS GPU**: deploy TTS server exposing `/v1/audio/speech`.
- **App node**: deploy this FastAPI + static frontend app (can be same VM as one model for demo).

Set these env vars in deployed app:

- `ASR_BASE_URL`, `ASR_MODEL`, `ASR_API_KEY`
- `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`
- `TTS_BASE_URL`, `TTS_MODEL`, `TTS_VOICE`, `TTS_API_KEY`

Then run backend with:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Serve frontend through any static server/reverse proxy.

---

## 5) Latency Measurement (submission requirement)

The backend returns stage-wise latency per turn:

- `asr_ms`
- `llm_ms`
- `tts_ms`
- `total_ms`

Collect at least 10 turns and report p50/p95.

Example table format for your final README submission:

| Metric | p50 (ms) | p95 (ms) |
|---|---:|---:|
| ASR |  |  |
| LLM |  |  |
| TTS |  |  |
| End-to-End |  |  |

### Latency optimization already applied
- Kept turns short and prompt concise.
- Low temperature and bounded max tokens for quicker decode.
- Audio sent in small chunks and processed immediately on turn end.
- Stage-by-stage timing instrumented for bottleneck tuning.

Additional improvements you can add:
- True streaming ASR partials (interim transcript UI)
- Streaming LLM tokens + incremental TTS
- Quantized models for faster first token
- Keep model servers warm with periodic health pings

---

## 6) Grounding & Topic Control

Grounding is enforced by a domain-specific system prompt in `backend/app/prompts.py`.
Assistant scope:
- account access issues
- billing and plans
- ticket status and escalation guidance

Out-of-scope queries are redirected back to support domain.

---

## 7) Demo Artifacts

- Sample transcript: `samples/demo_transcript.md`
- Fallback expected-response file: `samples/expected_response.txt`
- Add your own sample audio clip as `samples/sample_query.wav` for submission.

Suggested clip text:
> "I renewed my plan but my dashboard is blank after login. What should I do?"

---

## 8) Project Structure

```text
backend/
  app/
    config.py
    prompts.py
    pipeline.py
    main.py
  requirements.txt
frontend/
  index.html
  app.js
  styles.css
samples/
  demo_transcript.md
  expected_response.txt
.env.example
run_backend.sh
run_frontend.sh
```

---

## 9) Notes

- This repository is fully open-source model compatible.
- You only need to point the app at your JarvisLabs model endpoints.
- `MOCK_MODE=true` lets you demo end-to-end UX without any model server.
- For production, add auth, TLS, and stricter CORS before public exposure.
