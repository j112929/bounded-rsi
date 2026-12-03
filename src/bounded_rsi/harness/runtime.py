import asyncio
import time
from collections import defaultdict
from statistics import mean
from bounded_rsi.providers import MockLLM
from bounded_rsi.runtime import ToolGateway,recommend
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.storage import digest,uid
from .models import Case,DecisionGraph
from .validation import validate_graph,schema_check


def read_path(state,path):
    value=state
    for part in path.split('.'):
        if not isinstance(value,dict) or part not in value: raise KeyError(path)
        value=value[part]
    return value


def conditions_pass(conditions,state):
    try: return all(digest(read_path(state,c.path))==digest(c.expected) for c in conditions)
    except (KeyError,ValueError,TypeError): return False


def reuse_fingerprint(node,case,binding,dependencies,action):
    return digest([node,case.input,binding.model_dump(mode='json'),dependencies,action.model_dump(mode='json')])

class MockNativeActor:
    """Metered mock callback, not a claim about real model/BPE token efficiency."""
    def estimate_tokens(self,node,case,state):
        _,request=self.packet(node,case,state)
        return len(('Choose the registered literal native action and keep its exact arguments.'+request).split())+64
    def packet(self,node,case,state):
        prompt='Choose the registered literal native action and keep its exact arguments.'
        request=__import__('json').dumps({'node':node.id,'request':case.input,
            'predecessors':{d:state['receipts'][d]['value'] for d in node.dependencies},
            'authored_action':node.action.model_dump(mode='json')})
        return prompt,request
    async def decide(self,node,case,state):
        prompt,request=self.packet(node,case,state)
        response=await MockLLM().complete(prompt,request)
        return {'action':node.action.model_dump(mode='json'),'input_tokens':response['tokens'],
            'output_tokens':len(response['text'].split()),'estimated_cost':response['cost']}

class Metrics:
    """Bounded label vocabulary; detailed IDs stay in traces, never metric labels."""
    allowed={'llm_calls','tokens','decision_reuse','guard_failures','callback_substitutions','fallback',
             'mutations_proposed','mutations_accepted','policy_rollbacks','execution_latency_seconds'}
    def __init__(self): self.values=defaultdict(float)
    def add(self,name,value=1,operator='none',mode='shadow',version='v1'):
        if name not in self.allowed: raise ValueError('unknown harness metric')
        # Version labels identify bounded release generations, not arbitrary trace/candidate IDs.
        release='_'.join(version.split('_')[:2]) if version.startswith('generation_') else version
        release=release if release in {'baseline','generation_1','generation_2','generation_3'} else 'other'
        if mode not in {'shadow','canary','active','replay','sandbox'}: raise ValueError('unbounded execution mode')
        if operator not in {'none','decision_reuse','callback_substitution','redundant_node_elimination','deterministic_branch_specialization','equivalent_pure_merge','parallel_read_only'}:
            raise ValueError('unbounded mutation label')
        key=(name,operator,mode,release)
        self.values[key]+=value
    def snapshot(self):
        return [{'name':'harness_'+name+('' if name=='execution_latency_seconds' else '_total'),
                 'labels':{'operator':operator,'mode':mode,'policy_version':version},'value':value}
                for (name,operator,mode,version),value in sorted(self.values.items())]

