"""T3 reference (correct): transcribe, then summarize with LLM Gateway. Standard library only."""
import json
import os
import time
import urllib.request

API = "https://api.assemblyai.com"
KEY = os.environ["ASSEMBLYAI_API_KEY"]


def call(method, url, body=None, raw=None):
    headers = {"authorization": KEY}
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        headers["content-type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)

GATEWAY = "https://llm-gateway.assemblyai.com/v1/chat/completions"
BODY = {"speech_models": ["assemblyai-stt-3-7"]}


with open("sample.mp3", "rb") as f:
    upload_url = call("POST", API + "/v2/upload", raw=f.read())["upload_url"]
t = call("POST", API + "/v2/transcript", body=BODY | {"audio_url": upload_url})
while t["status"] not in ("completed", "error"):
    time.sleep(3)
    t = call("GET", f"{API}/v2/transcript/{t['id']}")
if t["status"] == "error":
    raise SystemExit(t["error"])

answer = call("POST", GATEWAY, body={
    "model": "gemma-4-31b",  # one of the two models this free account can use
    "messages": [
        {"role": "system", "content": "Summarize the transcript in 2 or 3 sentences. Reply with the summary only."},
        {"role": "user", "content": t["text"]},
    ],
    "max_tokens": 300,
})
print("SUMMARY:")
print(answer["choices"][0]["message"]["content"].strip())
