import hashlib
import inspect
import importlib.metadata
from pathlib import Path
from .models import ImprovementPolicy,PolicyRef


def framework_digest():
    files=sorted(Path(__file__).parent.glob('*.py'))+sorted((Path(__file__).parent.parent/'harness').glob('*.py'))
    return hashlib.sha256(b''.join(p.name.encode()+b'\0'+p.read_bytes() for p in files)).hexdigest()

class PolicyRegistry:
    def __init__(self): self._policies={}
    def register(self,policy):
        if not isinstance(policy,ImprovementPolicy): raise TypeError('policy does not implement ImprovementPolicy')
        reference=self.reference(policy)
        key=(reference.name,reference.version)
        if key in self._policies: raise ValueError('policy version already registered')
        self._policies[key]=policy
        return reference
    def reference(self,policy):
        source=Path(inspect.getfile(type(policy))).read_bytes()
        return PolicyRef(name=policy.name,version=policy.version,digest=hashlib.sha256(source).hexdigest())
    def get(self,name,version=None):
        matches=[p for (n,v),p in self._policies.items() if n==name and (version is None or v==version)]
        if not matches: raise ValueError('policy not registered')
        return max(matches,key=lambda p:tuple(map(int,p.version.split('.'))))
    def manifest(self):
        return [self.reference(self._policies[key]).model_dump() for key in sorted(self._policies)]
    def discover(self,authorized):
        """Load only explicitly operator-authorized installed entry points, never uploads."""
        for entry in importlib.metadata.entry_points(group='bounded_rsi.improvement_policies'):
            if entry.name not in authorized: continue
            policy=entry.load()()
            if self.reference(policy).model_dump()!=authorized[entry.name]:
                raise PermissionError('plugin does not match external manifest')
            self.register(policy)
    def validate(self,manifest):
        if self.manifest()!=manifest: raise PermissionError('policy registry differs from external manifest')
