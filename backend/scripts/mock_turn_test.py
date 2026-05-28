import asyncio

from app.pipeline import OpenSourceVoicePipeline


async def main() -> None:
    # 1 second of silence PCM16 @16kHz
    raw_pcm = bytes(16000 * 2)
    convo = []

    pipeline = OpenSourceVoicePipeline()
    try:
        result, audio = await pipeline.run_turn(raw_pcm, convo)
    finally:
        await pipeline.close()

    print("user_text:", result["user_text"])
    print("assistant_text:", result["assistant_text"])
    print("latency:", result["latency"])
    print("audio_bytes:", len(audio))


if __name__ == "__main__":
    asyncio.run(main())
