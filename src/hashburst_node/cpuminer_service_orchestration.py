"""Typed cpuminer.service orchestration boundary.

This module contains no subprocess/systemctl/shell/network implementation.
A concrete OS service controller is intentionally deferred. The controller
interface is restricted to restart_cpuminer() and verify_cpuminer(expected).
"""

class CpuminerOrchestrationError(RuntimeError):
    pass

class CpuminerServiceOrchestrator:
    _schema="hb-cpuminer-orchestration-seal-v1"
    _unit="cpuminer.service"

    def __init__(self, provider, service_controller):
        self.provider=provider
        self.service=service_controller
        for name in ("restart_cpuminer","verify_cpuminer"):
            if not callable(getattr(service_controller,name,None)):
                raise CpuminerOrchestrationError("typed_service_controller_required")

    def _validate_boundary(self,binding,seal):
        if not isinstance(binding,dict) or not isinstance(seal,dict):
            raise CpuminerOrchestrationError("invalid_boundary")
        if seal.get("schema")!=self._schema:
            raise CpuminerOrchestrationError("seal_schema")
        if binding.get("unit")!=self._unit or seal.get("unit")!=self._unit:
            raise CpuminerOrchestrationError("unit")
        if binding.get("adapter")!="cpuminer-systemd-v1":
            raise CpuminerOrchestrationError("adapter")
        if binding.get("canary_authorized") is not True:
            raise CpuminerOrchestrationError("canary_not_authorized")
        # production authorization remains false during R6G canary track.
        if binding.get("production_apply_authorized") is not False:
            raise CpuminerOrchestrationError("production_apply_boundary")
        for key in ("launcher_sha256","binary_sha256","pool_identity_sha256",
                    "worker_identity_sha256","algorithm"):
            if binding.get(key)!=seal.get(key):
                raise CpuminerOrchestrationError("identity_drift:"+key)
        # Provider validation occurs before any service side effect.
        self.provider.capture_state(binding)

    def _expected(self,binding):
        return {
            "unit":self._unit,
            "launcher_sha256":binding["launcher_sha256"],
            "binary_sha256":binding["binary_sha256"],
            "pool_identity_sha256":binding["pool_identity_sha256"],
            "worker_identity_sha256":binding["worker_identity_sha256"],
            "algorithm":binding["algorithm"],
        }

    def apply_and_restart(self,binding,seal,target_profile):
        self._validate_boundary(binding,seal)
        pre=self.provider.capture_state(binding)
        expected=self._expected(binding)
        try:
            self.provider.apply_transient(binding,target_profile)
            if not self.provider.verify_state(binding,target_profile):
                raise CpuminerOrchestrationError("provider_verify_failed")
            self.service.restart_cpuminer()
            if not self.service.verify_cpuminer(expected):
                raise CpuminerOrchestrationError("post_restart_verify_failed")
            return {"outcome":"committed","rollback_verified":False}
        except Exception as original:
            try:
                self.provider.restore(binding,pre)
                if not self.provider.verify_pre_state(binding,pre):
                    raise CpuminerOrchestrationError("prestate_restore_verify_failed")
                self.service.restart_cpuminer()
                # Rollback verification checks identity/liveness boundary; the
                # restored provider state is separately byte-verified above.
                if not self.service.verify_cpuminer(expected):
                    raise CpuminerOrchestrationError("rollback_service_verify_failed")
            except Exception as rollback:
                raise CpuminerOrchestrationError(
                    "rollback_failed:%s" % type(rollback).__name__
                ) from original
            raise CpuminerOrchestrationError("rolled_back") from original
