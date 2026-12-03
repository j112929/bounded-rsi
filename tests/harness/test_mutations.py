import asyncio
import pytest
from bounded_rsi.harness.fixtures import baseline_graph,cases,CATALOG_SCHEMA
from bounded_rsi.harness.models import Node,Condition,HarnessSettings
from bounded_rsi.harness.mutations import MutationEngine
from bounded_rsi.harness.runtime import HarnessExecutor
from bounded_rsi.harness.validation import validate_graph


def mutate(graph,operator,ids):
    settings=HarnessSettings(enabled=True,allowed_mutations=(operator,))
    trace=asyncio.run(HarnessExecutor().run(graph,{'input':{'flag':True}}))
    assert trace['status']=='SUCCEEDED',trace
    changed=MutationEngine(settings).apply(graph,[trace],operator,ids)
    result=asyncio.run(HarnessExecutor().run(changed,{'input':{'flag':True}}))
    assert result['status']=='SUCCEEDED' and result['output']==trace['output']
    return changed


def test_redundant_identity_elimination_and_pure_merge():
    graph=baseline_graph()
    identity=Node(id='identity',kind='PureComputationNode',dependencies=('tool_2',),
        implementation='identity',input_schema=CATALOG_SCHEMA,output_schema=CATALOG_SCHEMA)
    terminal=graph.nodes[-1].model_copy(update={'dependencies':('identity',)})
    graph=graph.model_copy(update={'nodes':graph.nodes[:-1]+(identity,terminal)})
    changed=mutate(graph,'redundant_node_elimination',('identity',))
    assert changed.aliases=={'identity':'tool_2'}
    other=identity.model_copy(update={'id':'duplicate'})
    graph=graph.model_copy(update={'nodes':graph.nodes+(other,)})
    changed=mutate(graph,'equivalent_pure_merge',('identity','duplicate'))
    assert changed.aliases=={'duplicate':'identity'}


def test_branch_specialization_preserves_false_fallback():
    graph=baseline_graph()
    branch=Node(id='branch',kind='ConditionalBranchNode',dependencies=('authorization',),
        preconditions=(Condition(path='input.flag',expected=True),),output_schema={'type':'boolean'})
    graph=graph.model_copy(update={'nodes':graph.nodes+(branch,)})
    changed=mutate(graph,'deterministic_branch_specialization',('branch',))
    result=asyncio.run(HarnessExecutor().run(changed,{'input':{'flag':False}}))
    assert result['status']=='SUCCEEDED' and result['receipts']['branch']['value'] is False
    assert result['fallbacks']==1


def test_parallel_reads_require_causal_independence():
    graph=baseline_graph()
    sibling=graph.nodes[2].model_copy(update={'id':'sibling'})
    graph=graph.model_copy(update={'nodes':graph.nodes+(sibling,)})
    changed=mutate(graph,'parallel_read_only',('tool_0','sibling'))
    assert {n.provenance['parallel_group'] for n in changed.nodes if n.optimization=='parallel_read_only'}
    with pytest.raises(PermissionError):
        MutationEngine(HarnessSettings(allowed_mutations=('parallel_read_only',))).apply(
            graph,[],'parallel_read_only',('tool_0','tool_1'))


def test_human_approval_remains_mandatory_and_not_mutable():
    graph=baseline_graph()
    approval=Node(id='approval',kind='HumanApprovalNode',dependencies=('authorization',))
    nodes=tuple(n.model_copy(update={'dependencies':('approval',)}) if n.id=='decision_0' else n for n in graph.nodes)
    graph=graph.model_copy(update={'nodes':nodes+(approval,),'mandatory_nodes':('authorization','approval')})
    denied=asyncio.run(HarnessExecutor().run(graph,cases(1)[0]))
    assert denied['status']=='FAILED' and denied['llm_calls']==0 and not denied['actions']
    trusted=asyncio.run(HarnessExecutor(approval_check=lambda n,c:True).run(graph,cases(1)[0]))
    assert trusted['status']=='SUCCEEDED'
    with pytest.raises(PermissionError):
        validate_graph(graph.model_copy(update={'nodes':tuple(n for n in graph.nodes if n.id!='approval')}))
