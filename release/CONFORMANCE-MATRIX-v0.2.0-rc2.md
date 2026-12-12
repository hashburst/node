# HashBurst Node v0.2.0-rc2 Conformance Matrix

This release candidate integrates the post-v0.2.0-rc1 permanent-apply provider
boundary while remaining fail-closed for production deployment.

| Boundary | Requirement |
|---|---|
| Historical RC2 | Immutable and regression-green |
| Permanent APPLY | Signed intent, anti-replay, pre-state, verify, rollback, signed receipt |
| cpuminer adapter | `cpuminer-systemd-v1` explicitly allowlisted |
| Service unit | Fixed `cpuminer.service` only |
| systemctl | Fixed `/usr/bin/systemctl` argv only |
| Shell / arbitrary command | Forbidden |
| Controller-supplied path / URL / unit | Forbidden |
| Real apply | Not authorized in rc2 release acceptance |
| Canary | Not executed by release acceptance |
