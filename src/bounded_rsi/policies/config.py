from pydantic import Field
from .models import Typed,RouterConfiguration,PolicyRef
from .engine import PolicyCeilings,validate_settings
from .builtins import default_registry
from .registry import framework_digest

class PolicySystemConfiguration(Typed):
    enabled: bool=False
    meta_evaluation_enabled: bool=False
    meta_promotion_enabled: bool=False
    framework_digest: str
    registry: tuple[PolicyRef,...]
    plugins: dict[str,dict]=Field(default_factory=dict,max_length=8)
    ceilings: PolicyCeilings=PolicyCeilings()
    initial_router: RouterConfiguration=RouterConfiguration()
    meta_resource_budget: int=Field(default=4,ge=2,le=16)
    generation_budget: int=Field(default=128,ge=1,le=1024)

    def load_registry(self):
        if self.meta_promotion_enabled and not self.meta_evaluation_enabled:
            raise PermissionError('meta promotion requires independently enabled evaluation')
        if self.framework_digest!=framework_digest(): raise PermissionError('policy framework digest mismatch')
        registry=default_registry()
        registry.discover(self.plugins)
        registry.validate([ref.model_dump() for ref in self.registry])
        validate_settings(self.initial_router,registry,self.ceilings)
        return registry
