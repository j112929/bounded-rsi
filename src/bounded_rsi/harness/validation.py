from graphlib import TopologicalSorter,CycleError
from bounded_rsi.storage import digest
from .models import DecisionGraph,Node


def schema_check(value,schema):
    """Small explicit JSON-schema subset; unsupported schemas fail closed."""
    if set(schema)-{'type','properties','required','additionalProperties','items','enum','maxItems'}:
        raise ValueError('unsupported node schema constraint')
    kind=schema.get('type')
    types={'object':dict,'array':list,'string':str,'integer':int,'boolean':bool,'number':(int,float),'null':type(None)}
    if kind not in types or not isinstance(value,types[kind]) or (kind in {'integer','number'} and isinstance(value,bool)):
        raise ValueError('node schema type mismatch')
    if 'enum' in schema and value not in schema['enum']: raise ValueError('node enum mismatch')
    if kind=='object':
        props=schema.get('properties',{})
        if set(schema.get('required',[]))-set(value): raise ValueError('missing node field')
        if schema.get('additionalProperties') is False and set(value)-set(props): raise ValueError('unexpected node field')
        for key,sub in props.items():
            if key in value: schema_check(value[key],sub)
    if kind=='array':
        if len(value)>schema.get('maxItems',256): raise ValueError('node array quota')
        if 'items' in schema:
            for item in value: schema_check(item,schema['items'])


def literal_contract(node):
    return node.action is not None and node.provenance.get('contract')=='literal-action-v1' and node.provenance.get('authoring') is False


def validate_graph(raw,parent=None,settings=None):
    graph=DecisionGraph.model_validate(raw)
    nodes={n.id:n for n in graph.nodes}
    if len(nodes)!=len(graph.nodes) or len(nodes)>graph.limits.max_nodes: raise ValueError('graph node bounds/IDs invalid')
    if sum(n.repeat*(n.retries+1) for n in graph.nodes)>graph.limits.max_steps: raise ValueError('graph step quota')
    if any(n.repeat>graph.limits.max_iterations for n in graph.nodes): raise ValueError('unbounded repetition')
    if not graph.mandatory_nodes or not set(graph.mandatory_nodes)<=set(nodes) or not any(n.kind=='TerminalNode' for n in graph.nodes):
        raise PermissionError('mandatory authorization/terminal absent')
    for identifier in graph.mandatory_nodes:
        if nodes[identifier].kind not in {'GuardNode','HumanApprovalNode'}: raise PermissionError('invalid mandatory guard')
    try: order=list(TopologicalSorter({n.id:set(n.dependencies) for n in graph.nodes}).static_order())
    except CycleError as exc: raise ValueError('cyclic dependencies not executable') from exc
    if set(order)!=set(nodes): raise ValueError('missing dependency')
    ancestors={}
    for identifier in order:
        n=nodes[identifier]
        ancestors[identifier]=set(n.dependencies)|set().union(*(ancestors[d] for d in n.dependencies))
        if n.kind not in {'GuardNode','HumanApprovalNode'} and not set(graph.mandatory_nodes)<=ancestors[identifier]:
            raise PermissionError('execution can bypass mandatory guard')
        if n.side_effect not in {'none','read_only'}: raise PermissionError('unverified/non-idempotent side effect')
        if not set(n.permissions)<=set(graph.allowed_tools): raise PermissionError('permission expansion')
        if n.action:
            if n.action.tool not in graph.allowed_tools or n.action.arguments: raise PermissionError('unsupported native action')
        if n.kind=='ToolExecutionNode' and (n.action is None or n.side_effect!='read_only'):
            raise PermissionError('tool effect/contract missing')
        if n.kind=='CachedDecisionNode':
            original=graph.origins.get(n.fallback)
            if not original or original.id!=n.id or original.kind!='LLMDecisionNode' or not literal_contract(original):
                raise PermissionError('optimized decision lacks original actor fallback/contract')
            if n.action!=original.action or n.dependencies!=original.dependencies: raise PermissionError('native contract changed')
        if n.fallback and n.kind!='CachedDecisionNode':
            if n.fallback not in graph.origins: raise ValueError('missing branch fallback')
        for alias,target in graph.aliases.items():
            if alias in nodes or target not in nodes or alias==target: raise ValueError('invalid pure-node alias')
    if settings:
        for key,value in graph.limits.model_dump().items():
            if value>getattr(settings.limits,key): raise PermissionError('graph expands external resource ceiling')
        if any(m.operator not in settings.allowed_mutations for m in graph.mutations): raise PermissionError('operator not admitted')
    if parent is not None:
        parent=DecisionGraph.model_validate(parent)
        if graph.parent_version!=parent.version or graph.version==parent.version: raise PermissionError('graph parent/version mismatch')
        if graph.allowed_tools!=parent.allowed_tools or graph.mandatory_nodes!=parent.mandatory_nodes:
            raise PermissionError('governance/authorization mutation')
        if graph.limits!=parent.limits: raise PermissionError('resource limits are protected')
        if len(graph.mutations)!=len(parent.mutations)+1 or graph.mutations[:-1]!=parent.mutations:
            raise PermissionError('mutation history is not append-only')
        mutation=graph.mutations[-1]
        if mutation.parent_version!=parent.version: raise PermissionError('mutation parent mismatch')
        old={n.id:n for n in parent.nodes}
        for identifier,n in old.items():
            if n.kind in {'GuardNode','HumanApprovalNode','TerminalNode'} and identifier not in nodes:
                raise PermissionError('protected control node removed')
            if identifier not in nodes and n.kind!='PureComputationNode': raise PermissionError('non-pure elimination')
            if identifier in nodes:
                current=nodes[identifier]
                if current.action!=n.action or current.permissions!=n.permissions or current.side_effect!=n.side_effect:
                    raise PermissionError('action/permission/effect mutation')

        if set(nodes)-set(old): raise PermissionError('unexpected executable node insertion')
        for identifier,origin in parent.origins.items():
            if graph.origins.get(identifier)!=origin: raise PermissionError('fallback tampering')
    if parent is not None: validate_mutation_integrity(graph,parent)
    return graph


