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
The v2.2.3 Installer includes the official Node v0.2.2 archive.

## After publication

The [v0.2.2 release](https://github.com/hashburst/node/releases/tag/v0.2.2)
is bound to `2a92da168bd64a274aa5fe0bdd34c351d441c424`. On pull requests
and pushes to main, CI verifies the original acceptance run, checks the tag
and policy, rebuilds the published package twice from a detached worktree
and compares all six generated files with the published SHA-256 digests.

CI also passes the current commit to the published builder. If the executable
tree changed, the builder must reject it for that precise reason without
creating output. An unexpected error or a successful build of changed code
fails CI. The normal source and AI1 tests run on the development revision.
These checks never upload a package from main.

A manual run or a push to the technical distribution branch still requires
successful byte-bound builds of the requested commit before any unsigned
artifact can be uploaded. Changes such as the planner in
[PR #23](https://github.com/hashburst/node/pull/23) require a new version,
independent acceptance and a separate signature for distribution.
