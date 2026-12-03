#!/usr/bin/env bash
# Download the two CC BY 3.0 source videos into ./clips and verify their sha256.
set -euo pipefail
mkdir -p clips
UA="bodypad/0.1 (https://github.com/kvnloo/bodypad)"
get() { # name url sha256
  curl -fsSL -A "$UA" -o "clips/$1" "$2"
  echo "$3  clips/$1" | sha256sum -c -
}
get squat.webm https://upload.wikimedia.org/wikipedia/commons/5/5c/Squat_-_exercise_demonstration_video.webm \
  2440985661c3533a4ce78472b0f4577dbdf023aff3f8f9a225bbb5ff8071b1e9
get jacks.webm https://upload.wikimedia.org/wikipedia/commons/f/f1/Jumping_Jacks-GcfADxQr0kI.webm \
  b0f95f3e281ed3f6ecd5294cc1d3dd5ed55d9606cda7a69d55195ee7187cb11b
