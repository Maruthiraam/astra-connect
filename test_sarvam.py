"""Offline HTTP-boundary tests: no API key, network or language-accuracy claim."""
import base64
import http.client
import io
import json
import unittest
import urllib.error
import wave
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

from sarvam_client import LANGUAGES, PROMPT, STT_LANGUAGES, TTS_LANGUAGES, Rejected, Sarvam


def mission(kind="survey", zone="north", robot_count=None, robot_selection=None, return_to_origin=None):
    if robot_count is None or robot_selection is None or return_to_origin is None:
        if kind == "none":
            rc, rs, rto = 0, "none", False
        elif kind in {"pause", "resume", "replan"}:
            rc, rs, rto = 0, "active", False
        elif kind == "return_origin":
            rc, rs, rto = 0, "active", True
        elif kind in {"return", "hold"}:
            rc, rs, rto = 2, "both", False
        elif zone == "all":
            rc, rs, rto = 2, "both", kind == "round_trip"
        else:
            rc, rs, rto = 1, "nearest", kind == "round_trip"
        robot_count = rc if robot_count is None else robot_count
        robot_selection = rs if robot_selection is None else robot_selection
        return_to_origin = rto if return_to_origin is None else return_to_origin
    return {
        "mission": kind,
        "zone": zone,
        "robot_count": robot_count,
        "robot_selection": robot_selection,
        "return_to_origin": return_to_origin,
        "summary": "Proposed simulated visit.",
    }


def completion(plan=None, **fields):
    return {"choices": [{"finish_reason": "stop", "message": {
        "content": json.dumps(plan if plan is not None else mission(), ensure_ascii=False), **fields}}]}


def wav_bytes():
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(b"\x00\x00" * 40)
    return out.getvalue()


