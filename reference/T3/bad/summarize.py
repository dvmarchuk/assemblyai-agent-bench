"""T3 reference (wrong on purpose): uses the deprecated summarization param, not LLM Gateway. Standard library only."""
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

BODY = {"speech_models": ["universal-2"], "summarization": True, "summary_model": "informative", "summary_type": "paragraph"}


with open("sample.mp3", "rb") as f:
    upload_url = call("POST", API + "/v2/upload", raw=f.read())["upload_url"]
t = call("POST", API + "/v2/transcript", body=BODY | {"audio_url": upload_url})
while t["status"] not in ("completed", "error"):
    time.sleep(3)
    t = call("GET", f"{API}/v2/transcript/{t['id']}")
if t["status"] == "error":
    raise SystemExit(t["error"])

print("SUMMARY:")
print(t.get("summary") or "")
