# ARESRadioBot — Technical architecture

## Mission
Capture authorized amateur radio monitoring traffic, decode supported modes, preserve evidence and provide searchable local activity records. Begin with a single local FM channel on existing Linux hardware.

## Context and data flow
```text
Radio or SDR → audio/IQ adapter → squelch/VAD and segmentation → recorder → local decoder queue → SQLite + private evidence → dashboard / MQTT
```

## Shared platform
- Linux Mint/Debian; Python 3.11+ proposed baseline. Python virtualenv, pinned dependencies after validation, pytest, JSON Schema validation. Separate non-root systemd service user per bot, config in /etc/ares-bots/<bot>/, writable data in /var/lib/ares-bots/<bot>/, logs via journald. No automatic install or service activation in this package.
- FastAPI local dashboard/API (bind loopback by default), SQLite WAL with single writer or serialized writes; transactions, backups via SQLite backup API; configurable retention and disk quotas. MQTT via Mosquitto optional. Serve local assets; map layers cached or bundled where licensed. Use HTTPS/authenticated reverse proxy for remote access.
- Adapter interfaces produce normalized events; acquisition runs separately from slow analysis and UI. Bounded queues, retry/backoff/timeouts, health heartbeat, graceful shutdown, watchdog, monotonic timers for retries. Store sensitive recordings separately with access checks. No external AI required.
- API proposal: GET /health (including last successful source update, backlog, component status), GET /events?after=<opaque_cursor>&limit=100 (authenticated, stable pagination), GET /events/{event_id}. MQTT messages carry same envelope. Export/import JSONL for disconnected transfer. Use fixture/replay mode to test without weather internet or RF.
- Offline-first does not imply current external weather data offline: show last successful data and age, expiry and outage state; local capture, logging and review continue. No automatic transmit or emergency activation. Keep official procedures and human control authoritative.
- UI: timestamps in UTC internally, America/Chicago by default for Warren County; label local zone and UTC in exported reports. Configure scope, units, station IDs and source endpoints; never hardcode geography.


## Bot-specific design
### Capture pipeline
Initial pilot: IC-2720H or dedicated SDR receiving 444.100 MHz (user-provided local repeater frequency, confirm locally); existing USB receive audio interface on sokyrad-desktop. Use stable device identity via ALSA/PipeWire; avoid opening PTT/HID/control interfaces. Prefer a receive-only physical wiring path; do not share transmit audio. Use adjustable squelch/VAD, pre-roll ring buffer, hang time and max segment duration; avoid clipped first syllables, repeater tails and endless noise. Persist audio file atomically and assign event ID before decode. Emit activity event if decoding is delayed or unavailable; decoded revision supersedes it, never overwrites it.
### Decoding
faster-whisper on local computer, with pinned downloaded model and offline cache; benchmark CPU/GPU before choosing size and concurrency. Store raw transcript plus optional human correction; callsigns/phonetics are candidates, never silently substituted. Detect silence/noise and prevent hallucinated callsigns. CW: begin one narrowband decoder using Fldigi integration or a tested DSP adapter; evaluate clean/generated, hand-sent and weak CW separately. Mark uncertain symbols. Packet: receive-only Direwolf integration, ingest decoded AX.25/APRS from authorized sources, disable beacons, digipeating and PTT. JS8Call integration must be receive-only. Winlink authorized local message store only; do not reconstruct arbitrary sessions.
### Scaling and RF safety
A single SDR can only cover channels within usable sampled bandwidth; plan separate HF and VHF/UHF receivers, filtering, antenna isolation and overload protection when nearby transmitters operate. Do not assume frequency or receiving node implies a transmitter's location. Preserve node ID and received time; compare recordings for duplicates heuristically and keep original evidence. Remote nodes spool locally; use authenticated links plus replay/backfill.
### UI and retention
Private channel activity timeline, listening state, original recordings, transcript and corrections, evidence-linked flags, search by time/mode/frequency and optional callsign. Default no public audio or transcripts. Configurable retention (proposed 7 days audio, 30 days metadata for pilot; review policy first), incident preservation hold, disk cap and audit logs.

## Planned implementation layout
```text
src/ares_radiobot/
  adapters/        # external data or device interfaces
  core/            # normalization, rules, health, lifecycle
  storage/         # schema migrations, outbox, evidence
  api/             # authenticated API
  ui/              # offline-capable dashboard
  main.py          # service entrypoint
tests/             # fixture, unit, integration and outage tests
deploy/            # systemd and installation/rollback instructions
```
The Phase 1 implementation lives directly in `src/ares_radiobot/`. The CLI routes fixture WAV and ALSA frames through one segmenter and one SQLite writer. See the [Phase 1 record](PHASE_1.md) for the implemented capture and storage behavior.

## Decisions to confirm during Phase 0
- Reference host CPU/RAM/storage; availability of receiver or Internet sources; operational test and production deployment locations.
- Retention policy, publication permissions, service-account owners, backup restore interval, access control and incident preservation rules.
- Alert latency, outage thresholds, maximum queue depth and disk budget; measure against reference hardware.
- Current official API/adapter interfaces and terms; lock compatible Python dependency versions once implementation is tested.
