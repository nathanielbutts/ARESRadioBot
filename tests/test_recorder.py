"""Phase 1 acceptance checks using synthetic audio and a simulated capture process."""
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from contextlib import closing
from datetime import datetime
from pathlib import Path

import yaml

from ares_radiobot.audio import BLOCK_BYTES, BLOCK_FRAMES, RATE, Segmenter
from ares_radiobot.config import load_config
from ares_radiobot.storage import CHECKER

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "audio"
SPEECH = FIXTURES / "fm-exercise.wav"
CARRIER = FIXTURES / "fm-carrier-proxy.wav"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text())


def read_wav(path):
    with wave.open(str(path), "rb") as source:
        return source.readframes(source.getnframes())


class RecorderTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "config.yaml"
        self.values = yaml.safe_load((ROOT / "config.example.yaml").read_text())
        self.values["area"].update(area_id="other-area", county_fips=["21001"],
                                   timezone="America/New_York")
        self.write_config()
        self.env = os.environ | {"PYTHONPATH": str(ROOT / "src")}

    def write_config(self):
        self.config.write_text(yaml.safe_dump(self.values))

    def command(self, *args):
        return [sys.executable, "-m", "ares_radiobot", "--config", str(self.config),
                *map(str, args)]

    def run_cli(self, *args, succeeds=True):
        result = subprocess.run(self.command(*args), env=self.env, capture_output=True,
                                text=True, timeout=15)
        self.assertEqual(result.returncode == 0, succeeds, result.stderr)
        return result

    def database(self):
        return sqlite3.connect(self.root / "data/exercise/events.sqlite3")

    def test_replay_wavs_are_byte_exact_and_events_are_exercise_only(self):
        self.run_cli("replay", SPEECH)
        settings = load_config(self.config)
        self.assertFalse((self.root / "data/live").exists())
        with closing(self.database()) as db:
            rows = db.execute("""
                SELECT event_json, filename, frame_count, ended_by
                FROM events JOIN evidence USING (audio_ref)
                ORDER BY occurred_at
            """).fetchall()
            self.assertEqual(db.execute("SELECT count(*) FROM outbox").fetchone(), (2,))
        self.assertEqual(len(rows), 2)
        source = read_wav(SPEECH)
        expected = [part for part in MANIFEST["fixtures"][0]["intervals"]
                    if part["kind"].startswith("speech")]
        for row, phrase in zip(rows, expected):
            event, filename, frames, reason = row
            event = json.loads(event)
            payload = event["payload"]
            start = datetime.fromisoformat(payload["started_at"])
            end = datetime.fromisoformat(payload["ended_at"])
            self.assertEqual(round((end - start).total_seconds() * RATE), frames)
            self.assertEqual(reason, "hang")
            self.assertTrue(event["is_exercise"])
            self.assertEqual(event["visibility"], "restricted")
            self.assertEqual(event["area"]["area_id"], "other-area")
            self.assertEqual(event["area"]["location_basis"], "receiver")
            self.assertEqual(payload["decode_status"], "activity_only")
            self.assertNotIn("raw_text", payload)
            self.assertNotIn("callsigns", payload)
            self.assertRegex(payload["audio_ref"], r"^[a-f0-9]{32}$")
            audio = read_wav(settings.root / "evidence" / filename)
            offset = source.index(audio) // 2
            self.assertLessEqual(offset, phrase["start_frame"])
            self.assertGreaterEqual(offset + frames, phrase["end_frame"])
        self.assertEqual(json.loads(self.run_cli("status").stdout)["health"]["payload"]["state"], "ok")
        self.values["runtime"]["exercise_mode"] = False
        self.write_config()
        self.run_cli("replay", SPEECH, succeeds=False)
        self.assertFalse((self.root / "data/live").exists())

    def test_continuous_audio_splits_at_limit_and_tail_only_stays_closed(self):
        self.values["radio"]["max_segment_seconds"] = 1
        self.write_config()
        segmenter = Segmenter(load_config(self.config))
        pcm = read_wav(CARRIER)
        results = [segment for pos in range(0, len(pcm), BLOCK_BYTES)
                   if (segment := segmenter.feed(pcm[pos:pos + BLOCK_BYTES]))]
        self.assertGreater(len(results), 4)
        self.assertEqual(results[0].start_frame, RATE // 2)
        for previous, following in zip(results, results[1:]):
            self.assertEqual(previous.end_frame, following.start_frame)
            self.assertEqual(previous.ended_by, "limit")
            self.assertEqual(previous.end_frame - previous.start_frame, RATE)
        self.assertGreaterEqual(results[-1].end_frame, 5 * RATE)
        self.assertEqual(b"".join(segment.pcm for segment in results),
                         pcm[2 * results[0].start_frame:2 * results[-1].end_frame])

        source = read_wav(SPEECH)
        tail = MANIFEST["fixtures"][0]["intervals"][2]
        tail_pcm = source[2 * tail["start_frame"]:2 * tail["end_frame"]]
        closed = Segmenter(load_config(self.config))
        for pos in range(0, len(tail_pcm), BLOCK_BYTES):
            self.assertIsNone(closed.feed(tail_pcm[pos:pos + BLOCK_BYTES]))
        self.assertIsNone(closed.finish("eof"))

    def test_twenty_synthetic_bursts_and_ten_minutes_of_quiet_with_tails(self):
        settings = load_config(self.config)
        speech = read_wav(SPEECH)
        segmenter = Segmenter(settings)
        segments = []
        repeated = speech * 10
        for pos in range(0, len(repeated), BLOCK_BYTES):
            segment = segmenter.feed(repeated[pos:pos + BLOCK_BYTES])
            if segment is not None:
                segments.append(segment)
        self.assertEqual(len(segments), 20)
        for index, segment in enumerate(segments):
            phase = MANIFEST["fixtures"][0]["intervals"][1 if index % 2 == 0 else 4]
            offset = index // 2 * (len(speech) // 2)
            self.assertLessEqual(segment.start_frame, offset + phase["start_frame"])
            self.assertGreaterEqual(segment.end_frame, offset + phase["end_frame"])

        tail = MANIFEST["fixtures"][0]["intervals"][2]
        tail_pcm = speech[2 * tail["start_frame"]:2 * tail["end_frame"]]
        minute = tail_pcm + bytes(60 * RATE * 2 - len(tail_pcm))
        segmenter = Segmenter(settings)
        for _ in range(10):
            for pos in range(0, len(minute), BLOCK_BYTES):
                self.assertIsNone(segmenter.feed(minute[pos:pos + BLOCK_BYTES]))
        self.assertIsNone(segmenter.finish("eof"))
        self.assertEqual(segmenter.frame, 600 * RATE)

    def test_killed_after_wav_publish_then_restarted(self):
        program = """
import os, signal, sys
from pathlib import Path
from ares_radiobot import storage
from ares_radiobot.__main__ import replay_file, SCHEMA
from ares_radiobot.config import load_config
os.umask(0o077)
settings = load_config(Path(sys.argv[1]))
with storage.open_store(settings, SCHEMA) as store:
    sync = storage.sync_dir
    def interrupt(directory):
        sync(directory)
        if directory == store.evidence:
            os.kill(os.getpid(), signal.SIGKILL)
    storage.sync_dir = interrupt
    replay_file(settings, store, Path(sys.argv[2]))
"""
        self.run_cli("replay", SPEECH)
        result = subprocess.run([sys.executable, "-c", program, str(self.config), str(SPEECH)],
                                env=self.env, timeout=10)
        self.assertEqual(result.returncode, -signal.SIGKILL)
        root = load_config(self.config).root
        (root / "evidence" / ("0" * 32 + ".part")).write_bytes(b"partial")
        self.run_cli("replay", SPEECH)
        self.assertEqual(len(list((root / "quarantine").iterdir())), 2)
        self.assertEqual(len(list((root / "evidence").glob("*.wav"))), 4)
        with closing(self.database()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone(), (4,))
            self.assertEqual(db.execute("SELECT count(*) FROM outbox").fetchone(), (4,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_capture_reopens_and_updates_health(self):
        self.values["radio"].update(input="alsa", audio_device="plughw:CARD=test,DEV=0")
        self.write_config()
        endpoint = self.root / "arecord"
        endpoint.write_text(f"""#!/usr/bin/env python3
import os, sys, time
from pathlib import Path
counter = Path({str(self.root / "attempts")!r})
if sys.argv[1:] == ["-L"]:
    print("plughw:CARD=test,DEV=0")
    sys.exit(0)
assert sys.argv[1:4] == ["--quiet", "--fatal-errors", "--device"]
assert sys.argv[4] == "plughw:CARD=test,DEV=0"
attempt = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(attempt))
if attempt == 1:
    sys.exit(1)
block = b"\\x00\\x00" * {BLOCK_FRAMES}
while True:
    os.write(1, block)
    time.sleep(0.02)
""")
        endpoint.chmod(0o700)
        self.env["PATH"] = str(self.root) + os.pathsep + self.env["PATH"]
        self.assertIn("CARD=test", self.run_cli("devices").stdout)
        with subprocess.Popen(self.command("record"), env=self.env, stderr=subprocess.PIPE,
                              text=True) as process:
            try:
                states = set()
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    try:
                        with closing(self.database()) as db:
                            current = json.loads(db.execute("SELECT event_json FROM health").fetchone()[0])
                        states.add(current["payload"]["state"])
                        if "ok" in states:
                            break
                    except (sqlite3.Error, TypeError):
                        pass
                    time.sleep(0.04)
                self.assertTrue({"offline", "ok"} <= states, states)
            finally:
                if process.poll() is None:
                    process.terminate()
                try:
                    _, logs = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    raise
        self.assertEqual(process.returncode, 0, logs)
        self.assertIn("Reopening", logs)
        health = json.loads(self.run_cli("status").stdout)["health"]["payload"]
        self.assertEqual(health["state"], "offline")
        self.assertEqual(health["detail"], "Capture stopped")
        self.assertIn("last_success_at", health)

    def test_real_utc_calendar_values_required(self):
        self.assertTrue(CHECKER.conforms("2026-12-17T10:00:00.000001Z", "date-time"))
        self.assertFalse(CHECKER.conforms("2026-99-17T10:00:00Z", "date-time"))


if __name__ == "__main__":
    unittest.main()
