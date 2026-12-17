# ARESRadioBot Phase 1 capture

## Audio and event behavior

The ALSA adapter uses the configured PCM to request 16 kHz mono signed 16-bit little-endian audio. A named ALSA plug PCM can perform sample-rate or channel conversion before capture. The recorder retains exactly the samples it receives in the evidence format. Test the chosen PCM with the receiver connected to confirm the rate, input levels and usable audio.

The gate evaluates 20 ms frames. The default threshold is an RMS sample level of 500 (about −36 dBFS). A frame also has to stay below the configured zero-crossing ratio so the supplied high-frequency synthetic tail cannot open or hold the gate. Tune both values on labeled station audio. The gate detects activity, including the sustained tone in the carrier fixture. Pre-roll defaults to 500 ms, hang time to 800 ms and the segment limit to 120 seconds. A hard-limit split preserves contiguous samples. The database labels each clip ending as `hang`, `limit`, `eof`, `stopped` or `interrupted`.

UTC event timestamps describe the saved sample boundaries, including pre-roll and hang where present. For replay the WAV is placed on a timeline ending at replay start. Live capture derives an approximate UTC anchor from the first block's arrival and then advances by sample count. A reconnect starts a fresh timeline. ALSA and OS buffering affect absolute capture timestamps.

Evidence events are restricted, unverified and marked `activity_only`. The configured geography describes the receiver location. The ALSA adapter has no rig, transmit audio or PTT interface. The recorder publishes no events externally. It writes the latest health snapshot on state changes and periodically on sample receipt. A closed pipe or three seconds without audio bytes triggers an offline state and a retry with a one- to 30-second delay. Previously received audio from the active segment is saved with an interrupted ending on capture failure.

## Storage and recovery

Paths are relative to the config file. The logger creates private `exercise` and `live` stores inside `runtime.data_dir`. Each has a separate SQLite file named from `runtime.database` and a local evidence directory. Each store allows one recorder at a time.

A complete WAV is flushed and renamed before its evidence, event and outbox rows commit in a single SQLite transaction. On restart the logger checks committed files for presence and size and places unfinished or unreferenced files in `quarantine/`. Missing or wrong-sized committed evidence stops the recorder and records degraded health. Preserve the database and evidence directories together during recovery.

The configured disk limit applies per store to WAV evidence and quarantine, in MiB. The recorder also reserves 16 MiB of filesystem free space. It stops ingest and attempts to report degraded health when a write cannot continue. SQLite, retention and operator holds require separate capacity planning. The Phase 1 recorder does not rotate or delete evidence automatically.

For a backup, stop the recorder and copy the entire selected store, including any SQLite sidecar files, and retain the configuration separately. Restore to a separate private directory and open a copy with the corresponding configuration to verify events and WAV links. To roll back the software, stop the recorder and return to the Phase 0 source on an independent checkout after backing up the capture store.

## Verification record

| Check | Result |
|---|---|
| Shared contract | Six valid examples, seven negative cases and checksums passed. Runtime validation rejects invalid UTC calendar dates. |
| Supplied speech and carrier clips | Both speech bursts recorded byte for byte across their labeled intervals. The isolated synthetic tail stayed closed. A one-second limit split the carrier proxy without sample gaps. |
| Extended synthetic gate run | 20 of 20 labeled speech bursts fully contained in saved segments. Ten minutes of synthetic silence with ten inserted tail clips produced zero false triggers. |
| Storage restart | A process killed after publishing the WAV left its prior transactions intact. Restart quarantined the orphan WAV and a partial file. Events, evidence and outbox links remained consistent. |
| Capture restart | A simulated `arecord` process exited and the CLI reported offline. It reopened the endpoint, received samples, reported healthy and stopped cleanly on SIGTERM. |
| Test environment | Linux workspace, Python 3.12.16, jsonschema 4.26.0 and PyYAML 6.0.3. The repository workflow also targets Python 3.11. |
| Station checks | Pending on the Linux Mint host with its actual receiver and ALSA input. |

### Station acceptance checks

1. Enumerate the endpoint before and after replugging it. Confirm the expected format with a two-second receive-only probe. Use the PCM listed on the station and verify the format and level before tuning the gate.

   ```bash
   arecord --dump-hw-params -D 'plughw:CARD=YourCardID,DEV=0' -t raw -f S16_LE -c 1 -r 16000 -d 2 /dev/null
   ```

2. In exercise mode, record at least 20 controlled, clearly audible transmissions. Count each recording with the first and last intelligible syllables intact. The proposed gate is at least 95%. Include ten minutes of realistic quiet and repeater tails and count false openings. The proposed maximum is one.
3. While recording in exercise mode, unplug or power-cycle the dedicated capture interface. Observe the offline health indication, replug the interface and verify that capture resumes on the same configured PCM. Record the interruption, reopen latency and outcome. Verify the receive-only wiring and account access from the Phase 0 plan.
4. Fill in the [acceptance record](ACCEPTANCE_CRITERIA.md#test-record-template) with the actual host, receiver, device, config and observed counts before closing Phase 1.
