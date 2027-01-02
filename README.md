# HashBurst Node

## Release references

[Node v0.2.2](https://github.com/hashburst/node/releases/tag/v0.2.2) · [Node Installer v2.2.3](https://github.com/hashburst/node-installer/releases/tag/v2.2.3) · [Installation and verification](https://github.com/hashburst/node-installer/blob/v2.2.3/docs/operations/INSTALLER-v2.2.3-PRODUCTIVE.md)

Installation and runtime versions are selected by the signed distribution manifest. Installer v2.2.3 starts the HVM observer and Web3 after explicit activation. Mining stays off. Earlier v2.2.2 instructions apply only to isolated field tests.


Canonical source repository for the HashBurst Node runtime.

## Status

The historical v0.1.0 release-candidate line remains fail-closed: v0.1.0-rc1 covers Core Node, enrollment, read-only Mining Provider integration and AI1 shadow operation; v0.1.0-rc2 adds signed controlled exploration, persistent anti-replay, exact pre-state capture, watchdog enforcement, rollback and Node-signed results.

The v0.2.0-rc1 capability-boundary candidate adds the Node-owned authenticated permanent APPLY contract. The capability is present for conformance validation, but production deployment and real APPLY authorization remain disabled until separate canary and production-acceptance gates.

## Responsibilities

- persistent node identity and enrollment integration
- Ed25519 signed control plane
- persistent anti-replay
- Core runtime and capability reporting
- MiningControlProvider abstraction
- Mining Accelerator and AI1 integration
- signed controlled mining exploration
- TEP runtime integration boundary
- P2P and Federation integration boundary
- Sovereignty client integration boundary

## Security invariants

- private node keys remain local
- control intents are signed, target-bound and expiring
- anti-replay state is persistent
- signed results are bound to the exact intent digest
- production application remains disabled unless explicitly enabled by a later approved release
- arbitrary shell execution is not accepted
- controller-supplied executable paths and arbitrary URLs are not accepted
- miner configuration, policy and history are not modified outside the defined control path

## Repository boundaries

The AI1 implementation belongs in `hashburst/mining-accelerator`.
TEP protocol and runtime development belongs in `hashburst/tep`.
The [installer repository](https://github.com/hashburst/node-installer) manages installation and deployment. For isolated field tests, use the signed [Node Installer v2.2.2](https://github.com/hashburst/node-installer/releases/tag/v2.2.2) private bootstrap.
The historical public blockchain remains in `hashburst/blockchain`.

## Compatibility

The Node control contract is defined in `docs/protocol/API-CONTRACT-v1.md`. Mining Accelerator compatibility is verified through contract tests before release.
