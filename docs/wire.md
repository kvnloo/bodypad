# Wire format v1 (bodypad -> receiver)

One UDP datagram per frame, 32 bytes, little-endian. Fire and forget: the receiver keeps the latest
state, so a lost packet costs one frame. Receivers must idle the pad if no packet arrives for 250 ms.

| Offset | Type | Field |
|---|---|---|
| 0 | `char[4]` | magic `BPD1` |
| 4 | `u32` | `seq`, wraps |
| 8 | `u64` | `t_capture_ns`, sender's monotonic clock (Linux CLOCK_MONOTONIC, macOS CLOCK_MONOTONIC_RAW); only comparable on the same host |
| 16 | `u32` | `buttons`, bits below |
| 20 | `i16` | `left_x`, +right |
| 22 | `i16` | `left_y`, +down (pushing forward is negative) |
| 24 | `i16` | `right_x` |
| 26 | `i16` | `right_y` |
| 28 | `u8` | `l2` analog |
| 29 | `u8` | `r2` analog |
| 30 | `u8[2]` | padding |

Axes use -32767..32767. Button bits equal chiaki-ng `ChiakiControllerButton` so the chiaki-ng
adapter copies them straight into `ChiakiControllerState.buttons`:

`cross 1<<0, circle 1<<1, square 1<<2, triangle 1<<3, dpad_left 1<<4, dpad_right 1<<5, dpad_up 1<<6,
dpad_down 1<<7, l1 1<<8, r1 1<<9, l3 1<<10, r3 1<<11, options 1<<12, share 1<<13, touchpad 1<<14, ps 1<<15`

L2/R2 are not button bits; they travel as the analog bytes.

Reference implementations: `bodypad/gamepad.py` (Python) and
`adapters/chiaki-ng/bodypad_wire.h` (C, no dependencies).
