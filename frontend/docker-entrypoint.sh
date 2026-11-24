#!/bin/sh
set -eu

LOCK_HASH="$(sha256sum package.json package-lock.json | sha256sum | cut -d ' ' -f1)"
STORED_HASH="$(cat node_modules/.package-lock-hash 2>/dev/null || true)"

if [ "$LOCK_HASH" != "$STORED_HASH" ]; then
  echo "Dependencies changed. Installing..."
  npm ci
  printf '%s\n' "$LOCK_HASH" > node_modules/.package-lock-hash
else
  echo "Dependencies up to date."
fi

exec npm run dev -- --host 0.0.0.0 --port 80