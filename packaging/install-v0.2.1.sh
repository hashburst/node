#!/bin/sh
set -eu

ROOT=${1:-/opt/hashburst}
STATE=${HB_NODE_STATE:-/var/lib/hashburst/node}
REL="$ROOT/releases/v0.2.1"

test "$(id -u)" -eq 0 || {
    echo "root required" >&2
    exit 2
}

test -f release/production-policy-v0.2.1.json || {
    echo "production policy missing" >&2
    exit 3
}

python3 -I - <<'PY'
import json

with open("release/production-policy-v0.2.1.json", "r", encoding="utf-8") as f:
    d = json.load(f)

if not (d["release_status"] == "accepted"):
    raise SystemExit("policy rejected: release_status")
if not (d["schema"] == "hashburst-node-production-policy-v1"):
    raise SystemExit("policy rejected: schema")
if not (d["release"] == "v0.2.1"):
    raise SystemExit("policy rejected: release")
if not (d["r6h_decision"] == "PROMOTE"):
    raise SystemExit("policy rejected: r6h_decision")
if not (d["capability_validated"] is True):
    raise SystemExit("policy rejected: capability_validated")
if not (d["production_apply_eligible"] is False):
    raise SystemExit("policy rejected: production_apply_eligible")

# Final package installation must never imply unattended permanent APPLY.
if not (d["automatic_production_apply"] is False):
    raise SystemExit("policy rejected: automatic_production_apply")

# Publication authorization is enforced by the publication pipeline, not local installation.
if type(d["public_distribution_authorized"]) is not bool:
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

echo "Installed v0.2.1 executable release; persistent identity, anti-replay and exploration recovery state untouched at $STATE"
