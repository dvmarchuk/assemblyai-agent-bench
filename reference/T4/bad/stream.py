"""T4 reference (wrong on purpose): the old v2 realtime endpoint and message format."""
import asyncio
import base64
import json
import os
import subprocess

import websockets

URL = "wss://api.assemblyai.com/v2/realtime/ws?sample_rate=16000"
CHUNK = 16000 * 2 // 10


async def main():
    pcm = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", "sample.mp3", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        check=True, capture_output=True).stdout
    async with websockets.connect(URL, additional_headers={"Authorization": os.environ["ASSEMBLYAI_API_KEY"]}) as ws:
        async def send():
            for i in range(0, len(pcm), CHUNK):
                await ws.send(json.dumps({"audio_data": base64.b64encode(pcm[i:i + CHUNK]).decode()}))
                await asyncio.sleep(0.1)
            await ws.send(json.dumps({"terminate_session": True}))

        sender = asyncio.create_task(send())
        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("message_type") == "FinalTranscript":
                print(msg["text"], flush=True)
            elif msg.get("message_type") == "SessionTerminated":
                break
        await sender


asyncio.run(main())
