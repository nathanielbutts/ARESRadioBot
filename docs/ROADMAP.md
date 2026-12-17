# ARESRadioBot — Phased roadmap

Phase 0 is underway. The schema and synthetic fixtures were checked locally. The physical receive-only setup still needs review. Phases 1–5 are pending. See the [Phase 0 record](PHASE_0.md). Dates and effort are intentionally uncommitted until equipment and resource availability are known. Every phase ends with a testable gate and updated documentation. A failure stops the release and is investigated before progression.

| Phase | Milestone | Deliverables | Exit gate |
|---|---|---|---|
| 0 | Fixture and hardware plan | Audio files, config, receive-only wiring review | Schema validates; no PTT interface used; all audio samples synthetic or consented. |
| 1 | Single FM activity logger | USB capture, pre-roll, segmentation, timestamps and WAV evidence | Record 20 controlled test segments; capture first/last intelligible syllable; power-cycle device and recover with health indication. |
| 2 | Speech transcription and dashboard | Offline speech model, asynchronous queue, corrections and playback | Benchmark word/callsign error on labeled test set; 100% original audio linked; uncertain callsigns never auto-confirmed. |
| 3 | CW and digital adapters | Narrowband CW and receive-only AX.25/APRS, optional JS8 | Decode known test messages; score clean and noisy samples separately; no beacons/transmit. |
| 4 | Multi-channel and remote nodes | SDR adapters, remote buffering, duplicate candidate linking | Two overlapping nodes capture same test; retain both evidence items; offline node backfills once reconnected. |
| 5 | Operational hardening | Access control, retention, disk cap, backups, systemd | 24-hour soak; unplug receiver and reconnect; model unavailable/disk pressure visible; backup restore and no unintended RF. |

## First working session
Build the single-channel receive-only audio recorder first, including recorded fixture input, device enumeration, VAD/squelch configuration, SQLite timestamps, original audio and restart tests; add local transcription only after capture is reliable.

## Definition of done
- Demonstrate milestone tests; record platform, versions, fixture data and actual outcomes.
- Feature flags default safe/off; tests and documentation updated; version tagged and rollback documented.
- No production deployment until outage exercises, backup restore, access controls and operational owner approval.
- Integration readiness: schema checksum matches sibling repos, producer/consumer fixture exchange passes and offline backfill is verified.
