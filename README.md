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
# BODYPAD_CHIAKI_SRC=/path/to/patched/chiaki-ng also runs the real Qt adapter (needs Qt6 + cmake)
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

Verified, not assumed (macOS, Mac Studio):

- **chiaki-ng**: `apply.sh` applies to kvnloo/chiaki-ng `main`, and the full GUI links (`chiaki.app`, Qt 6.12,
  Ninja). The real `BodypadInput` also runs in a bare Qt event loop (`adapters/chiaki-ng/test`), and the
  recorded clip through it comes out identical (`bodypad adapters`, receiver `chiaki-ng-qt`). Not done: a
  running stream. `BodypadInput` is created per `StreamSession`, so it only exists once a console session
  starts, and there is no console here.
  Branch: [kvnloo/chiaki-ng `bodypad-input`](https://github.com/kvnloo/chiaki-ng/tree/bodypad-input).
- **Greenlight**: `adapters/greenlight/test/run-electron.sh` applies the patch, builds with nextron, and loads
  the built `app/preload.js` into real Electron (hidden window, no focus). Asserts the pad stays hidden until
  the first packet, shows as a `standard` pad with the right buttons and sticks, and idles after 250 ms.
  An earlier design (CommonJS `require` plus `module.exports` in the hook files) built fine but threw at
  preload time in Electron (`ES Modules may not assign module.exports`), and babel would have rewritten the
  stringified hook; it is now an ESM import plus a hook string generated by `apply.sh`.
  Branch: [kvnloo/greenlight-1 `bodypad-input`](https://github.com/kvnloo/greenlight-1/tree/bodypad-input).
  Not done: a real Xbox stream (no console, and signing in to Xbox is Kevin's).

### Licenses

The repo is MIT (`LICENSE`). `adapters/chiaki-ng/bodypadinput.*` and its probe are built into chiaki-ng, which
is AGPL-3.0-only with an OpenSSL exception, so those files carry `LicenseRef-AGPL-3.0-only-OpenSSL` and the
license texts sit in `adapters/chiaki-ng/LICENSES`. `bodypad_wire.h` and the Greenlight files are MIT
(Greenlight is MIT). A chiaki-ng build that includes the adapter is AGPL.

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

Same clip and sha256 on the Mac Studio (Apple silicon, CPU only, MediaPipe pose lite + hands, 1162 frames,
`bodypad run jacks.webm --loopback`):

| Stage | p50 | p95 |
|---|---|---|
| pose + hands (MediaPipe) | 12.1 ms | 16.6 ms |
| intent + profile map | 0.09 ms | 0.14 ms |
| UDP send | 0.036 ms | 0.050 ms |
| **image -> pad state sent** | **12.2 ms** | **16.7 ms** |
| image -> decoded by receiver | 12.3 ms | 16.7 ms |

Pose inference is ~99% of the time on both machines. Everything after it costs about 0.3 ms.

Same synthetic clip (222 frames, scripted walk/lean/jump/crouch, no pose stage) through each adapter's
receiver code, on the Mac Studio. All four receivers get exactly the state that was sent. Capture -> decoded on
loopback (the wire clock is shared on one host; the Qt probe reports states only, so it has no latency):

| Receiver | what it is | p50 | p95 |
|---|---|---|---|
| python | in-process tester | 0.15 ms | 0.24 ms |
| chiaki-ng | the C parser the Qt adapter compiles in | 0.15 ms | 0.26 ms |
| greenlight | the Node parser the preload uses | 0.19 ms | 0.28 ms |
| chiaki-ng-qt | the real `BodypadInput` (QUdpSocket) | n/a | n/a |

Not measured: real cameras, and everything after the UDP hop (Remote Play's own encode, network and decode,
normally tens of ms). A rough end-to-end budget for a 30 fps camera is one frame of exposure and transport
(~33 ms, inferred) + ~12-17 ms here + Remote Play.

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
- Both adapters are compiled/run on a Mac (chiaki-ng links, the Greenlight bundle runs in Electron), but neither
  has carried a real console stream.
- No live console test: needs the console model and Remote Play setup (see PR description).