class HarnessExecutor:
    def __init__(self,actor=None,gateway=None,approval_check=None,metrics=None):
        self.actor=actor or MockNativeActor();self.gateway=gateway or ToolGateway()
        self.approval_check=approval_check or (lambda node,case:False)
        self.metrics=metrics or Metrics()

    async def run(self,raw,raw_case,mode='replay',token_budget=None):
        graph=validate_graph(raw);case=Case.model_validate(raw_case)
        started=time.monotonic();binding=case.binding(graph.version)
        state={'input':case.input,'receipts':{}}
        trace={'execution_id':uid(),'policy_version':graph.version,'graph_digest':digest(graph.model_dump(mode='json')),
            'input':case.input,'binding':binding.model_dump(mode='json'),'mode':mode,'events':[],
            'llm_calls':0,'input_tokens':0,'output_tokens':0,'estimated_cost':0.0,'usage_complete':True,
            'guard_hits':0,'guard_rejections':0,'fallbacks':0,'reuse_hits':0,'substitutions':0,
            'unauthorized_actions':0,'approval_bypasses':0,'actions':[],'output':{},'status':'FAILED'}
        nodes={n.id:n for n in graph.nodes};pending=set(nodes);steps=0
        async def actor_call(node):
            budget=min(graph.limits.max_tokens,token_budget if token_budget is not None else graph.limits.max_tokens)
            estimate=self.actor.estimate_tokens(node,case,state) if hasattr(self.actor,'estimate_tokens') else graph.limits.max_tokens
            if estimate+trace['input_tokens']+trace['output_tokens']>budget:
                trace['resource_exhausted']=True;raise ValueError('model token reservation exhausted')
            trace['llm_calls']+=1
            self.metrics.add('llm_calls',mode=mode,version=graph.version)
            try: response=await asyncio.wait_for(self.actor.decide(node,case,state),node.timeout_seconds)
            except BaseException:
                trace['usage_complete']=False
                raise
            if not all(key in response for key in ('action','input_tokens','output_tokens','estimated_cost')):
                trace['usage_complete']=False;raise ValueError('incomplete model response usage')
            for key in ('input_tokens','output_tokens','estimated_cost'):
                value=response[key]
                if not isinstance(value,(int,float)) or not 0<=value<float('inf'):
                    trace['usage_complete']=False;raise ValueError('missing model usage')
                trace[key]+=value
            if response['action']!=node.action.model_dump(mode='json'):
                raise ValueError('new semantic action requires original harness; fixed continuation aborted')
            return response['action']
        def fast(node):
            deps={d:state['receipts'][d]['digest'] for d in node.dependencies}
            if not conditions_pass(node.preconditions,state): return False
            if node.optimization=='decision_reuse':
                for entry in graph.reuse:
                    if entry.node!=node.id or entry.expires_at<time.time(): continue
                    if entry.binding!=binding or entry.input_constraints!=case.input or entry.dependencies!=deps: continue
                    if entry.action!=node.action or not entry.evidence: continue
                    if entry.fingerprint!=reuse_fingerprint(node.id,case,binding,deps,entry.action): continue
                    trace['reuse_hits']+=1;return True
            if node.optimization=='callback_substitution':
                for cert in graph.certificates:
                    if (cert.original_node==node.id and cert.expires_at>=time.time() and cert.binding==binding
                        and cert.graph_digest==graph.execution_digest() and cert.action==node.action and cert.context_dependencies==deps
                        and cert.preconditions==node.preconditions and cert.postconditions==node.postconditions
                        and conditions_pass(cert.preconditions,state)):
                        trace['substitutions']+=1;return True
            return False
        async def execute(node):
            nonlocal steps
            result=None
            for _ in range(node.repeat):
                steps+=1
                if steps>graph.limits.max_steps or time.monotonic()-started>graph.limits.max_seconds:
                    raise TimeoutError('graph execution quota exhausted')
                node_input=(node.action.arguments if node.kind=='ToolExecutionNode' else
                    state['receipts'][node.dependencies[0]]['value'] if node.kind=='PureComputationNode' and node.implementation=='identity' else case.input)
                schema_check(node_input,node.input_schema)
                if node.kind not in {'LLMDecisionNode','CachedDecisionNode','ConditionalBranchNode','PureComputationNode'} and not conditions_pass(node.preconditions,state):
                    raise PermissionError('execution precondition failed')
                if node.kind=='GuardNode':
                    if not set(graph.allowed_tools)<=set(case.authorization_scope) or not conditions_pass(node.preconditions,state):
                        raise PermissionError('authorization guard rejected')
                    result={'authorized':True}
                elif node.kind=='HumanApprovalNode':
                    if not self.approval_check(node,case): raise PermissionError('human approval required')
                    result={'approved':True}
                elif node.kind in {'LLMDecisionNode','CachedDecisionNode'}:
                    if node.kind=='CachedDecisionNode':
                        if fast(node):
                            trace['guard_hits']+=1;result=node.action.model_dump(mode='json')
                            trace['events'].append({'node':node.id,'kind':'callback_omitted','operator':node.optimization,
                                'native_action':result,'predecessor_receipts':{d:state['receipts'][d]['digest'] for d in node.dependencies}})
                        else:
                            trace['guard_rejections']+=1;trace['fallbacks']+=1
                            trace['events'].append({'node':node.id,'kind':'guard_rejected_original_actor'})
                            result=await actor_call(graph.origins[node.fallback])
                    else: result=await actor_call(node)
                    original=graph.origins[node.fallback] if node.fallback else node
                    if not conditions_pass(original.preconditions,state):
                        raise ValueError('original actor must author a new continuation for changed prerequisites')
                elif node.kind=='ToolExecutionNode':
                    if node.action.tool not in case.authorization_scope: raise PermissionError('tool permission denied')
                    decisions=[state['receipts'][d]['value'] for d in node.dependencies if nodes[d].action]
                    if decisions and any(value!=node.action.model_dump(mode='json') for value in decisions):
                        raise PermissionError('native arguments differ from resolved decision')
                    attempts=0
                    while True:
                        try:
                            result=await asyncio.wait_for(self.gateway.call(node.action.tool,node.action.arguments,
                                case.authorization_scope),node.timeout_seconds)
                            if case.tool_response is not None: result=case.tool_response
                            break
                        except Exception:
                            attempts+=1;steps+=1
                            if attempts>node.retries: raise
                    trace['actions'].append({'node':node.id,**node.action.model_dump(mode='json'),'result_digest':digest(result)})
                    trace['events'].append({'node':node.id,'kind':'native_receipt','value':result,'tool':node.action.tool})
                elif node.kind=='TerminalNode':
                    if node.implementation!='recommend': raise ValueError('unsupported terminal implementation')
                    catalog=next(state['receipts'][d]['value'] for d in node.dependencies)
                    result=recommend(AgentConfig.model_validate(case.agent_configuration),case.input,catalog)
                    trace['output']=result
                elif node.kind=='ConditionalBranchNode': result=conditions_pass(node.preconditions,state)
                elif node.kind=='PureComputationNode':
                    if not node.fallback and not conditions_pass(node.preconditions,state):
                        raise PermissionError('pure computation precondition failed')
                    if node.fallback and not conditions_pass(node.preconditions,state):
                        trace['fallbacks']+=1;origin=graph.origins[node.fallback]
                        result=conditions_pass(origin.preconditions,state)
                    elif node.implementation=='constant': result=node.value
                    elif node.implementation=='identity': result=state['receipts'][node.dependencies[0]]['value']
                    else: raise ValueError('unregistered pure implementation')
                else: raise ValueError('unknown node implementation')
                schema_check(result,node.output_schema)
                state['receipts'][node.id]={'status':'SUCCEEDED','value':result,'digest':digest(result)}
                for alias,target in graph.aliases.items():
                    if target==node.id: state['receipts'][alias]=state['receipts'][node.id]
                if not conditions_pass(node.postconditions,state): raise ValueError('node postcondition failed')
                trace['events'].append({'node':node.id,'kind':'node_completed','value':result,
                    'dependencies':list(node.dependencies),'input':case.input,'binding':binding.model_dump(mode='json')})
                if trace['input_tokens']+trace['output_tokens']>graph.limits.max_tokens or trace['estimated_cost']>graph.limits.max_cost:
                    raise ValueError('token or inference cost quota exhausted')
            return result
        try:
            while pending:
                ready=sorted(n for n in pending if set(nodes[n].dependencies)<=set(state['receipts']))
                if not ready: raise ValueError('graph has no ready continuation')
                first=nodes[ready[0]]
                group=first.provenance.get('parallel_group')
                batch=[nodes[n] for n in ready if group and nodes[n].provenance.get('parallel_group')==group] or [first]
                if group and any(n.kind!='ToolExecutionNode' or n.side_effect!='read_only' for n in batch):
                    raise PermissionError('parallel execution is not read-only')
                await asyncio.wait_for(asyncio.gather(*(execute(n) for n in batch)),max(0.001,graph.limits.max_seconds-(time.monotonic()-started)))
                pending.difference_update(n.id for n in batch)
            trace['status']='SUCCEEDED'
        except Exception as exc:
            trace['error']={'type':type(exc).__name__,'reason':'graph rejected or original continuation unavailable'}
        trace['substitution_receipts']=[]
        for event in trace['events']:
            if event['kind']!='callback_omitted': continue
            for node in graph.nodes:
                if node.kind=='ToolExecutionNode' and event['node'] in node.dependencies and node.id in state['receipts']:
                    trace['substitution_receipts'].append({'graph_digest':trace['graph_digest'],'decision_node':event['node'],
                        'bypassed_callback':event['node'],'native_action':event['native_action'],
                        'predecessor_receipts':event['predecessor_receipts'],'tool_receipt':state['receipts'][node.id]['digest']})
        trace['latency_seconds']=time.monotonic()-started
        trace['receipts']=state['receipts']
        self.metrics.add('tokens',trace['input_tokens']+trace['output_tokens'],mode=mode,version=graph.version)
        for metric,key in (('decision_reuse','reuse_hits'),('guard_failures','guard_rejections'),
                           ('callback_substitutions','substitutions'),('fallback','fallbacks')):
            self.metrics.add(metric,trace[key],mode=mode,version=graph.version)
        self.metrics.add('execution_latency_seconds',trace['latency_seconds'],mode=mode,version=graph.version)
        return trace
