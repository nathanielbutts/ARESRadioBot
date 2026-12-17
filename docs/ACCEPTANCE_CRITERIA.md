# ARESRadioBot — Acceptance test plan

These are proposed release gates, not completed software tests. Track ID, setup, steps, observed results, pass/fail, evidence, operator and date. Never exercise live emergency notifications without coordination.

## Project-specific gates
- Proposed controlled-test target: ≥95% of 20+ clearly audible test transmissions recorded without clipping; no more than 1 false trigger per 10 min of quiet/repeater-tail test. Refine using real labeled samples, not asserted field performance.
- Report speech word error rate and exact callsign accuracy separately for clean FM and noisy/SSB; report CW character error rate for machine and hand-sent tests. Do not use an accuracy claim without measured sample count and test conditions.
- Handle sustained carrier, overlapping speech, disconnected audio, wrong input and missing model; bounded queue and explicit degraded health.
- Audio references are opaque local IDs, not public URLs or filesystem paths supplied by clients; restrict playback to authorized operators.
- Demonstrate zero PTT writes, no control of transmit hardware, and no unattended public transcript publication.

## Common gates

| ID | Test | Required outcome |
|---|---|---|
| C01 | Validate six example events; mutate required field, event type and version | Good fixtures pass, invalid inputs rejected with reason |
| C02 | Import or publish identical event ID three times | One event in persistent store; no repeated side effect |
| C03 | Shut down external source and restart service while offline | Local data retained, stale/degraded state visible, bounded retries |
| C04 | Reconnect and reconcile from backed-up outbox | All committed events available, deduplicated, missing references resolved |
| C05 | Kill process mid-write and reopen storage | No corrupt committed events; partial artifacts quarantined; recovery logged |
| C06 | Load different area ID, county list and time zone | No code changes required; UTC timestamps preserved; config validated |
| C07 | Attempt unauthorized access to restricted data and actions | Access denied and audited; no leakage to public view |
| C08 | Import synthetic exercise and real-like fixtures together | Exercise clearly labeled and excluded from live actions |
| C09 | Fill storage to configured threshold | Degraded health, controlled retention/ingest behavior, no silent loss |
| C10 | Restore a backup to separate clean test environment | Event counts, IDs, evidence links and configuration checked |
| C11 | Run after dependencies/models have been cached with internet blocked | Local functionality continues; network dependencies explicitly stale/offline |
| C12 | Run continuously 24 hours in test mode | Record CPU/RAM, disk growth, backlog, restart count, errors; no unexplained loss |

## Test record template

| Case | Date UTC | Build / host | Fixture or test setup | Observed result | Pass/fail | Evidence / follow-up |
|---|---|---|---|---|---|---|
| C01 | | | | | | |
