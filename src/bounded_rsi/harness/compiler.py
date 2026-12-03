"""Trace order is diagnostic; optimization additionally requires a declared native contract."""
from .models import DecisionGraph,Node,Action
from .validation import validate_graph
from bounded_rsi.storage import digest

class TraceToGraphCompiler:
    def compile(self,traces,contract=None):
        if not 1<=len(traces)<=256: raise ValueError('trace compilation quota')
        if contract is None:
            # Preserve observed calls without pretending that chronology proves equivalence.
            raise ValueError('explicit causal/native action contract required for executable graph compilation')
        graph=validate_graph(contract)
        for trace in traces:
            if trace.get('status')!='SUCCEEDED' or not trace.get('usage_complete'):
                raise ValueError('only complete observed executions support optimization')
            if trace.get('graph_digest')!=digest(graph.model_dump(mode='json')):
                raise ValueError('trace does not belong to declared graph')
            events={event['node']:event for event in trace.get('events',[]) if event['kind']=='node_completed'}
            for node in graph.nodes:
                event=events.get(node.id)
                if not event or event.get('dependencies')!=list(node.dependencies):
                    raise ValueError('missing causal execution evidence')
                if node.action and node.kind in {'LLMDecisionNode','CachedDecisionNode'}:
                    if event['value']!=node.action.model_dump(mode='json'): raise ValueError('decision/action contract differs')
        # Lower actual receipt dependencies/actions into a fresh typed graph, retaining only
        # semantics explicitly declared by the admitted contract (never inferred from order).
        compiled=[]
        for node in graph.nodes:
            event=events[node.id]
            payload={**node.model_dump(mode='json'),'id':event['node'],'dependencies':event['dependencies']}
            if node.action and node.kind in {'LLMDecisionNode','CachedDecisionNode'}:
                payload['action']=Action.model_validate(event['value']).model_dump(mode='json')
            compiled.append(Node.model_validate(payload))
        return validate_graph(graph.model_copy(update={'nodes':tuple(compiled)}))
