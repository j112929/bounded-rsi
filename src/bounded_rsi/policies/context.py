from bounded_rsi.improvement.adaptive import AdaptivePlanner
from bounded_rsi.storage import digest
from .models import PolicyContext


def build_context(configuration,feedback,max_candidates=2,seed=0):
    gaps=AdaptivePlanner().analyze(configuration,feedback)
    keys=set(gaps)
    category=('mixed' if len(keys)>1 else 'ranking' if 'irrelevant_results' in keys else
              'clarification' if 'missing_preference' in keys else 'retrieval' if keys else 'unknown')
    return PolicyContext(baseline_digest=digest(configuration),configuration=configuration,category=category,
        gaps={key:value['weight'] for key,value in gaps.items()},
        feedback_refs=tuple(dict.fromkeys(ref for value in gaps.values() for ref in value['references']))[:50],
        max_candidates=max_candidates,seed=seed)