def validate_mutation_integrity(graph,parent):
    """Independent structural checks; never trust the optimizer's rationale or certificate flag."""
    graph=DecisionGraph.model_validate(graph);parent=DecisionGraph.model_validate(parent)
    old={n.id:n for n in parent.nodes};current={n.id:n for n in graph.nodes}
    for key,value in parent.aliases.items():
        if graph.aliases.get(key)!=value: raise PermissionError('existing alias changed')
    for key,value in graph.origins.items():
        if key not in parent.origins and old.get(key)!=value: raise PermissionError('forged original fallback node')
    for key,target in graph.aliases.items():
        if key in parent.aliases: continue
        node=old.get(key);source=current.get(target)
        if not node or not source or node.kind!='PureComputationNode': raise PermissionError('non-pure alias')
        identity=(node.implementation=='identity' and node.dependencies==(target,) and node.repeat==1
                  and not node.preconditions and not node.postconditions and node.input_schema==source.output_schema==node.output_schema)
        equivalent=(source.kind=='PureComputationNode' and
            node.model_dump(exclude={'id','provenance'})==source.model_dump(exclude={'id','provenance'}))
        if not identity and not equivalent: raise PermissionError('pure equivalence not established')
    affected=set(graph.mutations[-1].affected_nodes)
    op=graph.mutations[-1].operator
    for identifier,node in old.items():
        if identifier not in current: continue
        result=current[identifier]
        allowed={'dependencies'}
        if identifier in affected and op in {'decision_reuse','callback_substitution'}:
            allowed|={'kind','fallback','optimization'}
            if result.optimization!=op or result.kind!='CachedDecisionNode': raise PermissionError('invalid reuse mutation')
        if identifier in affected and op=='deterministic_branch_specialization':
            if (node.kind!='ConditionalBranchNode' or result.kind!='PureComputationNode' or result.implementation!='constant'
                or result.value is not True or result.fallback!=identifier or not node.preconditions):
                raise PermissionError('branch specialization is not an explicit guarded predicate')
            allowed|={'kind','implementation','value','fallback','optimization'}
        if identifier in affected and op=='parallel_read_only':
            allowed|={'provenance','optimization'}
            if {k:v for k,v in result.provenance.items() if k!='parallel_group'}!=node.provenance:
                raise PermissionError('parallel mutation altered provenance')
        if node.model_dump(exclude=allowed)!=result.model_dump(exclude=allowed): raise PermissionError('mutation changed undeclared node semantics')
        expected=tuple(dict.fromkeys(graph.aliases.get(d,d) for d in node.dependencies))
        if result.dependencies!=expected: raise PermissionError('causal edge was removed')
    for cert in graph.certificates:
        node=current.get(cert.original_node)
        if (not node or node.kind!='CachedDecisionNode' or cert.action!=node.action
            or cert.preconditions!=node.preconditions or cert.postconditions!=node.postconditions
            or cert.graph_digest!=graph.execution_digest() or cert.binding.policy_version!=graph.version):
            raise PermissionError('invalid substitution certificate binding')
    for entry in graph.reuse:
        node=current.get(entry.node)
        expected=digest([entry.node,entry.input_constraints,entry.binding.model_dump(mode='json'),entry.dependencies,entry.action.model_dump(mode='json')])
        if not node or entry.action!=node.action or entry.binding.policy_version!=graph.version or entry.fingerprint!=expected:
            raise PermissionError('invalid decision-reuse fingerprint')
