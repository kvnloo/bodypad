# bodypad

Camera body tracking -> virtual controller state. Walk in place, lean, punch, aim with a finger gun;
bodypad turns that into stick and button state and sends it to whatever plays the game. It remaps to a
controller. It is not a game mod and has no game-specific code.

```
camera -> MediaPipe pose+hands -> IntentEngine -> profile -> PadState -> UDP (wire v1) -> adapter
                                   (smoothed intents)  (TOML)                            ├─ chiaki-ng   PS5 Remote Play
                                                                                         ├─ Greenlight  Xbox Remote Play
                                                                                         └─ tester/HUD  debug
```

Prior art, reference only (GPL-3, nothing copied): [PosePIE](https://github.com/tegtmeier-inkubator/PosePIE),
[Gamebody](https://github.com/everythingishacked/Gamebody). They map poses to keys or a virtual gamepad on
a PC. bodypad's difference is the consoles: it feeds the Remote Play clients directly, with no drivers.

## Gestures

| Intent | How you do it |
|---|---|
| move | walk in place (cadence sets stick, fast = sprint), lean left/right to strafe, lean back to reverse |
| look | turn your head (or `look_source = "torso"`) |
| aim | finger gun: index out, other fingers curled (no hands in view: arm straight at the camera) |
| fire | thumb drop while aiming |
| melee | punch at the camera |
| jump | both hands above your head |
| crouch | squat |
| enter vehicle | hold a steering-wheel pose 0.5 s |

Neutral posture calibrates from the first 20 tracked frames. Every threshold is in
`bodypad/profile.py` (`Tuning`) and overridable per game in the profile TOML.
Profiles: `bodypad/profiles/gta6.toml` binds intents to pad targets. **The GTA 6 layout is an assumption**
(GTA V's on-foot PlayStation scheme). Check it against the game's controller settings.

## Run

```
uv pip install -e '.[vision,dev]'
pytest                                              # synthetic clip, all adapters
bodypad tester                                      # terminal pad viewer (UDP :9944)
bodypad run cam:0 --udp 127.0.0.1:9944 --hud out/hud.mp4   # live camera -> pad; HUD renders to a file
bodypad run clip.mp4 --loopback --report report.json       # a video file, with latency report
bodypad record clip.mp4 clip.npz                    # save landmarks for replay
bodypad adapters tests/clips/synthetic.npz          # one clip through every adapter receiver
```

The HUD writes a video. bodypad never opens a window, so it cannot take focus from your game.
Camera input on a Mac needs the usual camera permission; a phone works through DroidCam/camhub.

## Adapters

All adapters read [wire v1](docs/wire.md): 32-byte UDP datagram, PlayStation-named buttons in chiaki-ng's
bit order, int16 sticks, uint8 triggers, idle after 250 ms of silence.

- **PS5, `adapters/chiaki-ng`**: a new input source in chiaki-ng. `apply.sh /path/to/chiaki-ng` adds
  `BodypadInput` (a `QUdpSocket`) and ORs its state next to keyboard and controller state.
  Start chiaki-ng with `BODYPAD_UDP_PORT=9944`. Off by default. Binds 127.0.0.1.
- **Xbox, `adapters/greenlight`**: a preload for [Greenlight](https://github.com/unknownskl/greenlight)
  (MIT, Electron, xCloud and Xbox home streaming). It receives the same UDP and makes a standard-mapped
  virtual pad appear in `navigator.getGamepads()`, which is what Greenlight's player reads. No ViGEm,
  no drivers, same `BODYPAD_UDP_PORT`. `apply.sh /path/to/greenlight`.
  Greenlight streams from a console on the home network, so this is the Xbox Remote Play route. The Windows
  Xbox app + ViGEmBus fallback was not needed.

Any other consumer (a PC virtual-gamepad driver, a test harness) only has to parse wire v1.

## Latency

Measured on a 4-vCPU AMD EPYC Linux sandbox, CPU only, MediaPipe pose lite + hands, 1162-frame
1080p30 clip (jumping jacks), image handed to the pipeline -> UDP datagram decoded by a receiver on loopback.
Camera exposure and USB/DroidCam transport are before the clock starts and are not in these numbers.

| Stage | p50 | p95 |
|---|---|---|
| pose + hands (MediaPipe) | 14.5 ms | 18.6 ms |
| intent + profile map | 0.18 ms | 0.27 ms |
| UDP send | 0.06 ms | 0.07 ms |
| **image -> pad state sent** | **14.8 ms** | **18.9 ms** |
| image -> decoded by receiver | 14.8 ms | 18.9 ms |

Pose inference is ~98% of the time. Everything after it costs about 0.3 ms.

Same synthetic clip (222 frames, scripted walk/lean/jump/crouch, no pose stage) through each adapter's
receiver code. All three decode every packet to exactly the state that was sent. Capture -> decoded on loopback,
one run of three (the others are within 0.02 ms):

| Receiver | what it is | p50 | p95 |
|---|---|---|---|
| python | in-process tester | 0.05 ms | 0.10 ms |
| chiaki-ng | the C parser the Qt adapter compiles in | 0.05 ms | 0.09 ms |
| greenlight | the Node parser the preload uses | 0.05 ms | 0.13 ms |

Not measured: the Mac Studio (the numbers above are a Linux box), real cameras, and everything after the
UDP hop (Remote Play's own encode, network and decode, normally tens of ms). A rough end-to-end budget for
a 30 fps camera is one frame of exposure and transport (~33 ms, inferred) + ~15-19 ms here + Remote Play.

## Known limits

Read before trusting a gesture.

- **Only synthetic poses test aim, fire, punch and steering wheel.** The tests drive hand-built skeletons.
  No real-person clip of those gestures exists in the repo, so thresholds for them are guesses.
- **Punch false positives.** On a real jumping-jack clip, ~14% of frames read as a punch even after
  requiring forward motion, elbow bend, reach and chest height. MediaPipe wrist depth is noisy.
  `tests/test_real_clips.py` carries this as a strict xfail.
- **Real clips are not committed.** The repo is public and the sources are CC BY videos of strangers.
  `scripts/record_real_clips.sh` fetches and tracks them locally. Committed tests use a synthetic clip
  (`tests/make_clip.py`).
- **Squat clip** tracks only 97 of 213 frames (legs leave the frame), so crouch is checked on 21 frames.
- The chiaki-ng Qt code was **not compiled** (no Qt toolchain here); the C parser it uses is tested. The Greenlight
  hook is tested in Node against a fake page, not inside Electron.
- No live console test: needs the console model and Remote Play setup (see PR description).
