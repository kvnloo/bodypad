#!/usr/bin/env bash
# Apply the adapter to a Greenlight checkout (dependencies already installed), build it with nextron, and
# run the built preload inside real Electron. usage: run-electron.sh /path/to/greenlight
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
gl="$(cd "${1:?usage: run-electron.sh /path/to/greenlight}" && pwd)"
bash "$here/../apply.sh" "$gl"
( cd "$gl/packages/desktop" && CI=true npx nextron build --no-pack )
export BODYPAD_UDP_PORT="${BODYPAD_UDP_PORT:-9944}"
"$gl/node_modules/electron/dist/Electron.app/Contents/MacOS/Electron" "$here/electron" "$gl/packages/desktop/app/preload.js"
