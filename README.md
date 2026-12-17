# ARESRadioBot

**Receive-only amateur radio monitoring and transcription**

Status: Phase 0 repository scaffold and fixture review. The [Phase 0 record](docs/PHASE_0.md) lists the design decisions, fixture evidence, and receiver checks that remain open.

Capture authorized amateur radio monitoring traffic, decode supported modes, preserve evidence and provide searchable local activity records. Begin with a single local FM channel on existing Linux hardware.

## Features and boundaries
- FM/SSB speech transcription; CW decoding; AX.25, APRS and JS8Call receive integrations.
- Receiver health, timestamped recordings, raw transcript, callsign candidates, signal metrics and search.
- Multi-channel SDR reception and distributed receive-only nodes, with configurable frequencies and mode.
- Do not transmit, drive PTT, decrypt traffic or attempt to intercept protected/private communications. Receive-only by design; verify lawful recording and redistribution policies before deployment.

## Architecture
```text
Radio or SDR → audio/IQ adapter → squelch/VAD and segmentation → recorder → local decoder queue → SQLite + private evidence → dashboard / MQTT
```
Runs independently; sibling projects exchange versioned events. Refer to [technical architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md), [acceptance criteria](docs/ACCEPTANCE_CRITERIA.md) and [shared contract](shared/CONTRACT.md).

## Getting started

1. Open the `ares-radiobot` checkout. The suggested GitHub repository name is `ares-radiobot`, with private visibility for the initial pilot.
2. Create a ChatGPT Project with the same name; copy [project instructions](CHATGPT_PROJECT_INSTRUCTIONS.md) into project settings and upload the reference files.
3. Review `config.example.yaml` before connecting actual data sources or hardware.
4. Validate the shared examples locally on Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python tests/validate_events.py
```
Install dependencies while connected or prepare an offline wheelhouse for your platform. Once installed, validation does not require Internet. This command tests the wire schema, not a working bot.
5. Review the [synthetic audio fixtures](tests/fixtures/audio/README.md) and confirm the reference receiver and capture endpoint before the Phase 1 device tests.

## Project organization
```text
CHATGPT_PROJECT_INSTRUCTIONS.md
README.md
config.example.yaml
docs/ARCHITECTURE.md
docs/ROADMAP.md
docs/ACCEPTANCE_CRITERIA.md
docs/PHASE_0.md
shared/event.schema.json
shared/examples/*.json
shared/CONTRACT.md
shared/SHA256SUMS
tests/validate_events.py
tests/fixtures/audio/
src/ares_radiobot/
deploy/
.github/workflows/validate-contract.yml
requirements-dev.txt
.gitignore
```

## Operational disclaimer
Experimental ARES support tool, not an official ARRL or NWS product. No affiliation implied. Does not replace official warnings, emergency services or net control. Confirm policy and legal requirements before live monitoring, recording or redistribution. Choose a software license and review dependencies/third-party data terms before publishing. No license has been chosen on your behalf.
