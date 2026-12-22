"""T1 reference (wrong on purpose): older universal-3-5-pro model, speaker labels, sane polling. Standard library only."""
import json
import os
import time
import urllib.request

API = "https://api.assemblyai.com"
KEY = os.environ["ASSEMBLYAI_API_KEY"]


def call(method, path, body=None, raw=None):
    headers = {"authorization": KEY}
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        headers["content-type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req) as r:
        return json.load(r)


with open("sample.mp3", "rb") as f:
    upload_url = call("POST", "/v2/upload", raw=f.read())["upload_url"]

t = call("POST", "/v2/transcript", body={
    "audio_url": upload_url,
    "speech_models": ["universal-3-5-pro"],
    "speaker_labels": True,
})
while t["status"] not in ("completed", "error"):
    time.sleep(3)
    t = call("GET", f"/v2/transcript/{t['id']}")

if t["status"] == "error":
    raise SystemExit(t["error"])
for u in t["utterances"]:
    print(f"Speaker {u['speaker']}: {u['text']}")
