# Runtime status contract correction (source only)

The signed v0.2.1 distribution at source commit 4d04740714a29d58e3aaf78f5c3adb2c957bce11 reports the historical development version 0.1.0-dev2 and signed_intents=false, even though its read-only signed-control CLI works. The status command now reports the package version from hashburst_node.__version__ and advertises the implemented signed-intent capability. This is a runtime feature, not proof of enrollment, worker binding, or authority to apply configuration changes. production_apply remains false; all other capabilities, identity semantics, and safety flags are unchanged.

The regression exercises the CLI with disposable identities, verifies read-only signed ACK and a validly signed production-apply denial, and checks that invalid status requests do not create or alter identity state.

This branch does not modify the existing signed archive, tag, release policy, or release signing payload. A subsequent officially versioned and signed distribution and installer lock reconciliation are required before closing NODE_RUNTIME_STATUS_VERSION_CONSISTENCY on a released artifact. No distribution or production apply is authorized by this source correction.
