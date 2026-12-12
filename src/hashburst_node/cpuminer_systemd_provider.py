"""Node-owned local cpuminer/systemd state provider.

No subprocess, shell, network, URL, service restart or controller supplied
executable surface exists here. Real service orchestration is deliberately
outside this local P2A candidate.
"""
import hashlib, json, os, tempfile
from pathlib import Path

class CpuminerProviderError(RuntimeError): pass

class CpuminerSystemdProvider:
    adapter="cpuminer-systemd-v1"
    schema="hb-cpuminer-systemd-binding-v1"

    @staticmethod
    def _sha(data): return hashlib.sha256(data).hexdigest()

    def _validate(self,b):
        if not isinstance(b,dict) or b.get("schema")!=self.schema: raise CpuminerProviderError("binding_schema")
        if b.get("adapter")!=self.adapter: raise CpuminerProviderError("adapter")
        for k in ("binding_id","node_id","worker_id","unit","launcher","launcher_sha256","binary",
                  "binary_sha256","algorithm","pool_identity_sha256","worker_identity_sha256",
                  "target","allowed_profiles"):
            if not b.get(k): raise CpuminerProviderError("missing_"+k)
        if b["unit"]!="cpuminer.service": raise CpuminerProviderError("unit")
        if b["algorithm"]!="yescrypt": raise CpuminerProviderError("algorithm_not_allowlisted")
        for k in ("launcher_sha256","binary_sha256","pool_identity_sha256","worker_identity_sha256"):
            v=b[k]
            if not isinstance(v,str) or len(v)!=64 or any(c not in "0123456789abcdef" for c in v):
                raise CpuminerProviderError(k+"_format")
        for path_key,sha_key in (("launcher","launcher_sha256"),("binary","binary_sha256")):
            p=Path(b[path_key])
            if p.is_symlink() or not p.is_file(): raise CpuminerProviderError(path_key)
            if self._sha(p.read_bytes())!=b[sha_key]: raise CpuminerProviderError(sha_key+"_mismatch")
        t=Path(b["target"])
        if t.is_symlink() or not t.is_file(): raise CpuminerProviderError("target")
        profiles=b["allowed_profiles"]
        if not isinstance(profiles,dict) or not profiles: raise CpuminerProviderError("profiles")
        for name,spec in profiles.items():
            if not isinstance(spec,dict) or not isinstance(spec.get("document"),dict): raise CpuminerProviderError("profile")
            d=spec["document"]
            if d.get("profile")!=name or d.get("algorithm")!=b["algorithm"]:
                raise CpuminerProviderError("profile_binding")
        return t.resolve()

    def capture_state(self,binding):
        t=self._validate(binding); raw=t.read_bytes()
        return {"adapter":self.adapter,"target":str(t),"sha256":self._sha(raw),"bytes_hex":raw.hex()}

    def read_state(self,binding):
        t=self._validate(binding)
        try: d=json.loads(t.read_bytes())
        except Exception as e: raise CpuminerProviderError("target_json") from e
        if not isinstance(d,dict): raise CpuminerProviderError("target_document")
        return d

    def _profile(self,binding,profile):
        self._validate(binding)
        spec=binding["allowed_profiles"].get(profile)
        if not isinstance(spec,dict) or not isinstance(spec.get("document"),dict):
            raise CpuminerProviderError("profile_not_allowed")
        d=spec["document"]
        if d.get("profile")!=profile or d.get("algorithm")!=binding["algorithm"]:
            raise CpuminerProviderError("profile_binding")
        return d

    def _atomic(self,target,data):
        parent=target.parent
        fd,tmp=tempfile.mkstemp(prefix=".hb-cpuminer-",dir=str(parent))
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,target)
            dfd=os.open(str(parent),os.O_RDONLY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
        finally:
            try: os.unlink(tmp)
            except FileNotFoundError: pass

    def apply_transient(self,binding,target_profile):
        t=self._validate(binding); d=self._profile(binding,target_profile)
        raw=(json.dumps(d,sort_keys=True,separators=(",",":"))+"\n").encode()
        self._atomic(t,raw)

    def verify_state(self,binding,target_profile):
        try: return self.read_state(binding)==self._profile(binding,target_profile)
        except CpuminerProviderError: return False

    def restore(self,binding,pre_state):
        t=self._validate(binding)
        if pre_state.get("adapter")!=self.adapter or pre_state.get("target")!=str(t):
            raise CpuminerProviderError("pre_state_binding")
        try: raw=bytes.fromhex(pre_state["bytes_hex"])
        except Exception as e: raise CpuminerProviderError("pre_state_bytes") from e
        if self._sha(raw)!=pre_state.get("sha256"): raise CpuminerProviderError("pre_state_digest")
        self._atomic(t,raw)

    def verify_pre_state(self,binding,pre_state):
        try:
            t=self._validate(binding); raw=t.read_bytes()
            return (pre_state.get("target")==str(t) and
                    pre_state.get("sha256")==self._sha(raw) and
                    pre_state.get("bytes_hex")==raw.hex())
        except CpuminerProviderError: return False
