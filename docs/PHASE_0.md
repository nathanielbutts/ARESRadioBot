# ARESRadioBot Phase 0 review

The first deliverable is an offline, fixture-driven single-channel FM logger for Linux. Warren County, Kentucky is the pilot area. The 444.100 MHz example is a planning value supplied with the project, pending local verification. The example configuration enables exercise mode and selects fixture input. Its API binds to loopback, MQTT and public output are disabled, and transmit is disabled. Python 3.11+ is the proposed compatibility baseline.

## Design decisions for Phase 1

- Use mono 16-bit PCM WAV at 16 kHz as the fixture and evidence format. The listed host and USB interface still need a negotiation check. If the device requires another format, choose and document where conversion happens before the capture adapter is built.
- Begin with one input stream and use the same segmentation path for fixtures and the device. Provisional controls are a 500 ms pre-roll, 800 ms hang, and 120 s hard limit. Treat tail-only input as a negative case and decide how to split sustained signals without silent gaps. Timestamp the saved sample boundaries in UTC, include any pre-roll and hang present in evidence, and use monotonic time or sample counts for intervals. Track the detection boundaries separately in local metadata if needed.
- Make an immutable `radio.transmission` event with `decode_status: activity_only` in Phase 1. Use `area.location_basis: receiver`, unverified provenance and restricted visibility for evidence-bearing capture. Store an opaque `audio_ref`, mapped to a private local evidence record. Omit undecoded text and callsigns. Phase 2 can emit a separate event that references the first via `supersedes`.
- Stage WAV output in the evidence directory, flush it and atomically rename on the same filesystem before committing the evidence, event and pending outbox entries with a serialized SQLite writer. Define recovery for partial or orphan WAVs before implementation. An interrupted write must never expose an event that points to a partial file.
- Keep fixture runs independent of network, the dashboard, transcription models and radio hardware. Exercise and live data must be distinguishable at ingest and isolated by default in displays, exports and metrics.

## Unresolved decisions

| Decision | Proposed starting point | Needed to close |
|---|---|---|
| Reference host and receiver | Linux Mint on `sokyrad-desktop`, IC-2720H fixed receive audio or a dedicated receive-only SDR | Verify host CPU/RAM, usable disk, interface identity, available input formats, channel and who owns the test setup. Decide which receiver will be used for the first connected test. |
| ALSA or PipeWire | A stable receive capture endpoint, without relying on changing card numbers | Verify device re-enumeration after unplug/replug, concurrent use with existing station tools, and access under the intended account. |
| Segmentation and overload | Compare energy gating with or without speech VAD. Use the supplied short fixtures for sanity checks. | Select thresholds on labeled samples, define tail handling, hard-limit splits and behavior during queue overruns. Measure first and last syllable capture, false triggers and recovery latency. |
| Storage and recovery | Serialize SQLite writes and keep WAV evidence private. Start capacity calculations from the sample format and the example 2 GiB cap. | Decide what counts against the cap, queue limits, free-space reserve, disk-full behavior, orphan recovery and how backups capture both SQLite and WAV evidence. At 16 kHz mono PCM16 continuous capture uses about 110 MiB/hour before overhead. |
| Pilot data handling | Seven days of audio and 30 days of metadata are design defaults. Keep public output disabled. | ARES owner approves recording scope, retention/holds, authorized operators, audit access, backup/restore cadence and deployment location before using live material. |
| Health and performance | Use the 30-second example heartbeat and report failures on capture interruption. | Set recovery and stale-time limits and measure resource use on the actual host. Define which failures stop capture and how an operator sees degraded state. |
| Timestamp validation | The starter's base jsonschema install checks the trailing `Z` pattern, but this environment has no RFC 3339 date-time format checker. A date with month 99 and a trailing `Z` passed the schema smoke validator. | Enable RFC 3339 format checking in the producer and consumer, assert rejection of malformed UTC dates and enforce ordering separately. |
| Shared event semantics | Use schema v1.0.0 unchanged and validate event content locally. | Enforce chronological order, exercise routing, and opaque evidence references in application code. Confirm treatment of local-only evidence and revision chains with sibling owners before interoperability tests. |
| Dependencies and publication | CI targets Python 3.11. Verify the selected capture dependency on the reference host and prepare an offline install. | Pin verified dependencies, confirm the chosen interface behavior, and choose a software license before any public release. |

## Receive-only wiring and verification

For the IC-2720H candidate, use the radio's receive audio output into a dedicated USB capture input. The proposed cable path carries receive audio and its return only. Leave mic/transmit audio and hardware PTT disconnected. If the selected USB interface exposes HID PTT, the bot will open only the capture endpoint. A dedicated receive-only SDR is a second candidate. No rig control, audio playback route to the radio, or PTT interface is needed.

With the station operator, verify the receiver and cable pinout with the equipment disconnected. Trace the receive audio and ground, inspect every connected line, identify the intended capture endpoint, and confirm that the bot account lacks access to station PTT/control endpoints used by other tools. Check levels and restart behavior with a controlled receive-only source before live monitoring. Record the exact device, input format, account, cable path and observed results in the acceptance record. The desk review and fixture run used no station hardware.

## Fixtures and acceptance evidence

[Audio fixture notes](../tests/fixtures/audio/README.md) and [manifest](../tests/fixtures/audio/manifest.json) describe the source, exact sample boundaries and hashes for both WAV files. The clips cover two clean synthetic speech bursts, quiet, tail hiss and a sustained tone as a proxy for a stuck-open channel. They are a starting set for segmentation sanity checks. Phase 1 still needs the 20-segment controlled capture, extended quiet/tail measurement, and physical disconnect/reconnect test described in the [acceptance criteria](ACCEPTANCE_CRITERIA.md).

| Phase 0 gate | Result |
|---|---|
| Shared schema and checksums | Passed locally with Python 3.12.16 and jsonschema 4.26.0. Six valid examples and seven invalid mutations checked. |
| Synthetic or consented fixtures | Passed for the supplied WAVs. Both were generated locally from synthetic speech, noise and tone. Headers, hashes and interval coverage were verified. |
| Example configuration | Fixture/exercise and disabled-output settings checked. Runtime parsing and geographic portability remain future application tests. |
| No PTT interface used | Passed for all Phase 0 fixture and validation work. Physical receive-only wiring and account permissions remain unverified. |
| GitHub repository structure | Local Git scaffold on `main`. GitHub Actions workflow is included for schema checks. GitHub requires an authenticated session to create the remote. Hosted CI is pending. |
