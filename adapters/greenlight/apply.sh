#!/usr/bin/env bash
# Apply the bodypad input source to a Greenlight (unknownskl/greenlight, MIT) checkout.
# usage: apply.sh /path/to/greenlight    (idempotent)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tree="${1:?usage: apply.sh /path/to/greenlight}"
main="$tree/packages/desktop/main"
test -f "$main/preload.ts" || { echo "not a Greenlight tree: $tree" >&2; exit 2; }

cp "$here/bodypad-wire.js" "$here/bodypad-hook.js" "$here/bodypad-preload.js" "$main/"
if ! grep -q "bodypad-preload" "$main/preload.ts"; then
  # first line, so the hook is in place before the renderer asks for gamepads
  { echo "require('./bodypad-preload')"; cat "$main/preload.ts"; } > "$main/preload.ts.new"
  mv "$main/preload.ts.new" "$main/preload.ts"
fi
echo "bodypad input source applied"
