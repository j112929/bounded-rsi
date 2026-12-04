from pydantic import Field
from .models import Typed,RouterConfiguration,PolicyRef
from .engine import PolicyCeilings,validate_settings
from .builtins import default_registry
from .registry import framework_digest
from bounded_rsi.harness.models import HarnessSettings

class PolicySystemConfiguration(Typed):
    harness_optimization: HarnessSettings=HarnessSettings()
    enabled: bool=False
    meta_evaluation_enabled: bool=False
    meta_promotion_enabled: bool=False
    framework_digest: str
    registry: tuple[PolicyRef,...]
    plugins: dict[str,dict]=Field(default_factory=dict,max_length=8)
    ceilings: PolicyCeilings=PolicyCeilings()
    initial_router: RouterConfiguration=RouterConfiguration()
    meta_max_rounds: int=Field(default=1,ge=1,le=16)
    meta_resource_budget: int=Field(default=4,ge=2,le=16)
    generation_budget: int=Field(default=128,ge=1,le=1024)

    def load_registry(self):
        if self.meta_promotion_enabled and not self.meta_evaluation_enabled:
            raise PermissionError('meta promotion requires independently enabled evaluation')
        if self.framework_digest!=framework_digest(): raise PermissionError('policy framework digest mismatch')
        if self.harness_optimization.enabled:
            from bounded_rsi.harness.validation import validate_graph
            if not self.harness_optimization.initial_graph: raise PermissionError('initial harness contract missing')
            validate_graph(self.harness_optimization.initial_graph,settings=self.harness_optimization)
        registry=default_registry(self.harness_optimization.enabled)
        registry.discover(self.plugins)
        registry.validate([ref.model_dump() for ref in self.registry])
        validate_settings(self.initial_router,registry,self.ceilings)
        return registry
