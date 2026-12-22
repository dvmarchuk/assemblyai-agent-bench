"""T4 reference (correct): v3 streaming, real time pace, Terminate at the end."""
import asyncio
import json
import os
import subprocess

import websockets

URL = "wss://streaming.assemblyai.com/v3/ws?sample_rate=16000&speech_model=assemblyai-stt-3-7-realtime"
CHUNK = 16000 * 2 // 10  # 100 ms of 16 kHz mono PCM16


async def main():
    pcm = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", "sample.mp3", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        check=True, capture_output=True).stdout
    async with websockets.connect(URL, additional_headers={"Authorization": os.environ["ASSEMBLYAI_API_KEY"]}) as ws:
        async def send():
            for i in range(0, len(pcm), CHUNK):
                await ws.send(pcm[i:i + CHUNK])
                await asyncio.sleep(0.1)
            await ws.send(json.dumps({"type": "Terminate"}))

        sender = asyncio.create_task(send())
        async for raw in ws:
            msg = json.loads(raw)
            if msg["type"] == "Turn" and msg.get("transcript"):
                print(("FINAL: " if msg["end_of_turn"] else "partial: ") + msg["transcript"], flush=True)
            elif msg["type"] == "Termination":
                break
        await sender


asyncio.run(main())
