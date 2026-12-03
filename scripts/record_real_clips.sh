#!/usr/bin/env bash
# Benchmark/tuning clips: two CC BY 3.0 Wikimedia videos, tracked into ./clips/*.npz (gitignored).
# Not committed: the repo is public and these are other people's videos.
#   squat.webm  "Squat - exercise demonstration video" by FitnessScape
#   jacks.webm  "Jumping Jacks" by Paul Sandburg Fitness
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p clips
"$here/fetch_clips.sh"
for c in squat jacks; do
  python -m bodypad.cli record "clips/$c.webm" "clips/$c.npz"
done
