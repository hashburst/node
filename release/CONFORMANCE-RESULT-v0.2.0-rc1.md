# v0.2.0-rc1 local conformance record

Status: LOCAL CANDIDATE - R6D validation required
Date: 2026-12-11

Base commit: `7ad3d89c6b3d4777b52e3b43faacc002fb169876`

## Scope

This candidate introduces the Node-owned authenticated permanent APPLY capability as a new capability boundary. It does not authorize real APPLY, production deployment, mainnet promotion, tagging or release publication.

The historical v0.1.0-rc2 release line and its fail-closed controlled-exploration policy remain unchanged.

## Required local evidence

- R6B contract tests GREEN
- R6C adversarial tests GREEN
- existing source baseline GREEN
- existing RC2 adversarial baseline GREEN
- RC2 static release gate PASS
- v0.2.0-rc1 static release gate PASS
- R6C runtime byte identity preserved
- RC2 release artifacts byte-identical to base
- no arbitrary shell, controller executable path or arbitrary URL surface
- `mainnet=false`
- `production_deployment=false`
- `real_apply_authorized=false`

R6E is required for CI and deterministic release-candidate provenance. R6F is required for signing and release artifact acceptance. R6G and R6H are required before any production authorization.
