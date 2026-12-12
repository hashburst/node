# v0.2.0-rc1 conformance matrix

Tagging and production deployment are forbidden at R6D. R6D is local candidate materialization only. RC2 remains an immutable fail-closed regression baseline.

| Gate | Requirement | Mandatory |
|---|---|---|
| Identity | Node software identity is exactly `0.2.0-rc1` | yes |
| RC2 regression | existing source suite remains green | yes |
| RC2 regression | 15 controlled-exploration adversarial tests remain green | yes |
| RC2 regression | `tools/rc2_gate.py` remains PASS and RC2 artifacts remain unchanged | yes |
| R6B contract | permanent APPLY contract RED tests become GREEN | yes |
| R6C adversarial | permanent APPLY adversarial suite is GREEN | yes |
| R6C ownership | permanent APPLY implementation is Node-owned and separate from `exploration.py` | yes |
| Authorization | intent is signed, target-bound and expiring | yes |
| Authorization | proposal binding is mandatory | yes |
| Anti-replay | persistent replay rejection occurs before provider side effect | yes |
| Binding | local provider/worker binding is mandatory | yes |
| Recovery | exact pre-state is captured before apply | yes |
| Verification | applied state is verified | yes |
| Recovery | failed apply/verification rolls back and verifies restoration | yes |
| Receipt | terminal result is Node-signed and binds operation evidence | yes |
| Security | arbitrary shell, controller executable paths and arbitrary URLs are denied | yes |
| Policy | production APPLY must be explicit and is never inferred | yes |
| Release | permanent APPLY capability is present | yes |
| Release | `mainnet=false` | yes |
| Release | `production_deployment=false` | yes |
| Release | `real_apply_authorized=false` | yes |
| Promotion | R6E/R6F/R6G/R6H remain mandatory | yes |
