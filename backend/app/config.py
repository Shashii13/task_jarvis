from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "jarvis-voice-assistant"
    use_case: str = "customer_support"
    mock_mode: bool = False

    # ASR endpoint (OpenAI-compatible transcription API recommended)
    asr_base_url: str = "http://localhost:8001"
    asr_model: str = "openai/whisper-large-v3"
    asr_api_key: str = "local"

    # LLM endpoint (OpenAI-compatible chat API, e.g., vLLM/TGI gateway on JarvisLabs)
    llm_base_url: str = "http://localhost:8002"
    llm_model: str = "Qwen/Qwen2.5-7B-Instruct"
    llm_api_key: str = "local"

    # TTS endpoint (OpenAI-compatible speech API or custom endpoint)
    tts_base_url: str = "http://localhost:8003"
    tts_model: str = "hexgrad/Kokoro-82M"
    tts_voice: str = "alloy"
    tts_api_key: str = "local"

    # Runtime tuning
    asr_chunk_seconds: float = 1.0
    max_user_turn_seconds: int = 14
    assistant_max_tokens: int = 220
    assistant_temperature: float = 0.2


settings = Settings()
