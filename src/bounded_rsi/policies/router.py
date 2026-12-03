import math
from .models import RouterConfiguration

class DeterministicRouter:
    def route(self,context,registry,settings,outcomes=()):
        order=settings.policy_order
        explanations=[]
        for index,name in enumerate(order):
            policy=registry.get(name)
            support=sum(sorted((max(0,min(2,context.gaps.get(gap,0))) for gap in policy.gaps),reverse=True)[:getattr(policy,'effect_width',1)])
            explanations.append({'policy':name,'score':support,'order':index,'observations':0})
        ranked=sorted(explanations,key=lambda row:(-row['score'],row['order']))
        return {'router':'deterministic','fallback':None,'ranking':ranked,'selected':[x['policy'] for x in ranked[:settings.width]]}

class ContextualBanditRouter:
    def route(self,context,registry,settings,outcomes=()):
        valid=[o for o in outcomes if o.verified and o.category==context.category
               and o.generation_units>0 and o.evaluation_units>0]
        by_policy={name:[] for name in settings.policy_order}
        for outcome in valid:
            # Composite experiments do not establish causal credit for individual policies.
            if len(outcome.policies)!=1: continue
            ref=outcome.policies[0]
            if ref.name not in by_policy or ref!=registry.reference(registry.get(ref.name)): continue
            reward=outcome.delta/max(1,outcome.generation_units+outcome.evaluation_units)
            by_policy[ref.name].append(max(-1,min(1,reward)))
        count=sum(len(rows) for rows in by_policy.values())
        if count<settings.min_observations or sum(bool(rows) for rows in by_policy.values())<2:
            result=DeterministicRouter().route(context,registry,settings)
            result['fallback']='insufficient_independent_contextual_observations'
            return result
        ranking=[]
        for order,name in enumerate(settings.policy_order):
            rewards=by_policy[name]
            mean=sum(rewards)/len(rewards) if rewards else 0
            bonus=settings.exploration*math.sqrt(math.log(count+1)/(len(rewards)+1))
            ranking.append({'policy':name,'score':mean+bonus,'mean_reward':mean,
                            'exploration_bonus':bonus,'observations':len(rewards),'order':order})
        ranked=sorted(ranking,key=lambda row:(-row['score'],row['order']))
        return {'router':'contextual_bandit','fallback':None,'ranking':ranked,'selected':[x['policy'] for x in ranked[:settings.width]]}
