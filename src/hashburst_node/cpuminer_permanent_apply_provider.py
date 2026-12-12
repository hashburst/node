"""Composite permanent-apply provider for the bounded cpuminer canary path.

Implements the five-method provider interface consumed by permanent_apply.py.
State mutation and service restart/verification remain delegated to the
bounded Node-owned provider/orchestrator/controller layers.
"""
class CpuminerPermanentApplyProvider:
    adapter = "cpuminer-systemd-v1"

    def __init__(self, state_provider, orchestrator, seal):
        if getattr(state_provider, "adapter", None) != self.adapter:
            raise ValueError("state_provider_adapter")
        if not isinstance(seal, dict):
            raise ValueError("orchestration_seal")
        self._state = state_provider
        self._orchestrator = orchestrator
        self._seal = dict(seal)

    def capture_state(self, binding):
        return self._state.capture_state(binding)

    def apply_transient(self, binding, target_profile):
        return self._orchestrator.apply_and_restart(
            binding, self._seal, target_profile
        )

    def verify_state(self, binding, target_profile):
        return self._state.verify_state(binding, target_profile)

    def restore(self, binding, pre_state):
        return self._state.restore(binding, pre_state)

    def verify_pre_state(self, binding, pre_state):
        return self._state.verify_pre_state(binding, pre_state)
