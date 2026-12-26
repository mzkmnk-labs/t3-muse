# t3-muse launch film

A dark-mode request travels from Muse to T3 Code and back. The chat is an
animated example based on the portfolio's Muse phone. It shows a user granting
permission to run tests and assumes [Gadget notifications](../docs/gadget-notifications.md)
are enabled. Rendering never connects to a real account.

| Cut | Master | Cover |
| --- | --- | --- |
| 1920 × 1080 | [Landscape](output/t3-muse-landscape.mp4) | [PNG](output/t3-muse-landscape.png) |
| 1080 × 1920 | [Vertical](output/t3-muse-vertical.mp4) | [PNG](output/t3-muse-vertical.png) |

Each cut is 13 seconds at 60 fps, with H.264 video and 48 kHz stereo AAC.
Vertical uses a separate layout. Both cuts share the same soundtrack and
timing. The film is independent of the npm installer.

## Edit

| Frames at 60 fps | Action | Source |
| --- | --- | --- |
| 0–59 | Lou, keyboard, halftone and badge | [sequences.mjs](sequences.mjs) |
| 60–119 | Four words, 15 frames each | [sequences.mjs](sequences.mjs) |
| 120–179 | A paper plane flies through clouds | [art.mjs](art.mjs), [sequences.mjs](sequences.mjs) |
| 180–539 | Dispatch, permission and completion, two seconds each | [phone.mjs](phone.mjs) |
| 540–629 | Bell, check, key and Lou | [sequences.mjs](sequences.mjs) |
| 630–779 | Wordmark, positioning line and repo | [sequences.mjs](sequences.mjs) |

[studio.py](studio.py) creates the models, lights and camera in Blender.
[render.mjs](render.mjs) composites the turntables, applies motion blur within
cuts and sends frames to FFmpeg. The cover uses the end composition without
film grain. [mix.py](mix.py) synthesizes and positions Foley by frame.
At 120 BPM each beat spans 30 frames. The first reply lands at frame 209,
the approval at 329, and the logo accent at 630.

## Rebuild

Run these commands from this directory. The masters used Node 24, Python
3.14, Blender 5.2 LTS and FFmpeg 9 with libx264, AAC and ffprobe. Blender uses
its bundled Python. Set `BLENDER` to the executable path when needed.

```sh
npm ci
python3 -m venv build/venv
build/venv/bin/python -m pip install -r requirements.txt
build/venv/bin/python fonts.py
build/venv/bin/python mix.py
BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
"$BLENDER" --background --factory-startup --python-exit-code 1 --python studio.py
npm run render
npm run verify
```

To check framing quickly before the full Cycles pass, run the Blender command
with `-- proof` appended, then `node render.mjs --proof 8 184 338 708`.
Add `--tall` for portrait. Frame numbers select stills under `build/` and
leave the masters intact. Proofs use three poses per object where full
renders are missing.

The full Blender pass reuses PNGs in `build/plates/`. After editing a model
move its cached frames out of that directory and repeat the Blender command.
Append `-- lou` to render only Lou, or use `key`, `cloud`, `bell`, `check` or
`decision`. The approval coin shares the check mesh. Refresh both when editing
the check. For edits to the chat or timing, reuse the plates and rerun
`npm run render`. For covers alone, run `npm run covers`.

## Materials

- The Lou inlay and avatar, DM Sans, palette, phone proportions and closing
  line come from the t3-muse landing page in the portfolio at
  `fa4ba8836cc9d5d1be01d56e93c54c27875f9a25`. The font carries its
  [SIL Open Font License](assets/OFL.txt).
- The film uses newly modeled geometry, hand-drawn interface controls and
  original motion. No promo footage or private messages are included.
- [flight.wav](assets/flight.wav) is the original instrumental generated for
  this edit with OpenAI Sound. It is the dry music stem. The mix script writes
  separate effects and mix files under `build/` so the music can be replaced
  independently with a 13-second stereo 48 kHz 16-bit PCM WAV.
