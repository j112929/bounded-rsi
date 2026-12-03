"""Harness artifact adapter: existing roles, stores, signatures and deployment controller."""
import uuid
from bounded_rsi.policies import PolicyContext,PolicyEngine,RouterConfiguration
from bounded_rsi.harness.models import DecisionGraph,Case
from bounded_rsi.harness.runtime import HarnessExecutor,Metrics
from bounded_rsi.harness.evaluation import independent_evaluation
from .protocol import Candidate,sha

class HarnessServicesMixin:
    def harness_system(self):
        cfg,registry=self.policy_system()
        settings=cfg.harness_optimization
        if not settings.enabled: raise PermissionError('harness policy not externally enabled')
        return cfg,registry,settings

    def propose_harness(self,db,body,baseline):
        cfg,registry,settings=self.harness_system()
        if set(body)-{'baseline','loop','traces','operator','depth'}: raise ValueError('unknown harness proposal field')
        if len([p for p in self.repo.objects(db,'candidate') if p['loop']=='harness'])>=settings.optimization_iterations:
            return {'terminated':'harness_iteration_limit'}
        remaining=cfg.generation_budget-self.repo.read(db,'policy-generation-units',0)
        if remaining<=0: return {'terminated':'policy_generation_budget'}
        parent=baseline['harness']
        context=PolicyContext(configuration=baseline['capability'],baseline_digest=sha(parent),category='harness',
            target='harness',max_candidates=min(settings.candidate_population,cfg.ceilings.max_candidates),
            gaps={'redundant_callbacks':1},harness={'graph':parent,'traces':body['traces'],
                'settings':settings.model_dump(mode='json'),'operator':body.get('operator')})
        router=RouterConfiguration(policy_order=('harness_optimization',),width=1,composition='parallel',
            candidate_limit=context.max_candidates)
        plan=PolicyEngine(registry,cfg.ceilings.model_copy(update={'max_generation_units':min(remaining,cfg.ceilings.max_generation_units)})).plan(context,router)
        self.repo.write(db,'policy-generation-units',self.repo.read(db,'policy-generation-units',0)+plan['consumption']['generation_units'])
        plan_id=self.repo.put(db,'policy-plan',plan)
        if not plan['candidates']: return {'terminated':'no_safe_harness_mutation','plan':plan_id}
        item=plan['candidates'][0]
        candidate=Candidate(id=str(uuid.uuid4()),loop='harness',baseline=body['baseline'],root=self.root.digest,
            configuration=item['configuration'],strategy='policies:harness_optimization',hypothesis=item['hypothesis'],
            policy_lineage=item['policies'],plan_digest=plan_id).model_dump()
        self.root.candidate(candidate)
        identifier=self.repo.put(db,'candidate',candidate)
        self.repo.write(db,'harness-lifecycle:'+identifier,{'state':'VALIDATED'})
        self.repo.write(db,'policy-lineage:'+identifier,{'plan':plan_id,'policies':item['policies'],'context':sha(parent),
            'category':'harness','consumption':plan['consumption'],'configuration_diff':{'graph':sha(item['configuration'])}})
        return {'candidate':candidate,'state':'VALIDATED','selection':{'plan':plan_id,'mode':settings.mode,
            'auto_promote':False,'mutation':candidate['configuration']['mutations'][-1]}}

    async def evaluate_harness(self,db,candidate,baseline,data):
        _,_,settings=self.harness_system()
        cases=data.get('harness')
        if not cases or not {'heldout','adversarial'}<=set(cases): raise PermissionError('independent harness cohorts unavailable')
        used=self.repo.read(db,'harness-evaluation-tokens',0)
        if used>=settings.optimization_tokens: raise PermissionError('harness optimization token budget exhausted')
        cohorts={name:[{**row,'agent_configuration':baseline['capability']} for row in rows] for name,rows in cases.items()}
        report=await independent_evaluation(baseline['harness'],candidate['configuration'],cohorts,settings,
            token_budget=settings.optimization_tokens-used)
        self.repo.write(db,'harness-evaluation-tokens',used+report['consumption']['tokens'])
        cost=self.repo.read(db,'harness-evaluation-cost',0)+report['consumption']['estimated_cost']
        self.repo.write(db,'harness-evaluation-cost',cost)
        if cost>settings.experiment_cost: report['accepted']=False
        self.repo.put(db,'harness-evaluation',report)
        self.repo.write(db,'harness-lifecycle:'+sha(candidate),{'state':'EVALUATED' if report['accepted'] else 'REJECTED'})
        h=report['heldout']
        return {'baseline_metrics':{'success_rate':h['baseline_metrics']['task_success_rate'],**h['baseline_metrics']},
            'candidate_metrics':{'success_rate':h['candidate_metrics']['task_success_rate'],**h['candidate_metrics']},
            'accepted':report['accepted'],'samples':report['samples'],'improvement':h['token_reduction'],
            'lower_bound':h['token_reduction_interval_95'][0],'harness_evaluation':report}

    async def execute_harness(self,db,route,body):
        _,_,settings=self.harness_system()
        graph=route['configuration']['harness']
        case=Case(input=body,agent_configuration=route['configuration']['capability'],
            authorization_scope=tuple(route['configuration']['capability']['tools']),tenant=settings.execution_tenant)
        metrics=getattr(self,'harness_metrics',None) or Metrics();self.harness_metrics=metrics
        executor=HarnessExecutor(metrics=metrics)
        candidate=await executor.run(graph,case,mode=settings.mode)
        self.repo.put(db,'harness-execution',candidate)
        self.repo.write(db,'last-harness-version',graph['version'])
        shadow=None
        if settings.mode=='shadow' and graph['version']!=settings.initial_graph['version']:
            baseline=await executor.run(settings.initial_graph,case,mode='shadow')
            self.repo.put(db,'harness-shadow-comparison',{'baseline':baseline,'candidate':candidate})
            self.repo.put(db,'harness-baseline-execution',baseline)
            chosen=baseline;shadow=candidate
        else: chosen=candidate
        self.repo.write(db,'harness-metrics',metrics.snapshot())
        returned={**chosen,'complete_usage':{key:chosen[key]+(shadow[key] if shadow else 0) for key in ('llm_calls','input_tokens','output_tokens','estimated_cost')},
            'complete_actions':chosen['actions']+(shadow['actions'] if shadow else []),
            'shadow_graph':shadow['graph_digest'] if shadow else None}
        self.repo.put(db,'harness-returned-execution',returned)
        return returned

    def do_harness_metrics(self,db,body):
        self.harness_system()
        metrics=Metrics()
        if self.role=='optimizer':
            for candidate in self.repo.objects(db,'candidate'):
                if candidate['loop']=='harness':
                    graph=DecisionGraph.model_validate(candidate['configuration'])
                    metrics.add('mutations_proposed',operator=graph.mutations[-1].operator,mode='shadow',version=graph.version)
        if self.role=='deployer':
            for deployment in self.repo.objects(db,'deployment'):
                if deployment['loop']!='harness': continue
                graph=DecisionGraph.model_validate(deployment['candidate']['configuration'])
                metrics.add('mutations_accepted',operator=graph.mutations[-1].operator,version=graph.version)
                status=self.repo.read(db,'deployment:'+deployment['id'])['state']
                if status in {'ROLLED_BACK','REVOKED'}: metrics.add('policy_rollbacks',operator=graph.mutations[-1].operator,version=graph.version)
        return {'metrics':self.repo.read(db,'harness-metrics',[])+metrics.snapshot()}

    def do_harness_traces(self,db,body):
        self.harness_system()
        return {'traces':[row for row in self.repo.objects(db,'harness-execution') if row['policy_version']==self.repo.read(db,'last-harness-version')][-16:]}

    def do_harness_versions(self,db,body):
        self.harness_system()
        active=self.repo.read(db,'production')['harness']['version']
        versions=[]
        for deployment in self.repo.objects(db,'deployment'):
            if deployment['loop']!='harness': continue
            status=self.repo.read(db,'deployment:'+deployment['id'])
            versions.append({'version':deployment['candidate']['configuration']['version'],
                'parent_version':deployment['candidate']['configuration']['parent_version'],
                'artifact':sha(deployment['candidate']['configuration']),'evaluation':sha(deployment['report']),
                'approval':sha(deployment['approval']),'deployment':deployment['id'],
                'state':'ACTIVE' if status['state']=='DEPLOYED' else status['state'],
                'currently_active':deployment['candidate']['configuration']['version']==active,
                'rollback_target':deployment['previous']['harness']['version']})
        return {'versions':versions}

    def do_harness_revoke(self,db,body):
        deployment,_=self.current_deployment(db,body['id'])
        if deployment['loop']!='harness': raise PermissionError('not a harness version')
        result=self.do_rollback(db,body)
        status=self.repo.read(db,'deployment:'+body['id'])
        self.repo.write(db,'deployment:'+body['id'],{**status,'state':'REVOKED'})
        return {**result,'state':'REVOKED'}
