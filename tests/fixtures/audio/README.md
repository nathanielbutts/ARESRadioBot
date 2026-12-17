# Synthetic FM input fixtures

Both WAVs are 16 kHz mono PCM16 and are exercise data. No RF, live audio, or actual traffic was used. Playback is local only. The companion manifest lists SHA-256 digests and zero-based frame intervals with exclusive ends. Divide frames by 16,000 to obtain seconds.

| WAV | Content | Intended Phase 1 check |
|---|---|---|
| `fm-exercise.wav` | FFmpeg/libflite synthesized speech ("Exercise audio check one" and "Exercise audio check two") with generated quiet intervals and tail hiss | Expect two activity segments with both phrases intact and no third trigger from the tail. |
| `fm-carrier-proxy.wav` | Generated low-level noise and a four-second 320 Hz tone | Use a short test hard limit to check bounded segmentation if the gate opens. If using speech-only gating, check that the tone produces no speech trigger. |

Quiet and tail hiss are seeded pseudorandom samples. The tone is a sustained non-speech input, not an RF carrier recording. These short files cannot establish the 20-transmission or ten-minute criteria.
