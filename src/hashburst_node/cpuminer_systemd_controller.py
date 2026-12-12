"""Concrete, fixed-surface controller for cpuminer.service.

The controller owns the only permitted systemd argv. It never accepts a
service name, command, executable path, URL, shell fragment, or arbitrary
environment from a caller. Tests inject a fake runner; production construction
may use subprocess.run only after a signed release and explicit canary pin.
"""
import re
import subprocess

class CpuminerSystemdControllerError(RuntimeError):
    pass

class CpuminerSystemdController:
    _systemctl="/usr/bin/systemctl"
    _unit="cpuminer.service"
    _env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}
    _sha=re.compile(r"^[0-9a-f]{64}$")

    def __init__(self, *, runner=None, expected_launcher_sha256, expected_binary_sha256):
        if not self._sha.fullmatch(expected_launcher_sha256 or ""):
            raise CpuminerSystemdControllerError("launcher_seal")
        if not self._sha.fullmatch(expected_binary_sha256 or ""):
            raise CpuminerSystemdControllerError("binary_seal")
        self._runner = runner if runner is not None else subprocess.run
        self._launcher_sha=expected_launcher_sha256
        self._binary_sha=expected_binary_sha256

    def _invoke(self, argv, timeout):
        allowed={
          (self._systemctl,"restart",self._unit),
          (self._systemctl,"is-active",self._unit),
          (self._systemctl,"show",self._unit,"-p","MainPID","--value","--no-pager"),
        }
        argv=tuple(argv)
        if argv not in allowed:
            raise CpuminerSystemdControllerError("argv_not_allowlisted")
        return self._runner(
          list(argv), shell=False, timeout=timeout, check=False,
          text=True, capture_output=True, env=dict(self._env)
        )

    def restart_cpuminer(self):
        r=self._invoke((self._systemctl,"restart",self._unit),15)
        if r.returncode != 0:
            raise CpuminerSystemdControllerError("restart_failed")

    def _validate_expected(self,e):
        if not isinstance(e,dict):
            raise CpuminerSystemdControllerError("expected_identity")
        if e.get("unit") != self._unit:
            raise CpuminerSystemdControllerError("unit")
        if e.get("launcher_sha256") != self._launcher_sha:
            raise CpuminerSystemdControllerError("launcher_identity_drift")
        if e.get("binary_sha256") != self._binary_sha:
            raise CpuminerSystemdControllerError("binary_identity_drift")
        if e.get("algorithm") != "yescrypt":
            raise CpuminerSystemdControllerError("algorithm")
        for k in ("pool_identity_sha256","worker_identity_sha256"):
            if not self._sha.fullmatch(e.get(k) or ""):
                raise CpuminerSystemdControllerError(k)

    def verify_cpuminer(self, expected):
        self._validate_expected(expected)
        active=self._invoke((self._systemctl,"is-active",self._unit),10)
        if active.returncode != 0 or active.stdout.strip() != "active":
            return False
        pid=self._invoke(
          (self._systemctl,"show",self._unit,"-p","MainPID","--value","--no-pager"),10
        )
        if pid.returncode != 0:
            return False
        try:
            return int(pid.stdout.strip()) > 0
        except ValueError:
            return False
