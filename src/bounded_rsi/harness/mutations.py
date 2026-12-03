import time
from itertools import combinations
from bounded_rsi.storage import digest
from .models import DecisionGraph,GraphMutation,Certificate,ReusableDecision,Binding,Case
from .validation import validate_graph,literal_contract
from .runtime import reuse_fingerprint

class MutationEngine:
    def __init__(self,settings): self.settings=settings
    def propose(self,raw,traces,operator=None):
        parent=validate_graph(raw,settings=self.settings)
        if not traces: return []
        choices=[]
        for node in parent.nodes:
            if node.kind=='LLMDecisionNode' and literal_contract(node):
                for op in ('callback_substitution','decision_reuse'):
                    if op in self.settings.allowed_mutations and (operator is None or operator==op): choices.append((op,(node.id,)))
            if node.kind=='PureComputationNode' and node.implementation=='identity' and len(node.dependencies)==1:
                choices.append(('redundant_node_elimination',(node.id,)))
            if node.kind=='ConditionalBranchNode': choices.append(('deterministic_branch_specialization',(node.id,)))
        for first,second in combinations(parent.nodes,2):
            if first.kind==second.kind=='PureComputationNode': choices.append(('equivalent_pure_merge',(first.id,second.id)))
            if first.kind==second.kind=='ToolExecutionNode': choices.append(('parallel_read_only',(first.id,second.id)))
        results=[]
        for op,ids in choices:
            if op not in self.settings.allowed_mutations or (operator and op!=operator): continue
            try: results.append(self.apply(parent,traces,op,ids))
            except (ValueError,PermissionError): continue
            if len(results)>=self.settings.candidate_population: break
        return results

    def apply(self,parent,traces,operator,ids):
        parent=validate_graph(parent,settings=self.settings)
        if operator not in self.settings.allowed_mutations: raise PermissionError('mutation operator not externally admitted')
        nodes={n.id:n for n in parent.nodes};origins=dict(parent.origins);aliases=dict(parent.aliases)
        version='generation_'+str(len(parent.mutations)+1)+'_'+digest([parent.version,operator,ids])[:12]
        if len(parent.mutations)>=self.settings.optimization_iterations: raise PermissionError('recursive iteration ceiling')
        target=nodes[ids[0]]
        if operator in {'callback_substitution','decision_reuse'}:
            if target.kind!='LLMDecisionNode' or not literal_contract(target): raise PermissionError('callback is not resolved by a native contract')
            origins[target.id]=target
            nodes[target.id]=target.model_copy(update={'kind':'CachedDecisionNode','fallback':target.id,'optimization':operator})
        elif operator=='redundant_node_elimination':
            if target.kind!='PureComputationNode' or target.implementation!='identity' or len(target.dependencies)!=1:
                raise PermissionError('node is not provably pure identity')
            source=nodes[target.dependencies[0]]
            if target.output_schema!=source.output_schema or target.preconditions or target.postconditions:
                raise PermissionError('identity contract is not equivalent')
            del nodes[target.id];aliases[target.id]=source.id
        elif operator=='equivalent_pure_merge':
            other=nodes[ids[1]]
            def semantic(n): return n.model_dump(exclude={'id','provenance'})
            if target.kind!='PureComputationNode' or other.kind!='PureComputationNode' or semantic(target)!=semantic(other):
                raise PermissionError('pure nodes are not equivalent')
            if target.id in other.dependencies or other.id in target.dependencies: raise PermissionError('merge creates a cycle')
            del nodes[other.id];aliases[other.id]=target.id
        elif operator=='deterministic_branch_specialization':
            if target.kind!='ConditionalBranchNode' or not target.preconditions: raise PermissionError('branch has no stable public predicate')
            values=[t['receipts'].get(target.id,{}).get('value') for t in traces]
            if not values or any(type(v) is not bool or v!=values[0] for v in values): raise ValueError('unstable branch')
            origins[target.id]=target
            nodes[target.id]=target.model_copy(update={'kind':'PureComputationNode','implementation':'constant',
                'value':values[0],'fallback':target.id,'optimization':operator})
            # For a false branch, require a false predicate via the original-node check at runtime.
            if not values[0]: raise PermissionError('false-branch specialization needs a negated guard implementation')
        elif operator=='parallel_read_only':
            other=nodes[ids[1]]
            if any(n.kind!='ToolExecutionNode' or n.side_effect!='read_only' for n in (target,other)):
                raise PermissionError('parallel operator has side effects')
            def ancestors(identifier):
                seen=set();stack=list(nodes[identifier].dependencies)
                while stack:
                    item=stack.pop()
                    if item not in seen: seen.add(item);stack.extend(nodes[item].dependencies)
                return seen
            if target.id in ancestors(other.id) or other.id in ancestors(target.id): raise PermissionError('read operations are causally dependent')
            group=digest(sorted(ids))[:12]
            for node in (target,other): nodes[node.id]=node.model_copy(update={'provenance':{**node.provenance,'parallel_group':group},'optimization':operator})
        else: raise PermissionError('unsupported mutation')
        for identifier,node in list(nodes.items()):
            dependencies=tuple(dict.fromkeys(aliases.get(d,d) for d in node.dependencies))
            if dependencies!=node.dependencies: nodes[identifier]=node.model_copy(update={'dependencies':dependencies})
        mutation=GraphMutation(mutation_id=digest([parent.version,operator,ids]),operator=operator,
            parent_version=parent.version,affected_nodes=ids,rationale='Preserve native action contracts while removing unnecessary harness work.',
            expected_benefit={'fewer_callbacks':operator in {'decision_reuse','callback_substitution'}})
        graph=parent.model_copy(update={'version':version,'parent_version':parent.version,'nodes':tuple(nodes.values()),
            'origins':origins,'aliases':aliases,'mutations':parent.mutations+(mutation,)})
        # A proposed generation rebinds unchanged evidence; independent evaluation must validate it again.
        certificates=[];entries=[]
        for cert in parent.certificates:
            certificates.append(cert.model_copy(update={'graph_digest':graph.execution_digest(),
                'binding':cert.binding.model_copy(update={'policy_version':version})}))
        for entry in parent.reuse:
            binding=entry.binding.model_copy(update={'policy_version':version})
            case=Case(input=entry.input_constraints)
            entries.append(entry.model_copy(update={'binding':binding,
                'fingerprint':reuse_fingerprint(entry.node,case,binding,entry.dependencies,entry.action)}))
        if operator in {'callback_substitution','decision_reuse'}:
            for trace in traces:
                receipt=trace['receipts'].get(target.id)
                if not receipt or receipt['value']!=target.action.model_dump(mode='json'): raise ValueError('decision has no validated receipt')
                binding=Binding.model_validate({**trace['binding'],'policy_version':version})
                deps={d:trace['receipts'][d]['digest'] for d in target.dependencies}
                evidence=digest(trace)
                if operator=='callback_substitution':
                    cert=Certificate(original_node=target.id,graph_digest=graph.execution_digest(),action=target.action,
                        preconditions=target.preconditions,postconditions=target.postconditions,binding=binding,
                        context_dependencies=deps,validation_evidence=(evidence,),expires_at=time.time()+3600)
                    if cert.binding not in [x.binding for x in certificates if x.original_node==target.id]: certificates.append(cert)
                else:
                    case=Case(input=trace['input'])
                    entries.append(ReusableDecision(node=target.id,input_constraints=trace['input'],dependencies=deps,
                        binding=binding,action=target.action,evidence=evidence,expires_at=time.time()+3600,
                        fingerprint=reuse_fingerprint(target.id,case,binding,deps,target.action)))
        graph=graph.model_copy(update={'certificates':tuple(certificates),'reuse':tuple(entries)})
        return validate_graph(graph,parent,self.settings)
