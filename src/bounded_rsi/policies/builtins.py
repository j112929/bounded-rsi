"""Trusted built-ins mutate only existing declarative configuration fields."""
from itertools import combinations
from .models import PolicyCandidate,ResourceEstimate
from .registry import PolicyRegistry
from bounded_rsi.runtime.models import AgentConfig

class BasePolicy:
    version='1.0.0'
    effect_width=1
    gaps=()
    def estimate(self,context): return ResourceEstimate()
    def candidates(self,context,patches,hypothesis):
        registry=PolicyRegistry()
        ref=registry.reference(self)
        result=[]
        base=context.configuration.model_dump(mode='json')
        for patch in patches:
            config=AgentConfig.model_validate({**base,**patch}).model_dump(mode='json')
            if config==base: continue
            result.append(PolicyCandidate(parent_digest=context.baseline_digest,policy=ref,diff=patch,
                hypothesis=hypothesis,estimate=self.estimate(context)))
            if len(result)>=context.max_candidates: break
        return result

class ReflectionPolicy(BasePolicy):
    name='reflection'
    gaps=('irrelevant_results','missing_preference')
    def propose(self,context):
        patches=[]
        ordered=sorted(self.gaps,key=lambda gap:(-context.gaps.get(gap,0),self.gaps.index(gap)))
        for gap in ordered:
            patches.append({'strategy':'preferences'} if gap=='irrelevant_results' else {'workflow':'clarify_missing'})
        return self.candidates(context,patches,'A targeted repair of the dominant observed failure improves held-out task correctness.')[:1]

class MemoryPolicy(BasePolicy):
    name='memory'
    gaps=('too_many_results','insufficient_results')
    def propose(self,context):
        ks=[1,2] if context.gaps.get('too_many_results',0)>0 else [4,6] if context.gaps.get('insufficient_results',0)>0 else []
        return self.candidates(context,[{'retrieval_k':k} for k in ks],
            'Tuning the existing retrieval limit improves relevant experience/catalog selection.')

class SkillEvolutionPolicy(BasePolicy):
    effect_width=2
    name='skill'
    gaps=('irrelevant_results','missing_preference')
    def propose(self,context):
        # A reusable declarative recommendation skill; never a new executable tool.
        patch={}
        if context.gaps.get('irrelevant_results',0)>0: patch['strategy']='preferences'
        if context.gaps.get('missing_preference',0)>0: patch['workflow']='clarify_missing'
        return self.candidates(context,[patch] if patch else [],
            'A composed preference-and-clarification skill repairs both demonstrated failure modes.')

class PromptEvolutionPolicy(BasePolicy):
    name='prompt'
    gaps=('irrelevant_results','missing_preference')
    def propose(self,context):
        instruction=' Respect explicit preferences and clarify missing preferences.'
        prompt=context.configuration.prompt
        patches=[] if instruction.strip() in prompt else [{'prompt':(prompt+instruction)[:8000]}]
        return self.candidates(context,patches,'A bounded prompt refinement improves behavior in prompt-sensitive runtimes.')

class EvolutionarySearchPolicy(BasePolicy):
    effect_width=2
    name='evolutionary'
    gaps=('irrelevant_results','missing_preference','too_many_results','insufficient_results')
    def estimate(self,context): return ResourceEstimate(generation_units=2)
    def propose(self,context):
        genes=[]
        if context.gaps.get('irrelevant_results',0)>0: genes.append({'strategy':'preferences'})
        if context.gaps.get('missing_preference',0)>0: genes.append({'workflow':'clarify_missing'})
        if context.gaps.get('too_many_results',0)>0: genes.append({'retrieval_k':2})
        if context.gaps.get('insufficient_results',0)>0: genes.append({'retrieval_k':4})
        patches=[{k:v for gene in subset for k,v in gene.items()} for width in (2,1) for subset in combinations(genes,width)]
        if patches:
            offset=context.seed%len(patches)
            patches=patches[offset:]+patches[:offset]
        return self.candidates(context,patches,'Bounded crossover of declarative repairs improves independent task utility.')

class WorkflowOptimizationPolicy(BasePolicy):
    name='workflow'
    gaps=('missing_preference',)
    def propose(self,context):
        return self.candidates(context,[{'workflow':'clarify_missing'}],
            'Clarification before recommendation improves decisions when preferences are absent.')


def default_registry(include_harness=False):
    registry=PolicyRegistry()
    for policy in (ReflectionPolicy(),MemoryPolicy(),SkillEvolutionPolicy(),PromptEvolutionPolicy(),EvolutionarySearchPolicy(),WorkflowOptimizationPolicy()):
        registry.register(policy)
    if include_harness:
        from bounded_rsi.harness.policy import HarnessOptimizationPolicy
        registry.register(HarnessOptimizationPolicy())
    return registry
