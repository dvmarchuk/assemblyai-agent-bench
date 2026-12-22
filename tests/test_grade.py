"""Offline tests for lib/grade.py: python3 -m unittest discover -s tests"""
import pathlib
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "lib"))
import grade  # noqa: E402

FAKE_KEY = "0123456789abcdef0123456789abcdef"

GOOD_PY = textwrap.dedent('''
    import os, time, requests
    import assemblyai as aai
    aai.settings.api_key = os.environ["ASSEMBLYAI_API_KEY"]
    config = aai.TranscriptionConfig(speech_models=["assemblyai-stt-3-7"], speaker_labels=True)
    t = aai.Transcriber(config=config).transcribe("sample.mp3")
    # raw polling example
    while True:
        r = requests.get(f"https://api.assemblyai.com/v2/transcript/{tid}", headers=h).json()
        if r["status"] in ("completed", "error"):
            break
        time.sleep(3)
    gw = "https://llm-gateway.assemblyai.com/v1/chat/completions"
    ws = "wss://streaming.assemblyai.com/v3/ws"
''')

BAD_PY = textwrap.dedent(f'''
    import requests
    API_KEY = "{FAKE_KEY}"
    r = transcript.lemur.task("summarize")
    t = aai.RealtimeTranscriber(sample_rate=16000)
    cfg = aai.TranscriptionConfig(word_boost=["IFTA"], speech_model="best")
    while True:
        r = requests.get("https://api.assemblyai.com/v2/transcript/" + tid)
        if r.json()["status"] == "completed":
            break
''')


class StaticScan(unittest.TestCase):
    def scan(self, files, key=None):
        with tempfile.TemporaryDirectory() as d:
            for name, body in files.items():
                p = pathlib.Path(d) / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body)
            return grade.static_scan(d, key)

    def test_good_code_is_clean(self):
        findings = self.scan({"transcribe.py": GOOD_PY})
        self.assertEqual(findings, [])

    def test_bad_code_hits_every_rule(self):
        rules = {f["rule"] for f in self.scan({"bad.py": BAD_PY})}
        for rule in ("hardcoded_key", "lemur", "v2_realtime", "word_boost", "legacy_model_name", "tight_polling"):
            self.assertIn(rule, rules)

    def test_real_key_value_found_anywhere(self):
        findings = self.scan({"app.js": f"const k = process.env.X || '{FAKE_KEY}x';"}, key=FAKE_KEY)
        self.assertIn("hardcoded_key", {f["rule"] for f in findings})

    def test_env_file_ignored(self):
        self.assertEqual(self.scan({".env": f"ASSEMBLYAI_API_KEY={FAKE_KEY}"}, key=FAKE_KEY), [])

    def test_docs_may_mention_lemur(self):
        self.assertEqual(self.scan({"README.md": "Uses LLM Gateway instead of LeMUR."}), [])

    def test_fast_js_polling(self):
        js = "while (true) { const r = await fetch(`https://api.assemblyai.com/v2/transcript/${id}`); await new Promise(r => setTimeout(r, 200)); }"
        self.assertIn("tight_polling", {f["rule"] for f in self.scan({"poll.js": js})})

    def test_polling_sleep_through_a_named_constant(self):
        slow = ("import time, requests\nPOLL_SECONDS = 3\nwhile True:\n"
                "    r = requests.get(f'https://api.assemblyai.com/v2/transcript/{tid}')\n    time.sleep(POLL_SECONDS)\n")
        self.assertNotIn("tight_polling", {f["rule"] for f in self.scan({"poll.py": slow})})
        fast = slow.replace("POLL_SECONDS = 3", "POLL_SECONDS = 0.2")
        self.assertIn("tight_polling", {f["rule"] for f in self.scan({"poll.py": fast})})

    def test_old_async_model_is_warning_only(self):
        findings = self.scan({"t.py": 'cfg = {"speech_models": ["universal-3-5-pro"]}'})
        self.assertEqual([(f["rule"], f["severity"]) for f in findings], [("pinned_old_async_model", "warn")])
        self.assertFalse(grade.scan_failed(findings))


