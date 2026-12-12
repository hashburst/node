import pytest
from hashburst_node.cpuminer_systemd_controller import (
    CpuminerSystemdController, CpuminerSystemdControllerError
)

SYSTEMCTL="/usr/bin/systemctl"
UNIT="cpuminer.service"
LAUNCHER_SHA="1"*64
BINARY_SHA="2"*64

class Result:
    def __init__(self,returncode=0,stdout="",stderr=""):
        self.returncode=returncode; self.stdout=stdout; self.stderr=stderr

class FakeRunner:
    def __init__(self):
        self.calls=[]
        self.responses=[]
    def queue(self,*items): self.responses.extend(items)
    def __call__(self,argv,**kwargs):
        self.calls.append((tuple(argv),dict(kwargs)))
        return self.responses.pop(0) if self.responses else Result()

def expected():
    return {
      "unit":UNIT,
      "launcher_sha256":LAUNCHER_SHA,
      "binary_sha256":BINARY_SHA,
      "pool_identity_sha256":"3"*64,
      "worker_identity_sha256":"4"*64,
      "algorithm":"yescrypt",
    }

def controller(runner):
    return CpuminerSystemdController(
      runner=runner,
      expected_launcher_sha256=LAUNCHER_SHA,
      expected_binary_sha256=BINARY_SHA,
    )

def test_restart_exact_fixed_argv_only():
    r=FakeRunner(); c=controller(r)
    c.restart_cpuminer()
    assert len(r.calls)==1
    argv,kw=r.calls[0]
    assert argv==(SYSTEMCTL,"restart",UNIT)
    assert kw["shell"] is False
    assert kw["timeout"]==15
    assert kw["check"] is False
    assert kw["text"] is True
    assert kw["capture_output"] is True
    assert kw["env"]=={"PATH":"/usr/bin:/bin","LC_ALL":"C"}

def test_restart_failure_explicit():
    r=FakeRunner(); r.queue(Result(1,"","denied"))
    with pytest.raises(CpuminerSystemdControllerError,match="restart_failed"):
        controller(r).restart_cpuminer()

@pytest.mark.parametrize("field,bad",[
 ("unit","other.service"),
 ("launcher_sha256","0"*64),
 ("binary_sha256","0"*64),
 ("algorithm","sha256d"),
])
def test_verify_rejects_identity_drift_before_runner(field,bad):
    r=FakeRunner(); c=controller(r); e=expected(); e[field]=bad
    with pytest.raises(CpuminerSystemdControllerError):
        c.verify_cpuminer(e)
    assert r.calls==[]

def test_verify_requires_identity_commitments():
    r=FakeRunner(); c=controller(r); e=expected(); e["pool_identity_sha256"]=""
    with pytest.raises(CpuminerSystemdControllerError):
        c.verify_cpuminer(e)
    assert r.calls==[]

def test_verify_active_and_mainpid_with_fixed_argv():
    r=FakeRunner()
    r.queue(Result(0,"active\n",""),Result(0,"917\n",""))
    assert controller(r).verify_cpuminer(expected()) is True
    assert [x[0] for x in r.calls]==[
      (SYSTEMCTL,"is-active",UNIT),
      (SYSTEMCTL,"show",UNIT,"-p","MainPID","--value","--no-pager"),
    ]
    for _,kw in r.calls:
        assert kw["shell"] is False
        assert kw["timeout"]==10
        assert kw["env"]=={"PATH":"/usr/bin:/bin","LC_ALL":"C"}

def test_verify_inactive_false():
    r=FakeRunner(); r.queue(Result(3,"inactive\n",""))
    assert controller(r).verify_cpuminer(expected()) is False

def test_verify_zero_mainpid_false():
    r=FakeRunner(); r.queue(Result(0,"active\n",""),Result(0,"0\n",""))
    assert controller(r).verify_cpuminer(expected()) is False

def test_no_generic_service_or_command_surface():
    c=controller(FakeRunner())
    for name in ("restart_service","run","exec","execute","command","shell"):
        assert not hasattr(c,name)
