"""Command-line entry point for the standalone Phase 1 logger."""
import argparse
import json
import logging
import os
import shutil
import signal
import sqlite3
import subprocess
import time
import wave
from contextlib import closing
from datetime import datetime
from pathlib import Path

import yaml
from jsonschema.exceptions import ValidationError

from .audio import RATE, SAMPLE_BYTES, CaptureError, Segmenter, capture, check_wav, replay
from .config import load_config
from .storage import now, open_store, sample_time

LOG = logging.getLogger(__name__)
SCHEMA = Path(__file__).resolve().parents[2] / "shared" / "event.schema.json"


def save_segment(store, segment, anchor):
    if segment is not None:
        event_id = store.save(segment, anchor)
        LOG.info("Saved %s (%s)", event_id, segment.ended_by)


def replay_file(settings, store, path):
    with wave.open(str(path), "rb") as source:
        check_wav(source)
        anchor = sample_time(now(), -source.getnframes())
        segmenter = Segmenter(settings)
        for block in replay(source):
            save_segment(store, segmenter.feed(block), anchor)
        save_segment(store, segmenter.finish("eof"), anchor)
    store.health("ok", "Fixture replay complete", now())


def record(settings, store):
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    retry = 1
    last_success = None
    while not stopping:
        store.health("recovering", f"Opening ALSA capture device {settings.device}", last_success)
        segmenter = Segmenter(settings)
        anchor = None
        heartbeat = 0
        try:
            with closing(capture(settings.device, lambda: stopping)) as blocks:
                for block in blocks:
                    last_success = now()
                    if anchor is None:
                        anchor = sample_time(last_success, -(len(block) // SAMPLE_BYTES))
                        LOG.info("Receiving samples from %s", settings.device)
                    save_segment(store, segmenter.feed(block), anchor)
                    tick = time.monotonic()
                    if tick >= heartbeat:
                        store.health("ok", "Receiving audio samples", last_success)
                        heartbeat = tick + settings.health_interval
                    if segmenter.frame >= 5 * RATE:
                        retry = 1
        except CaptureError as error:
            store.health("offline", str(error), last_success)
            LOG.warning("%s. Reopening in %s seconds", error, retry)
            save_segment(store, segmenter.finish("interrupted"), anchor)
            deadline = time.monotonic() + retry
            while not stopping and time.monotonic() < deadline:
                time.sleep(0.2)
            retry = min(30, retry * 2)
        else:
            save_segment(store, segmenter.finish("stopped"), anchor)
    store.health("offline", "Capture stopped", last_success)


def show_status(settings):
    path = settings.root / settings.database
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT event_json FROM health WHERE singleton = 1").fetchone()
    if row is None:
        raise ValueError("No capture health has been recorded")
    event = json.loads(row[0])
    age = (now() - datetime.fromisoformat(event["recorded_at"])).total_seconds()
    result = {"health": event}
    if settings.input == "alsa":
        result["heartbeat_stale"] = age > settings.health_interval + 5
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config.example.yaml"))
    subcommands = parser.add_subparsers(dest="command", required=True)
    devices = subcommands.add_parser("devices", help="list ALSA capture endpoints")
    devices.add_argument("--hardware", action="store_true", help="list capture hardware only")
    fixture = subcommands.add_parser("replay", help="record segments from an exercise WAV")
    fixture.add_argument("wav", type=Path)
    subcommands.add_parser("record", help="record from the configured ALSA device")
    subcommands.add_parser("status", help="show the selected store's latest capture health")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    os.umask(0o077)
    try:
        if args.command == "devices":
            return subprocess.run(["arecord", "-l" if args.hardware else "-L"]).returncode
        settings = load_config(args.config)
        if args.command == "status":
            show_status(settings)
            return 0
        required_input = "fixture" if args.command == "replay" else "alsa"
        if settings.input != required_input:
            raise ValueError(f"{args.command} requires radio.input: {required_input}")
        if required_input == "alsa" and shutil.which("arecord") is None:
            raise ValueError("Install alsa-utils to provide arecord")
        with open_store(settings, SCHEMA) as store:
            try:
                if args.command == "replay":
                    replay_file(settings, store, args.wav)
                else:
                    record(settings, store)
            except (OSError, ValueError, wave.Error, EOFError, sqlite3.Error,
                    CaptureError, ValidationError) as error:
                try:
                    store.health("degraded", str(error))
                except (OSError, sqlite3.Error):
                    LOG.exception("Could not persist degraded health")
                raise
    except (OSError, ValueError, sqlite3.Error, yaml.YAMLError, wave.Error,
            EOFError, CaptureError, ValidationError) as error:
        LOG.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