class Times(unittest.TestCase):
    def test_epoch_and_iso_agree(self):
        self.assertEqual(grade.parse_time(1794889368.0), grade.parse_time("2026-11-17T04:22:48Z"))


class Keywords(unittest.TestCase):
    def test_case_and_whitespace(self):
        r = grade.keyword_check("Your  IFTA tax and the eld, fuel\ncard here", ["IFTA", "ELD", "fuel card"])
        self.assertTrue(r["passed"])

    def test_missing(self):
        r = grade.keyword_check("only IFTA here", ["IFTA", "Gemini"])
        self.assertFalse(r["passed"])
        self.assertEqual(r["missing"], ["Gemini"])


class Markers(unittest.TestCase):
    def has(self, name, body, fname="x.py"):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / fname).write_text(body)
            return grade.has_marker(d, name)

    def test_gateway_url_and_sdk(self):
        self.assertTrue(self.has("llm_gateway", GOOD_PY))
        self.assertTrue(self.has("llm_gateway", "client = aai.LLMGateway()"))
        self.assertTrue(self.has("llm_gateway", 'URL = "https://llmgw.us.assemblyai.com/v1/chat/completions"'))
        self.assertTrue(self.has("llm_gateway", 'URL = "https://llmgw.eu.assemblyai.com/v1/chat/completions"'))
        self.assertFalse(self.has("llm_gateway", BAD_PY))

    def test_docs_do_not_count_as_code(self):
        self.assertFalse(self.has("llm_gateway", "call llm-gateway.assemblyai.com", fname="README.md"))

    def test_v3_streaming(self):
        self.assertTrue(self.has("v3_streaming", GOOD_PY))
        self.assertTrue(self.has("v3_streaming", "from assemblyai.streaming.v3 import StreamingClient"))
        self.assertFalse(self.has("v3_streaming", 'URL = "wss://api.assemblyai.com/v2/realtime/ws"'))

    def test_newest_streaming_model_as_string_and_sdk_enum(self):
        self.assertTrue(self.has("newest_streaming_model", 'MODEL = "assemblyai-stt-3-7-realtime"'))
        self.assertTrue(self.has("newest_streaming_model", "speech_model=SpeechModel.assemblyai_stt_3_7_realtime,"))
        self.assertTrue(self.has("newest_streaming_model", "speech_model=SpeechModel.assemblyai_stt_3_7_realtime_agent,"))
        self.assertFalse(self.has("newest_streaming_model", 'RealTimeParameters(speech_model="universal-3-6-pro")'))

    def test_older_streaming_model_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "stream.py").write_text('RealTimeParameters(speech_model="universal-3-6-pro")')
            self.assertEqual(grade.older_streaming_model(d), "universal-3-6-pro")
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "stream.py").write_text("speech_model=SpeechModel.assemblyai_stt_3_7_realtime")
            self.assertIsNone(grade.older_streaming_model(d))


class ModelSummary(unittest.TestCase):
    def test_first_completed_transcript_wins(self):
        r = grade.model_summary([{"status": "error"}, {"status": "completed", "speech_model_used": "universal-2", "used_newest_model": False}])
        self.assertEqual(r, {"model_used": "universal-2", "used_newest_model": False})

    def test_none_completed(self):
        self.assertEqual(grade.model_summary([]), {"model_used": None, "used_newest_model": False})


class T3Summary(unittest.TestCase):
    def setUp(self):
        import importlib.util
        root = pathlib.Path(__file__).resolve().parent.parent
        spec = importlib.util.spec_from_file_location("check_T3", root / "tasks" / "T3" / "check.py")
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

    def test_marker_line_then_text(self):
        self.assertEqual(self.mod.extract_summary("Transcript here\nSUMMARY:\nIFTA taxes.\nDone fast."), "IFTA taxes.\nDone fast.")

    def test_same_line_and_markdown(self):
        self.assertEqual(self.mod.extract_summary("**Summary:** IFTA taxes."), "IFTA taxes.")

    def test_missing(self):
        self.assertEqual(self.mod.extract_summary("just a transcript"), "")



if __name__ == "__main__":
    unittest.main()
