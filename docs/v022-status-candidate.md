# Node v0.2.2 status-correction candidate

The published, signed v0.2.1 remains immutable. PR #20 corrects its historical
status metadata at source. This separate candidate branch increments the
runtime version to v0.2.2, without accepting or authorizing distribution.

```sh
python tools/build_v022_candidate.py --commit "$(git rev-parse HEAD)" --out candidate-dist
(cd candidate-dist && sha256sum -c SHA256SUMS)
python -m unittest discover -s tests/production -p test_v022_candidate.py
```

The candidate workflow builds twice and verifies the byte inventory and the
real packaged CLI. It uploads **unsigned candidate** evidence only. The
candidate policy refuses install before creating persistent state. Historical
installers/policies are not included in the candidate archive.

Before preparing a final signable package, review/merge PR #20 using its exact
accepted SHA; reconcile the successor branch with the accepted main history;
run isolated real upgrade and rollback against the signed v0.2.1 predecessor,
including the persistent identity and journal; verify the pinned AI1
integration and policy boundaries. Adopt the version-specific final builder
and verifier using the existing immutable release trust anchor; require a
separate explicit accepted distribution policy with actual evidence. Produce
a new manifest, complete file SBOM, checksums, provenance and release payload
from the exact accepted commit. Use the existing official Ed25519 signer only
on the authorized signing host; verify public key fingerprint and signature
before publication on a new tag. Do not copy v0.2.1 approval into v0.2.2.
Only then reconcile Installer lock, verifier, composition and acceptance
against the verified new bytes. The old signed artifact remains valid but
its reporting-consistency HOLD remains until the successor is verified.
No production apply, mining, account or payout change is authorized.

The source-only correction PR uses the existing v0.2.1 PR checks. Before
merging the successor, migrate the version-specific release workflow/tests
to v0.2.2 without disabling historical v0.2.1 checks; the old release may
not be rebuilt or overwritten under that tag.
