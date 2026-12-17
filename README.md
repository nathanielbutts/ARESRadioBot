# ARESRadioBot

**Receive-only amateur radio activity logger**

Phase 1 captures a single FM channel into private WAV evidence and SQLite. The default is offline exercise replay using the supplied synthetic files. Speech transcription, digital decoding, a dashboard and event delivery are later milestones. See the [roadmap](docs/ROADMAP.md), [architecture](docs/ARCHITECTURE.md), [acceptance plan](docs/ACCEPTANCE_CRITERIA.md) and [shared event contract](shared/CONTRACT.md).

## Run a fixture on Linux

Use Python 3.11 or later from the checkout root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export PYTHONPATH=src
python -m ares_radiobot replay tests/fixtures/audio/fm-exercise.wav
python -m ares_radiobot status
```

Install dependencies while connected or download the wheels for the target Linux architecture and Python version. Once installed, neither replay nor capture requires Internet access. The example replay produces two exercise events. Each replay is a new capture run and adds new events.

Open the private evidence WAVs in `data/exercise/evidence/`. The SQLite database is `data/exercise/events.sqlite3`. Its `events` table holds the complete shared events, and `evidence` maps the opaque audio IDs to local filenames. The `outbox` holds pending event IDs for a future delivery adapter. If the optional `sqlite3` CLI is installed, use this query to inspect the latest recordings.

```bash
sqlite3 -readonly data/exercise/events.sqlite3 \
  'SELECT occurred_at, filename, frame_count, ended_by FROM events JOIN evidence USING (audio_ref) ORDER BY occurred_at DESC LIMIT 10;'
```

## Connect a receiver on Linux Mint

Install `alsa-utils` for `arecord`. Review the [receive-only wiring plan](docs/PHASE_0.md#receive-only-wiring-and-verification) before connecting the receiver. Use a dedicated receive audio input with PTT and transmit-audio lines disconnected. Stop other software using the same capture PCM if it is exclusive. Consult the [Phase 1 record](docs/PHASE_1.md) for format, reconnect and backup checks.

```bash
python -m ares_radiobot devices --hardware
python -m ares_radiobot devices
cp -n config.example.yaml config.local.yaml
```

Set `radio.input: alsa` and choose a capture PCM using its stable card ID, such as `plughw:CARD=YourCardID,DEV=0`. Set the actual `radio.frequency_hz` and `radio.receiver_id`. The frequency labels what the receiver is already tuned to. Keep `runtime.exercise_mode: true` during the controlled test.

```bash
python -m ares_radiobot --config config.local.yaml record
```

Use Ctrl+C to stop. From a second terminal in the checkout, activate the same virtual environment and run `PYTHONPATH=src python -m ares_radiobot --config config.local.yaml status`. The last health snapshot includes the latest sample time and an ALSA heartbeat staleness flag. The separate `data/live/` store is selected when an authorized live capture configuration sets `runtime.exercise_mode: false`.

## Verify the checkout

```bash
python tests/validate_events.py
PYTHONPATH=src python -m unittest discover -s tests -v
```

The [Phase 1 record](docs/PHASE_1.md) documents fixture results and pending station checks. See the [project instructions](CHATGPT_PROJECT_INSTRUCTIONS.md) for the wider ARESRadioBot scope.
