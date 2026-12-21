# Node v0.2.2 technical distribution

The distribution scope is independent of individual stakeholder onboarding,
credential rotation, payout authorization and governance. Those remain
operation-level controls; public distribution does not authorize them.
Automatic production apply and production apply eligibility remain disabled.

The accepted candidate is `f8e0734ed877d9187b15cf3bfe85cd3c40eb29b5`.
[Candidate CI](https://github.com/hashburst/node/actions/runs/50025574574)
verified the signed predecessor, isolated real upgrade and rollback, identity
and anti-replay preservation, real status consistency and official AI1 shadow.
This does not certify productive mining or a live user's ownership.

The technical workflow verifies the exact candidate CI and immutable package
contents, then builds and compares unsigned packages. It does not sign, publish,
deploy or activate them. The packaged policy authorizes technical distribution
only after verification of the official detached Ed25519 signature against the
existing pinned release key. An unpublished signable artifact is not a release.
The Installer continues to consume the official predecessor until its lock,
signature verification and runtime adapter are reconciled to the signed
successor.
