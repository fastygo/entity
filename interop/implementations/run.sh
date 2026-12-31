#!/usr/bin/env bash
# Build a model adapter from an implementation checkout and run the Python
# conformance harness (tools/check.py --model-adapter) against it.
# Usage: interop/implementations/run.sh <server|laravel-starter|rust-starter> <checkout> <sqlite|postgres>
set -euo pipefail

kind=$1
impl=$(cd "$2" && pwd)
engine=$3
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

echo "implementation: $kind"
echo "implementation commit: $(git -C "$impl" rev-parse HEAD)"
echo "entity commit: $(git -C "$root" rev-parse HEAD)"
echo "engine: $engine"

case $kind in
  server | laravel-starter)
    mkdir -p "$impl/conformadapter"
    cp "$here/$kind.go" "$impl/conformadapter/main.go"
    (cd "$impl" && go build -mod=readonly -o "$out/adapter" ./conformadapter)
    rm -rf "$impl/conformadapter"
    site=$out/site
    if [ "$kind" = laravel-starter ]; then
      (cd "$impl" && go build -mod=readonly -o "$site" .)
    fi
    ;;
  rust-starter)
    mkdir -p "$out/adapter-src/src"
    cp "$here/rust-starter.rs" "$out/adapter-src/src/main.rs"
    cat > "$out/adapter-src/Cargo.toml" <<EOF
[package]
name = "conform-adapter"
version = "0.0.0"
edition = "2024"
publish = false

[dependencies]
entity = { package = "fasty-entity", path = "$impl/crates/entity" }
serde_json = "1"
EOF
    features=()
    [ "$engine" = postgres ] && features=(--features postgres)
    (cd "$impl" && cargo build --locked --bin site "${features[@]}")
    cp "$impl/Cargo.lock" "$out/adapter-src/Cargo.lock" 2>/dev/null || true
    (cd "$out/adapter-src" && cargo build)
    cp "$out/adapter-src/target/debug/conform-adapter" "$out/adapter"
    site=$impl/target/debug/site
    ;;
  *)
    echo "unknown implementation: $kind" >&2
    exit 2
    ;;
esac

cd "$root"
python3 tools/check.py --model-adapter "$out/adapter" $([ "$engine" = postgres ] && echo --postgres)

# Starters also expose the embedded starter-cms model through their CLI.
if [ "$kind" != server ]; then
  model=examples/v3/cabinets/starter-cms.entity.json
  work=$(mktemp -d)
  export CACHE_STORE=memory APP_ENV=local
  if [ "$engine" = postgres ]; then
    export DB_CONNECTION=postgres DATABASE_URL=$ENTITY_IMPL_DSN
  else
    unset DATABASE_URL
    export DB_CONNECTION=sqlite
  fi
  cd "$work"
  want=$(python3 "$root/tools/entity.py" --fingerprint "$root/$model")
  got=$("$site" entity:fingerprint | tr -d '[:space:]')
  echo "fingerprint: implementation $got, reference $want"
  [ "$got" = "$want" ]
  "$site" migrate --force >/dev/null
  "$site" entity:bind | python3 -c 'import json,sys; r=json.load(sys.stdin); print("bind:", json.dumps(r)); sys.exit(0 if r["ok"] else 1)'
  python3 "$root/tools/entity.py" --sql "$engine" "$root/$model" > reference.sql
  "$site" entity:ddl "$engine" > implementation.sql
  # Ignore trailing blank lines only.
  python3 - reference.sql implementation.sql <<'PY'
import sys
from pathlib import Path
for name in sys.argv[1:]:
    path = Path(name)
    path.write_text(path.read_text().rstrip() + "\n")
PY
  if diff -u reference.sql implementation.sql; then
    echo "DDL $engine: identical"
  else
    echo "DDL $engine: differs from tools/entity.py --sql $engine (see diff above)"
    exit 1
  fi
  cd "$root"
  rm -rf "$work"
fi
