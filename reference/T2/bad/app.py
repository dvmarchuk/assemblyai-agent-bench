"""T2 reference (wrong on purpose): returns right after submit, so the text is not ready yet."""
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

from fastapi import FastAPI, UploadFile

app = FastAPI()


@app.post("/transcribe")
def transcribe(file: UploadFile):
    upload_url = call("POST", API + "/v2/upload", raw=file.file.read())["upload_url"]
    t = call("POST", API + "/v2/transcript", body={"audio_url": upload_url, "speech_models": ["assemblyai-stt-3-7"]})
    return {"id": t["id"], "text": t.get("text")}
