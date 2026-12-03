from bounded_rsi.policies.models import PolicyCandidate,ResourceEstimate
from bounded_rsi.policies.registry import PolicyRegistry
from .models import HarnessSettings,DecisionGraph
from .compiler import TraceToGraphCompiler
from .mutations import MutationEngine
from .validation import validate_graph

class HarnessOptimizationPolicy:
    name='harness_optimization'
    version='1.0.0'
    gaps=('redundant_callbacks',)
    effect_width=1
    def estimate(self,context): return ResourceEstimate(generation_units=1,evaluation_units=2)
    def analyze(self,traces,graph=None):
        compiled=TraceToGraphCompiler().compile(traces,graph)
        return {'graph':compiled,'traces':traces,'observable_callbacks':sum(t['llm_calls'] for t in traces)}
    def propose(self,context):
        if context.target!='harness' or not context.harness: return []
        data=context.harness
        settings=HarnessSettings.model_validate(data['settings'])
        if not settings.enabled: return []
        analysis=self.analyze(data['traces'],data['graph'])
        graphs=MutationEngine(settings).propose(analysis['graph'],analysis['traces'],data.get('operator'))
        ref=PolicyRegistry().reference(self)
        return [PolicyCandidate(parent_digest=context.baseline_digest,policy=ref,target='harness',
            diff={'graph':graph.model_dump(mode='json')},hypothesis='Guarded native execution eliminates a metered callback without changing task actions.',
            estimate=self.estimate(context)) for graph in graphs[:context.max_candidates]]
    def validate(self,candidate,parent=None,settings=None): return validate_graph(candidate,parent,settings)
    async def evaluate(self,candidate,dataset,baseline=None,settings=None):
        # Optional development diagnostic only; the policy never receives a protected dataset handle.
        if baseline is None: raise ValueError('versioned baseline required')
        from .evaluation import compare_graphs
        report=await compare_graphs(baseline,candidate,dataset,settings or HarnessSettings())
        return {**report,'authoritative_for_promotion':False}
