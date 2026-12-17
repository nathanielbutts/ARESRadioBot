"""Private WAV evidence and transactional event storage."""
import fcntl
import json
import logging
import os
import re
import shutil
import sqlite3
import wave
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from jsonschema import Draft202012Validator, FormatChecker

from .audio import RATE, SAMPLE_BYTES

LOG = logging.getLogger(__name__)
RESERVE = 16 * 1024**2
EVIDENCE_NAME = re.compile(r"[a-f0-9]{32}\.(wav|part)")
UTC_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z")
CHECKER = FormatChecker()


@CHECKER.checks("date-time", raises=ValueError)
def valid_utc_timestamp(value):
    if not isinstance(value, str):
        return True
    return bool(UTC_TIMESTAMP.fullmatch(value) and datetime.fromisoformat(value))


def now():
    return datetime.now(timezone.utc)


def utc_text(value):
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def sample_time(anchor, frame):
    return anchor + timedelta(microseconds=frame * 1_000_000 // RATE)


def sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def private_dir(directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError(f"Storage directory must be private and owned by the logger account: {directory}")
    if directory.stat().st_uid != os.geteuid():
        raise ValueError(f"Storage directory must be owned by the logger account: {directory}")


@contextmanager
def open_store(settings, schema_path):
    private_dir(settings.root)
    with (settings.root / "writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(f"A recorder already owns {settings.root}") from error
        with closing(sqlite3.connect(settings.root / settings.database)) as db:
            store = Store(settings, db, schema_path)
            store.recover()
            yield store


class Store:
    def __init__(self, settings, db, schema_path):
        self.settings = settings
        self.db = db
        self.evidence = settings.root / "evidence"
        self.quarantine = settings.root / "quarantine"
        for directory in (self.evidence, self.quarantine):
            private_dir(directory)

        self.validator = Draft202012Validator(
            json.loads(schema_path.read_text()), format_checker=CHECKER
        )
        db.executescript("""
            PRAGMA journal_mode = WAL;
            PRAGMA synchronous = FULL;
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS evidence (
                audio_ref TEXT PRIMARY KEY,
                filename TEXT NOT NULL UNIQUE,
                frame_count INTEGER NOT NULL,
                byte_count INTEGER NOT NULL,
                ended_by TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                occurred_at TEXT NOT NULL,
                audio_ref TEXT NOT NULL UNIQUE REFERENCES evidence(audio_ref),
                event_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS outbox (
                event_id TEXT PRIMARY KEY REFERENCES events(event_id)
            );
            CREATE TABLE IF NOT EXISTS health (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                event_json TEXT NOT NULL
            );
        """)

    def recover(self):
        known = dict(self.db.execute("SELECT filename, byte_count FROM evidence"))
        self.audio_bytes = sum(known.values())
        for filename, size in known.items():
            path = self.evidence / filename
            if not path.is_file() or path.stat().st_size != size:
                detail = f"Committed WAV missing or incomplete: {filename}"
                self.health("degraded", detail)
                raise ValueError(detail)
        for path in self.evidence.iterdir():
            if not EVIDENCE_NAME.fullmatch(path.name) or path.name in known or not path.is_file():
                continue
            path.rename(self.quarantine / f"{uuid4().hex}-{path.name}")
            LOG.warning("Quarantined unfinished evidence %s", path.name)
        sync_dir(self.quarantine)
        sync_dir(self.evidence)
        self.audio_bytes += sum(path.stat().st_size for path in self.quarantine.iterdir() if path.is_file())

    def envelope(self, kind, occurred, recorded, payload):
        if occurred > recorded:
            raise ValueError("Event occurrence time follows record time")
        event = {
            "schema_version": "1.0.0",
            "event_id": str(uuid4()),
            "event_type": kind,
            "occurred_at": utc_text(occurred),
            "recorded_at": utc_text(recorded),
            "source": {
                "bot": "ARESRadioBot",
                "instance_id": self.settings.instance_id,
                "origin": "wav-fixture-replay" if self.settings.input == "fixture" else "alsa-capture",
            },
            "area": self.settings.area,
            "verification": "unverified",
            "visibility": "restricted",
            "is_exercise": self.settings.exercise,
            "payload": payload,
        }
        self.validator.validate(event)
        return event

    def save(self, segment, anchor):
        start = sample_time(anchor, segment.start_frame)
        end = sample_time(anchor, segment.end_frame)
        if end <= start:
            raise ValueError("Empty or reversed recording interval")
        audio_ref = uuid4().hex
        filename = audio_ref + ".wav"
        path = self.evidence / filename
        stage = path.with_suffix(".part")
        event = self.envelope("radio.transmission", start, max(now(), end), {
            "frequency_hz": self.settings.frequency_hz,
            "mode": "FM",
            "receiver_id": self.settings.receiver_id,
            "started_at": utc_text(start),
            "ended_at": utc_text(end),
            "audio_ref": audio_ref,
            "decode_status": "activity_only",
        })

        byte_count = len(segment.pcm) + 44
        if self.audio_bytes + byte_count > self.settings.disk_limit:
            raise ValueError("Evidence disk limit reached")
        if shutil.disk_usage(self.evidence).free < byte_count + RESERVE:
            raise ValueError("Evidence filesystem free-space reserve reached")
        with stage.open("xb") as handle:
            with wave.open(handle, "wb") as output:
                output.setparams((1, SAMPLE_BYTES, RATE, 0, "NONE", "not compressed"))
                output.writeframes(segment.pcm)
            handle.flush()
            os.fsync(handle.fileno())
        stage.rename(path)
        sync_dir(self.evidence)
        with self.db:
            self.db.execute("INSERT INTO evidence VALUES (?, ?, ?, ?, ?)", (
                audio_ref, filename, segment.end_frame - segment.start_frame,
                byte_count, segment.ended_by,
            ))
            self.db.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (
                event["event_id"], event["occurred_at"], audio_ref, json.dumps(event),
            ))
            self.db.execute("INSERT INTO outbox VALUES (?)", (event["event_id"],))
        self.audio_bytes += byte_count
        return event["event_id"]

    def health(self, state, detail, last_success=None):
        timestamp = now()
        payload = {"component": "audio-capture", "state": state, "detail": detail}
        if last_success is not None:
            payload["last_success_at"] = utc_text(last_success)
        event = self.envelope("system.health", timestamp, timestamp, payload)
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO health VALUES (1, ?)", (json.dumps(event),))
