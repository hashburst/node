#!/bin/sh
set -eu

ROOT=${1:-/opt/hashburst}
STATE=${HB_NODE_STATE:-/var/lib/hashburst/node}
REL="$ROOT/releases/v0.2.2"

test "$(id -u)" -eq 0 || {
    echo "root required" >&2
    exit 2
}

test -f release/production-policy-v0.2.2.json || {
    echo "production policy missing" >&2
    exit 3
}

MODE=${2:-}
[ "$#" -le 2 ] || { echo "unexpected installer arguments" >&2; exit 2; }
[ -z "$MODE" ] || [ "$MODE" = "--isolated-candidate" ] || { echo "unexpected install mode" >&2; exit 2; }

python3 -I - "$ROOT" "$STATE" "$MODE" <<'PY'
import json
import os
import socket
import stat
import sys
from pathlib import Path

root, state, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
with open("release/production-policy-v0.2.2.json", "r", encoding="utf-8") as f:
    d = json.load(f)

def expect(key, value):
    if type(d.get(key)) is not type(value) or d[key] != value:
        raise SystemExit("policy rejected: " + key)

expect("schema", "hashburst-node-production-policy-v1")
expect("release", "v0.2.2")
expect("predecessor", "v0.2.1")
expect("production_apply_eligible", False)
expect("automatic_production_apply", False)
expect("publication_requires_verified_signature", True)

if mode == "--isolated-candidate":
    # The unsigned candidate can exercise the same installer transaction
    # only in a private acceptance root with no external interfaces.
    expect("release_status", "candidate")
    expect("r6h_decision", "HOLD")
    expect("capability_validated", False)
    expect("public_distribution_authorized", False)
    sandbox = root.parent
    if (os.geteuid() != 0 or socket.if_nameindex() != [(1, "lo")]
        or not root.is_absolute() or sandbox.parent != Path("/tmp")
        or not sandbox.name.startswith("hb-node-v022-acceptance-")
        or sandbox.resolve(strict=True) != sandbox or sandbox.stat().st_uid != 0
        or stat.S_IMODE(sandbox.stat().st_mode) != 0o700
        or root != sandbox/"runtime" or state != sandbox/"state"
        or root.resolve() != root or state.resolve() != state
        or Path.cwd().resolve() != sandbox/"candidate"/"HashBurst-Node-v0.2.2"):
        raise SystemExit("isolated candidate boundary rejected")
    for tree in (root, state):
        for member in tree.rglob("*"):
            if member.is_symlink():
                if (member != root/"current"
                    or member.resolve(strict=True) != root/"releases/v0.2.1"):
                    raise SystemExit("isolated candidate symlink rejected")
            elif not member.is_file() and not member.is_dir():
                raise SystemExit("isolated candidate special file rejected")
else:
    expect("release_status", "accepted")
    expect("r6h_decision", "PROMOTE")
    expect("capability_validated", True)
    if type(d.get("public_distribution_authorized")) is not bool:
        raise SystemExit("policy rejected: public_distribution_authorized")
PY

mkdir -p \
    "$ROOT/releases" \
    "$STATE/control" \
    "$STATE/exploration"

test ! -e "$REL" || {
    echo "release already installed" >&2
    exit 4
}

mkdir "$REL"

# Executable release is immutable-by-directory and separate from persistent state.
cp -a hb_node.py src config schemas release "$REL/"

ln -sfn "$REL" "$ROOT/current.next"

if [ -L "$ROOT/current" ]; then
    readlink "$ROOT/current" > "$ROOT/previous-release"
fi

mv -Tf "$ROOT/current.next" "$ROOT/current"

echo "Installed v0.2.2 executable release; persistent identity, anti-replay and exploration recovery state untouched at $STATE"