class TestSarvam(unittest.TestCase):
    def setUp(self):
        self.api = Sarvam("dummy-offline-key")
        self.audio = wav_bytes()
        self.urlopen = patch("sarvam_client.urllib.request.urlopen").start()
        self.addCleanup(patch.stopall)

    def respond(self, value):
        self.urlopen.return_value = io.BytesIO(json.dumps(value, ensure_ascii=False).encode("utf-8"))

    def request(self, path):
        args, kwargs = self.urlopen.call_args
        req = args[0]
        self.assertEqual(req.full_url, "https://api.sarvam.ai" + path)
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Api-subscription-key"), "dummy-offline-key")
        self.assertEqual(kwargs, {"timeout": 60})
        return req

    def services(self):
        return [lambda: self.api.plan("Go north", "en-IN"),
                lambda: self.api.transcribe(self.audio, "audio/wav", "ta-IN"),
                lambda: self.api.speak("வணக்கம்", "ta-IN")]

    def test_call_limit_counts_all_services_and_blocks_before_network(self):
        api = Sarvam('dummy-offline-key', max_calls=3)
        self.respond(completion())
        api.plan('Go north')
        self.respond({'transcript': 'Go north', 'language_code': 'en-IN'})
        api.transcribe(self.audio, 'audio/wav')
        self.respond({'audios': [base64.b64encode(self.audio).decode()]})
        api.speak('Fleet ready', 'en-IN')
        with self.assertRaisesRegex(Rejected, 'Local Sarvam call limit reached'):
            api.speak('Fleet ready', 'en-IN')
        self.assertEqual(self.urlopen.call_count, 3)
        self.assertEqual(api.attempted_calls, 3)

    def test_call_limit_counts_failures_but_not_invalid_local_inputs(self):
        api = Sarvam('dummy-offline-key', max_calls=1)
        with self.assertRaises(Rejected):
            api.transcribe(b'', 'audio/wav')
        self.assertEqual(api.attempted_calls, 0)
        self.urlopen.side_effect = urllib.error.URLError('private-secret')
        with self.assertRaisesRegex(Rejected, 'Could not reach Sarvam'):
            api.speak('Fleet ready', 'en-IN')
        with self.assertRaisesRegex(Rejected, 'No request sent'):
            api.speak('Fleet ready', 'en-IN')
        self.assertEqual(self.urlopen.call_count, 1)

    def test_call_limit_is_atomic_and_zero_disables_network(self):
        from concurrent.futures import ThreadPoolExecutor
        api = Sarvam('dummy-offline-key', max_calls=2)
        self.urlopen.side_effect = lambda *a, **kw: io.BytesIO(b'{}')
        def attempt(_):
            try:
                api.call('/v2/chat/completions', {})
                return True
            except Rejected:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(attempt, range(20)))
        self.assertEqual(sum(results), 2)
        self.assertEqual(self.urlopen.call_count, 2)
        with self.assertRaisesRegex(Rejected, 'No request sent'):
            Sarvam('dummy-offline-key', max_calls=0).call('/v2/chat/completions', {})
        self.assertEqual(self.urlopen.call_count, 2)
        for limit in (-1, True, 1.5, '2'):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                Sarvam('dummy-offline-key', max_calls=limit)

    def test_plan_http_utf8_schema(self):
        self.respond(completion())
        self.assertEqual(self.api.plan("வடக்குப் பகுதிக்குச் செல்", "ta-IN"), mission())
        req = self.request("/v2/chat/completions")
        self.assertEqual(req.get_header("Content-type"), "application/json")
        self.assertIn("வடக்குப்".encode(), req.data)
        body = json.loads(req.data)
        self.assertEqual(body["model"], "sarvam-105b")
        self.assertEqual(json.loads(body["messages"][1]["content"])["language"], "ta-IN")
        schema = body["response_format"]["json_schema"]
        self.assertTrue(schema["strict"])
        self.assertEqual(set(schema["schema"]["required"]), {"mission", "zone", "robot_count", "robot_selection", "return_to_origin", "summary", "detected_language"})
        self.assertFalse(schema["schema"]["additionalProperties"])
        self.assertEqual(set(schema["schema"]["properties"]["mission"]["enum"]),
                         {"survey", "round_trip", "return", "return_origin", "pause", "hold", "resume", "replan", "none"})
        self.assertEqual(set(schema["schema"]["properties"]["robot_selection"]["enum"]),
                         {"nearest", "r1", "r2", "both", "active", "none"})
        self.assertEqual(set(schema["schema"]["properties"]["robot_count"]["enum"]), {0, 1, 2})
        self.assertEqual(set(schema["schema"]["properties"]["detected_language"]["enum"]), STT_LANGUAGES)

    def test_single_robot_never_expands_and_explicit_robot_preserved(self):
        for lang, req_text in [
            ("en-IN", "Send one robot to north and return."),
            ("ta-IN", "ஒரு ரோபோவை வடக்குக்கு அனுப்பி திரும்பி வா."),
            ("hi-IN", "एक रोबोट को उत्तर में भेजकर वापस लाओ।"),
            ("ta-IN", "Oru robot ah north zone ku anuppi thirumbi va."),
        ]:
            with self.subTest(lang=lang):
                self.respond(completion({**mission("round_trip", "north", 1, "nearest", True), "detected_language": lang}))
                plan, det = self.api.plan_auto(req_text)
                self.assertEqual((plan["mission"], plan["zone"], plan["robot_count"], plan["robot_selection"], plan["return_to_origin"], det),
                                 ("round_trip", "north", 1, "nearest", True, lang))
        for sel in ("r1", "r2"):
            self.respond(completion({**mission("round_trip", "south", 1, sel, True), "detected_language": "en-IN"}))
            plan, _ = self.api.plan_auto(f"Send {sel} to south and return.")
            self.assertEqual((plan["robot_count"], plan["robot_selection"], plan["return_to_origin"]), (1, sel, True))
        # Reject contradictory single-robot zone=all or dual-robot single-zone outputs.
        for bad in (
            mission("round_trip", "all", 1, "nearest", True),
            mission("round_trip", "north", 2, "both", True),
            mission("round_trip", "north", 2, "r1", True),
            mission("round_trip", "north", 1, "r1", False),
            mission("survey", "north", 1, "r1", True),
        ):
            with self.subTest(bad=bad):
                self.respond(completion({**bad, "detected_language": "en-IN"}))
                with self.assertRaisesRegex(Rejected, "Invalid mission response; nothing moved"):
                    self.api.plan_auto("Invalid model output test")

    def test_plan_auto_detects_multilingual_and_rejects_bad_detected_lang(self):
        self.respond(completion({**mission("survey", "north"), "detected_language": "bn-IN"}))
        plan, det = self.api.plan_auto("উত্তর জোনে যাও")
        self.assertEqual((plan["mission"], plan["zone"], det), ("survey", "north", "bn-IN"))
        body = json.loads(self.request("/v2/chat/completions").data)
        self.assertEqual(json.loads(body["messages"][1]["content"])["language"], "auto")
        self.respond(completion({**mission("survey", "north"), "detected_language": "xx-IN"}))
        with self.assertRaisesRegex(Rejected, "Invalid mission response; nothing moved"):
            self.api.plan_auto("Go north")

    def test_transcribe_auto_returns_detected_language_and_probability(self):
        self.respond({"transcript": "வணக்கம்", "language_code": "ta-IN", "language_probability": 0.9642})
        out = self.api.transcribe_auto(self.audio, "audio/wav")
        self.assertEqual(out, {"text": "வணக்கம்", "detected_language": "ta-IN", "language_probability": 0.964})
        self.assertIn(b'name="language_code"\r\n\r\nunknown\r\n', self.request("/speech-to-text").data)
        self.respond({"transcript": "Hello", "language_code": None})
        out2 = self.api.transcribe_auto(self.audio, "audio/wav")
        self.assertEqual(out2, {"text": "Hello", "detected_language": "unknown", "language_probability": None})

    def test_transcribe_multipart(self):
        for mime, ext in [("audio/webm;codecs=opus", "webm"), ("audio/ogg", "ogg"),
                          ("audio/wav", "wav"), ("audio/x-wav", "wav"),
                          ("audio/mp4", "m4a"), ("audio/mpeg", "mp3")]:
            with self.subTest(mime=mime):
                self.respond({"transcript": " வடக்குப் பகுதிக்குச் செல் ", "language_code": "ta-IN"})
                self.assertEqual(self.api.transcribe(self.audio, mime, "ta-IN"), "வடக்குப் பகுதிக்குச் செல்")
                req = self.request("/speech-to-text")
                parsed = BytesParser(policy=policy.default).parsebytes(
                    ("Content-Type: " + req.get_header("Content-type") + "\r\n\r\n").encode() + req.data)
                parts = {p.get_param("name", header="content-disposition"): p for p in parsed.iter_parts()}
                self.assertEqual(set(parts), {"model", "mode", "language_code", "file"})
                for key, value in {"model": "saaras:v4", "mode": "transcribe", "language_code": "ta-IN"}.items():
                    self.assertEqual(parts[key].get_payload(decode=True).decode("utf-8"), value)
                self.assertEqual(parts["file"].get_payload(decode=True), self.audio)
                self.assertEqual(parts["file"].get_filename(), "voice." + ext)
                self.assertEqual(parts["file"].get_content_type(), mime.split(";")[0])

    def test_speak_valid_wav_and_language(self):
        for lang in TTS_LANGUAGES:
            with self.subTest(lang=lang):
                self.respond({"audios": [base64.b64encode(self.audio).decode()]})
                self.assertEqual(self.api.speak("வணக்கம்", lang), self.audio)
                body = json.loads(self.request("/text-to-speech").data)
                self.assertEqual(body, {"text": "வணக்கம்", "language_code": lang,
                    "model": "bulbul:v3", "speaker": "shubh", "output_audio_codec": "wav"})
        with self.assertRaises(Rejected):
            self.api.speak("Hello", "as-IN")

    def test_http_errors_and_timeouts_are_safe_for_all_services(self):
        errors = [TimeoutError("private-secret"), urllib.error.URLError("private-secret"),
                  http.client.IncompleteRead(b"private-secret"), OSError("private-secret")]
        errors += [urllib.error.HTTPError("https://private-secret", code, "private-secret", {}, io.BytesIO(b"private-secret"))
                   for code in (400, 401, 402, 403, 422, 429, 500, 503)]
        for service in self.services():
            for error in errors:
                with self.subTest(service=service, error=type(error).__name__):
                    self.urlopen.side_effect = error
                    with self.assertRaises(Rejected) as raised: service()
                    self.assertNotIn("private-secret", str(raised.exception))
                    self.assertIsNone(raised.exception.__cause__)
        self.urlopen.side_effect = None

    def test_http_errors_have_actionable_status_specific_messages(self):
        cases={401:'authentication',403:'authentication',402:'credits are exhausted',
               429:'rate limit or quota',500:'temporarily unavailable',503:'temporarily unavailable',
               400:'supported language',422:'supported language'}
        for service in self.services():
            for code,expected in cases.items():
                with self.subTest(code=code):
                    self.urlopen.side_effect=urllib.error.HTTPError(
                        'https://private-secret',code,'private-secret',{},io.BytesIO(b'private-secret'))
                    with self.assertRaisesRegex(Rejected,expected) as raised:
                        service()
                    self.assertNotIn('private-secret',str(raised.exception))
        self.urlopen.side_effect=urllib.error.URLError('private-secret')
        with self.assertRaisesRegex(Rejected,'Could not reach Sarvam'):
            self.api.speak('Hello','en-IN')
        self.urlopen.side_effect=None

    def test_invalid_wire_responses_for_all_services(self):
        for service in self.services():
            for raw in (b"not json private-secret", b"\xff", b"null", b"[]", b"42", b'"text"',
                        b'{"error":"private-secret"}', b'{"x":1,"x":2}', b'{"x":NaN}'):
                with self.subTest(raw=raw):
                    self.urlopen.return_value = io.BytesIO(raw)
                    with self.assertRaises(Rejected) as raised: service()
                    self.assertNotIn("private-secret", str(raised.exception))

    def test_invalid_model_variants(self):
        variants = [None, [], {}, {"choices": None}, {"choices": []}, {"choices": {}},
                    {"choices": [None]}, {"choices": [{"message": None}]},
                    {"choices": [completion()["choices"][0]] * 2}]
        for content in (None, [], {}, "", "not json", "[]", "null", "```json\n{}\n```",
                        '{"mission":"survey","mission":"hold","zone":"all","summary":"x"}'):
            variants.append(completion(content=content))
        for reason in ("length", "content_filter", "tool_calls", "error", None, 1):
            out = completion()
            out["choices"][0]["finish_reason"] = reason
            variants.append(out)
        variants.extend([completion(refusal="private-secret"), completion(tool_calls=[{}]),
                         completion(function_call={"name": "move"})])
        plans = [mission("drive"), mission(zone="roof"), {**mission(), "speed": 10},
                 {**mission(), "summary": ""}, {**mission(), "summary": "\x00"},
                 {**mission(), "summary": "x" * 1001}, {**mission(), "summary": []},
                 {**mission(), "mission": []}, {**mission(), "zone": None},
                 mission("return", "north"), mission("hold", "south"), mission("resume", "north"),
                 mission("replan", "south"), mission("none", "center")]
        variants += [completion(p) for p in plans]
        for out in variants:
            with self.subTest(out=out), patch.object(self.api, "call", return_value=out):
                with self.assertRaisesRegex(Rejected, "Invalid mission response; nothing moved"):
                    self.api.plan("Go north", "en-IN")

    def test_valid_model_missions_and_prompt_contract(self):
        for kind, zone in [("survey", "north"), ("round_trip", "south"), ("return", "all"),
                           ("hold", "all"), ("resume", "all"), ("replan", "all"), ("none", "all")]:
            self.respond(completion(mission(kind, zone)))
            self.assertEqual(self.api.plan("Request interpreted by mocked model", "en-IN"), mission(kind, zone))
        # These assert prompt wiring only, NOT translation or model accuracy.
        for text in ("Tamil", "Hindi", "Kannada", "Telugu", "Malayalam", "code-mixing",
                     "nearest reachable robot", "preserve an explicit r1 or r2 request exactly",
                     "Zone A, Zone B or Zone C have NO mapping", "Send Robot 1 to Zone B and return => none",
                     "captured at this mission's start",
                     "Do not go north => none", "Visit the kitchen => none",
                     "Go south and come back => round_trip", "Never classify a round-trip",
                     "Resume the paused mission => resume", "Replan when an obstacle appears => replan",
                     "வடக்குப்", "उत्तर", "ಉತ್ತರ", "ఉత్తర", "വടക്കോട്ട്"):
            self.assertIn(text, PROMPT)
        self.assertNotIn('Do not promise a particular robot',PROMPT)

    def test_unknown_zone_model_output_is_not_mapped(self):
        self.respond(completion(mission('round_trip','Zone B',1,'r1',True)))
        with self.assertRaisesRegex(Rejected,'Invalid mission response; nothing moved'):
            self.api.plan('Send Robot 1 to Zone B and return','en-IN')
        clarification=mission('none','all')
        self.respond(completion(clarification))
        self.assertEqual(self.api.plan('Send Robot 1 to Zone B and return','en-IN'),clarification)

    def test_invalid_transcriptions(self):
        for out in (None, [], {}, {"transcript": None}, {"transcript": []}, {"transcript": " "},
                    {"transcript": "x" * 4001}, {"transcript": "\x00"}, {"error": "secret"}):
            with self.subTest(out=out), patch.object(self.api, "call", return_value=out):
                with self.assertRaises(Rejected): self.api.transcribe(self.audio, "audio/wav", "en-IN")

    def test_invalid_audio_responses(self):
        bad_bytes = [b"", b"not a WAV", self.audio[:20], self.audio[:-1], self.audio + b"junk"]
        truncated = bytearray(self.audio[:-2])
        truncated[4:8] = (len(truncated) - 8).to_bytes(4, "little")
        bad_bytes.append(bytes(truncated))
        empty = io.BytesIO()
        with wave.open(empty, "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(22050); wav.writeframes(b"")
        bad_bytes.append(empty.getvalue())
        variants = [None, [], {}, {"audios": None}, {"audios": "abc"}, {"audios": []},
                    {"audios": ["a", "b"]}, {"audios": [None]}, {"audios": [123]},
                    {"audios": ["!!!"]}, {"audios": ["தமிழ்"]}]
        variants += [{"audios": [base64.b64encode(raw).decode()]} for raw in bad_bytes]
        for out in variants:
            with self.subTest(out=out), patch.object(self.api, "call", return_value=out):
                with self.assertRaisesRegex(Rejected, "Invalid audio response"):
                    self.api.speak("Hello", "en-IN")

    def test_language_forwarding_for_plan_and_transcription(self):
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                self.respond(completion())
                self.api.plan("north pakkam po", lang)
                body = json.loads(self.request("/v2/chat/completions").data)
                self.assertEqual(json.loads(body["messages"][1]["content"])["language"], lang)
                self.respond({"transcript": "north pakkam po"})
                self.api.transcribe(self.audio, "audio/wav", lang)
                self.assertIn(('name="language_code"\r\n\r\n' + lang + '\r\n').encode(),
                              self.request("/speech-to-text").data)

    def test_oversized_response_rejected(self):
        with patch("sarvam_client.MAX_RESPONSE", 64):
            for service in self.services():
                self.urlopen.return_value = io.BytesIO(b" " * 65)
                with self.assertRaises(Rejected): service()

    def test_legacy_completion_without_finish_reason(self):
        out = completion()
        del out["choices"][0]["finish_reason"]
        self.respond(out)
        self.assertEqual(self.api.plan("Go north", "en-IN"), mission())

    def test_invalid_requests_never_call_network(self):
        for text in (None, [], "", " ", "\x00", "\ud800", "x" * 4001):
            with self.assertRaises(Rejected): self.api.plan(text, "en-IN")
        for text in (None, [], "", "\x00", "\ud800", "x" * 2501):
            with self.assertRaises(Rejected): self.api.speak(text, "en-IN")
        for lang in (None, [], "xx-IN", "ta-IN\r\nInjected: value"):
            with self.assertRaises(Rejected): self.api.plan("Go north", lang)
            with self.assertRaises(Rejected): self.api.speak("Hello", lang)
            with self.assertRaises(Rejected): self.api.transcribe(self.audio, "audio/wav", lang)
        for audio, mime in [(b"", "audio/wav"), ("x", "audio/wav"), (None, "audio/wav"),
                            (self.audio, None), (self.audio, "text/plain"),
                            (self.audio, "audio/wav\r\nInjected: value"), (b"x" * (8 * 1024 * 1024 + 1), "audio/wav")]:
            with self.assertRaises(Rejected): self.api.transcribe(audio, mime, "en-IN")
        for key in (None, "", " ", "key\r\nInjected: value", "தமிழ்"):
            with self.assertRaises(Rejected): Sarvam(key).speak("Hello", "en-IN")
        self.urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
