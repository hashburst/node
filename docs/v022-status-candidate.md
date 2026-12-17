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

## Real isolated upgrade and final-package preparation

The candidate workflow consumes the previously signed v0.2.1 using the
exact Installer validation logic at `1b202475eb3311c234784949c1d76adb42bf109e`.
It verifies the signature and source binding, both archive inventories,
the v0.2.2 candidate policy, and Enrollment vendor bytes. The candidate
installer's explicit `--isolated-candidate` mode uses the normal release
selection transaction but only inside a root-owned 0700 /tmp acceptance
directory in a loopback-only network namespace. The normal install path
still refuses candidate policy; no policy document is rewritten. The
test preserves encrypted identities, signed ACK/NACK, journal continuity,
expired/tampered intent rejection and blocked rollback/recovery, then uses
the actual rollback script to restore the previous signed release. It also
runs the official AI1 archive in read-only shadow against the packaged
candidate. Fixtures for AI1 observations do not establish production
accounts or mining.

`tools/build_v022_final.py` and `tools/verify_v022_signature.py` define the
version-specific signable format and verify the existing official public
key pin. The builder refuses current candidate policy, checks accepted
candidate ancestry and byte-identical executable inputs, and requires
recorded approval evidence. A disposable test key is used only for the
signature-verifier regression; it cannot substitute for the official key.
After actual CI acceptance and the required authorization/policy promotion,
run the builder against the exact approved committed tree, independently
verify the recorded evidence and checksums, and use the official signing
procedure on the authorized host. Do not sign a candidate payload.
