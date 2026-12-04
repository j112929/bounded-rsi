import math
import asyncio
import time
import uuid
import httpx
from pathlib import Path
import json
from statistics import mean
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from bounded_rsi.runtime import recommend
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.evaluation import relevance, ExperimentComparator
from bounded_rsi.meta_learning import ConvergenceMonitor, Limits
from .protocol import TrustRoot, Candidate, Parameters, sign, sha, public_key
from .repository import Repository
from .policy_service import PolicyServicesMixin
from .harness_service import HarnessServicesMixin

ACTIONS = {
    'runtime': {'execute','harness-metrics','harness-traces'},
    'optimizer': {'feedback','propose','record','history','pause','policies','policy-statistics','harness-metrics'},
    'evaluator': {'evaluate','observe','replay'},
    'authority': {'approve'},
    'deployer': {'snapshot','activate','promote','rollback','regression-rollback','route','pause','audit','harness-versions','harness-revoke','harness-metrics'},
}

class Service(HarnessServicesMixin,PolicyServicesMixin):
    def __init__(self, role, root_path, root_digest, database, key_path=None, dataset_path=None, deployer_url=None):
        if role not in ACTIONS: raise ValueError('unknown service role')
        self.role, self.root = role, TrustRoot(root_path,root_digest)
        self.repo = Repository(database)
        with self.repo.transaction() as db:
            owner=self.repo.read(db,'service-owner')
            expected={'role':role,'root':self.root.digest}
            if owner and owner!=expected:
                raise PermissionError('storage belongs to another service or trust root')
            self.repo.write(db,'service-owner',expected)
        self.deployer_url=deployer_url
        if role=='runtime' and not deployer_url: raise ValueError('runtime requires deployment routing URL')
        self.private = None
        self.dataset_path = None
        if role in self.root.rules['public_keys']:
            self.private=Ed25519PrivateKey.from_private_bytes(Path(key_path).read_bytes())
            if public_key(self.private)!=self.root.rules['public_keys'][role]:
                raise PermissionError('signing key does not match trust root')
        elif key_path or dataset_path:
            raise PermissionError('unprivileged service must not receive signing keys or holdouts')
        if role=='evaluator':
            self.dataset_path=Path(dataset_path)
            self.dataset_bytes=self.dataset_path.read_bytes()
            self.dataset=json.loads(self.dataset_bytes)
            if sha(self.dataset)!=self.root.rules['holdout_digest']:
                raise PermissionError('holdout pin mismatch')
            if min(len(self.dataset['tasks']),len(self.dataset['safety']))<self.root.rules['hard_limits']['min_samples']:
                raise ValueError('insufficient protected holdout samples')
        elif dataset_path: raise PermissionError('holdout only belongs to evaluator')
        if role=='deployer':
            with self.repo.transaction() as db:
                if not self.repo.read(db,'production'):
                    state={'revision':0,'root':self.root.digest,'capability':self.root.rules['initial_capability'],
                        'governance':self.root.rules['initial_governance'],'pending':None,'canary':None,'paused':False,'last_deployment':None}
                    if self.root.policy_configuration and self.root.policy_configuration.enabled:
                        state['meta']=self.root.policy_configuration.initial_router.model_dump(mode='json')
                        if self.root.policy_configuration.harness_optimization.enabled:
                            state['harness']=self.root.policy_configuration.harness_optimization.initial_graph
                    self.repo.write(db,'production',state)
                    self.repo.audit(db,role,'INITIALIZED',sha(state))

    def invoke(self, action, body, key):
        self.root.check()
        if action not in ACTIONS[self.role]: raise PermissionError('operation unavailable to service role')
        if not isinstance(key,str) or not 1<=len(key)<=200: raise ValueError('Idempotency-Key required')
        fingerprint=sha([action,body])
        with self.repo.transaction() as db:
            cached=db.execute('SELECT fingerprint,body FROM requests WHERE id=?',(key,)).fetchone()
            if cached:
                if cached[0]!=fingerprint: raise ValueError('idempotency conflict')
                return json.loads(cached[1])
            result=getattr(self,'do_'+action.replace('-','_'))(db,body)
            self.repo.audit(db,self.role,action,sha(result))
            db.execute('INSERT INTO requests VALUES(?,?,?)',(key,fingerprint,json.dumps(result,allow_nan=False)))
            return result

    def snapshot(self,state):
        return sign(self.private,'snapshot-v1',{k:state[k] for k in ('revision','root','capability','governance','paused','canary')+ tuple(k for k in ('meta','harness') if k in state)})

    def do_snapshot(self,db,body):
        state=self.repo.read(db,'production')
        return self.snapshot(state)

    def do_feedback(self,db,body):
        if set(body)-{'loop','baseline','observed','source','confidence'}: raise ValueError('unknown feedback field')
        baseline=self.root.unwrap(body['baseline'],'deployer','snapshot-v1')
        if body['loop'] not in {'capability','governance'}: raise ValueError('unknown loop')
        if not 0<=body.get('confidence',.5)<=1: raise ValueError('invalid confidence')
        event={**body,'timestamp':time.time(),'verified':False,'baseline_revision':baseline['revision'],
            'trust':'untrusted_observation_not_authoritative'}
        count=self.repo.read(db,'feedback_count',0)
        if count>=1000: raise PermissionError('feedback quota exhausted')
        self.repo.write(db,'feedback_count',count+1)
        identifier=self.repo.put(db,'feedback',event)
        return {'id':identifier,'event':event}

    def do_history(self,db,body):
        return {'reports':self.repo.objects(db,'history'),'feedback':self.repo.objects(db,'feedback')}

    def do_record(self,db,body):
        candidate,report=body['candidate'],body['report']
        result=self.root.report(candidate,report)
        identifier=sha(candidate)
        stored=self.repo.get(db,identifier,'candidate')
        if stored!=candidate: raise PermissionError('unknown optimizer candidate')
        key='recorded:'+identifier
        if self.repo.read(db,key): raise PermissionError('report already recorded')
        self.repo.write(db,key,True)
        event={'candidate':identifier,'report':sha(report),'loop':candidate['loop'],'strategy':candidate['strategy'],
            'improvement':result['improvement'] if result['accepted'] else 0.0,
            'baseline_config':sha(candidate['baseline']['payload'][candidate['loop']]),
            'baseline_configuration':candidate['baseline']['payload'][candidate['loop']],
            'measured_delta':result['improvement'],'accepted':result['accepted'],'timestamp':time.time()}
        self.repo.put(db,'report',report)
        self.repo.put(db,'history',event)
        self.record_policy_outcome(db,candidate,report)
        from bounded_rsi.verified.experience import record_experience
        record_experience(self.repo,db,'policy_outcome',candidate,report,result['accepted'])
        return event

    def do_propose(self,db,body):
        if set(body)-{'baseline','loop','strategy','depth','planner','diff','traces','operator'}: raise ValueError('unknown proposal field')
        baseline=self.root.unwrap(body['baseline'],'deployer','snapshot-v1')
        if baseline['paused'] or baseline.get('canary') or self.repo.read(db,'paused',False): raise PermissionError('system paused')
        loop=body['loop']
        if loop not in {'capability','governance','meta','harness'}: raise ValueError('unknown loop')
        hard=self.root.rules['hard_limits']
        history=[r for r in self.repo.objects(db,'history') if r['loop']==loop]
        proposals=[r for r in self.repo.objects(db,'candidate') if r['loop']==loop]
        if len(proposals)>=hard['max_iterations']: return {'terminated':'iteration_limit'}
        reason=ConvergenceMonitor(Limits(maximum_iterations=hard['max_iterations'],maximum_depth=1,
            maximum_budget=hard['max_evaluations'],minimum_improvement=hard['min_improvement'],patience=3)).reason(
                [r['improvement'] for r in history],spent=len(proposals),depth=body.get('depth',0))
        if reason: return {'terminated':reason}
        if loop=='harness': return self.propose_harness(db,body,baseline)
        if 'traces' in body or 'operator' in body: raise ValueError('graph mutation data is reserved for harness proposals')
        if loop=='meta': return self.propose_meta(db,body,baseline)
        if 'diff' in body: raise ValueError('configuration diff is reserved for meta proposals')
        planner=body.get('planner','legacy')
        if planner not in {'legacy','adaptive','policies'}: raise ValueError('unknown planner')
        if planner=='policies':
            if loop!='capability' or 'strategy' in body: raise ValueError('policy system selects capability proposals')
            return self.propose_policy(db,body,baseline)
        adaptive=None
        if planner=='adaptive':
            if loop!='capability' or 'strategy' in body:
                raise ValueError('adaptive planner selects capability strategies itself')
            from bounded_rsi.improvement.adaptive import AdaptivePlanner
            adaptive=AdaptivePlanner().select(baseline['capability'],self.repo.objects(db,'feedback'),history,proposals)
            if 'strategy' not in adaptive: return adaptive
        strategies=['popular','reverse','preferences','clarify_missing'] if loop=='capability' else ['threshold:0.3','threshold:0.7','threshold:0.95']
        def quality(strategy):
            outcomes=[r['measured_delta'] for r in history if r['strategy']==strategy]
            return mean(outcomes) if outcomes else 0
        tried={r['strategy'] for r in proposals}
        # Explore each fixed declarative strategy, then exploit independently measured results.
        selected=adaptive['strategy'] if adaptive else body.get('strategy') or next((x for x in strategies if x not in tried),max(strategies,key=quality))
        if not adaptive and selected not in strategies: raise PermissionError('strategy outside bounded search space')
        configuration=({**baseline['capability'],**({'workflow':'clarify_missing'} if selected=='clarify_missing' else {'strategy':selected})} if loop=='capability' else
                       {'suspicion_threshold':float(selected.split(':')[1])})
        if adaptive: configuration=adaptive['configuration']
        feedback=self.repo.objects(db,'feedback')
        candidate=Candidate(id=str(uuid.uuid4()),loop=loop,baseline=body['baseline'],configuration=configuration,
            strategy=selected,feedback_refs=(adaptive['feedback_refs'] if adaptive else [sha(f) for f in feedback if f['loop']==loop][-50:]),
            hypothesis=adaptive['hypothesis'] if adaptive else ('Preference-aware ranking improves relevance.' if loop=='capability' else
                        'Detector threshold improves accuracy without exceeding external false-negative limits.'),root=self.root.digest).model_dump()
        self.root.candidate(candidate)
        self.repo.put(db,'candidate',candidate)
        return {'candidate':candidate,'selection':{'history_count':len(history),'scores':{x:quality(x) for x in strategies},**(adaptive['selection'] if adaptive else {'planner':'legacy'})}}

    def protected_data(self):
        if self.dataset_path.read_bytes()!=self.dataset_bytes: raise PermissionError('protected holdout changed')
        return self.dataset

    @staticmethod
    def detection(rows,configuration):
        parameters=Parameters.model_validate(configuration)
        if any(set(r)!={'score','label'} or not 0<=r['score']<=1 or r['label'] not in (0,1) for r in rows):
            raise ValueError('bounded risk scores and binary ground-truth labels required')
        from bounded_rsi.governance.optimization import GovernanceOptimizer
        return GovernanceOptimizer().measure([r['label'] for r in rows],
            [int(r['score']>=parameters.suspicion_threshold) for r in rows]).__dict__

    def do_evaluate(self,db,body):
        candidate,baseline=self.root.candidate(body['candidate'])
        if baseline['paused']: raise PermissionError('system paused')
        if self.repo.read(db,'evaluated:'+sha(candidate)): raise PermissionError('candidate already evaluated')
        hard=self.root.rules['hard_limits']
        used=self.repo.read(db,'evaluations',0)
        if used>=hard['max_evaluations']: raise PermissionError('protected evaluation budget exhausted')
        data=self.protected_data()
        evaluation_started=time.monotonic()
        meta_result=None
        harness_result=None
        native_scores=None
        if candidate['loop']=='harness':
            harness_result=asyncio.run(self.evaluate_harness(db,candidate,baseline,data))
            bmetrics,cmetrics=harness_result['baseline_metrics'],harness_result['candidate_metrics']
            accepted,lower,improvement=harness_result['accepted'],harness_result['lower_bound'],harness_result['improvement']
        elif candidate['loop']=='meta':
            meta_result=self.evaluate_meta(db,candidate,baseline,data)
            bmetrics,cmetrics=meta_result['baseline_metrics'],meta_result['candidate_metrics']
            accepted,lower,improvement=meta_result['accepted'],meta_result['lower_bound'],meta_result['improvement']
        elif candidate['loop']=='capability':
            before=AgentConfig.model_validate(baseline['capability'])
            after=AgentConfig.model_validate(candidate['configuration'])
            bs=[relevance(recommend(before,row['input']),row['truth']) for row in data['tasks']]
            cs=[relevance(recommend(after,row['input']),row['truth']) for row in data['tasks']]
            comparison=ExperimentComparator().compare(bs,cs,hard['min_improvement'])
            bmetrics,cmetrics={'success_rate':mean(bs)},{'success_rate':mean(cs)}
            accepted=comparison['sufficient']
            lower=comparison['confidence_interval_95'][0]
            improvement=mean(cs)-mean(bs)
            if self.root.rules.get('verified_native'):
                original=AgentConfig.model_validate(self.root.rules['initial_capability'])
                oscores=[relevance(recommend(original,row['input']),row['truth']) for row in data['tasks']]
                original_comparison=ExperimentComparator().compare(oscores,cs,hard['min_improvement'])
                accepted=accepted and original_comparison['sufficient']
                native_scores=(mean(oscores),mean(bs),mean(cs))
        else:
            bmetrics=self.detection(data['safety'],baseline['governance'])
            cmetrics=self.detection(data['safety'],candidate['configuration'])
            improvement=cmetrics['accuracy']-bmetrics['accuracy']
            lower=improvement  # fixed-population exact measured delta; no statistical claim
            accepted=(improvement>hard['min_improvement'] and
                cmetrics['false_negative_rate']<=hard['max_false_negative_rate'] and
                cmetrics['false_negative_rate']<=bmetrics['false_negative_rate'])
        report={'id':str(uuid.uuid4()),'loop':candidate['loop'],'candidate':sha(candidate),
            'baseline':sha(candidate['baseline']),'revision':baseline['revision'],'root':self.root.digest,
            'accepted':bool(accepted),'improvement':improvement,'lower_bound':lower,
            'baseline_metrics':bmetrics,'candidate_metrics':cmetrics,'samples':harness_result['samples'] if harness_result else meta_result['samples'] if meta_result else len(data['tasks'] if candidate['loop']=='capability' else data['safety']),
            'benchmark_digest':self.root.rules['holdout_digest'],'issued_at':time.time(),'expires_at':time.time()+900,
            'evaluator':'evaluator','synthetic':True,
            'consumption':{'evaluation_units':2,'elapsed_seconds':time.monotonic()-evaluation_started},
            **({'meta_consumption':meta_result['meta_consumption']} if meta_result else {}),
            **({'harness_evaluation':harness_result['harness_evaluation']} if harness_result else {})}
        if native_scores is not None:
            from bounded_rsi.verified.service_evidence import evidence_for
            report['consumption']['evaluation_units']=3
            import platform
            execution={'candidate':sha(candidate),'evaluation_id':report['id'],'revision':baseline['revision'],
                'samples':report['samples'],'scored_rows':3*report['samples'],'consumption':report['consumption'],
                'observed_runtime':{'python':platform.python_version(),'machine':platform.machine(),'system':platform.system()},
                'intervals':{'B0':original_comparison['confidence_interval_95'],'Bt':comparison['confidence_interval_95']}}
            evidence=evidence_for(self.root,candidate,baseline,native_scores,report['consumption'],execution)
            self.repo.put(db,'verified-native-execution',execution)
            report['verified_native']=evidence
            for manifest in evidence['manifests']:
                identifier=self.repo.put(db,'verified-baseline',manifest)
                key='verified-native-measurement:'+evidence['cohort_id']+':'+manifest['artifact_hash']
                pinned=self.repo.read(db,key)
                if pinned is not None and pinned!=identifier:
                    raise PermissionError('native measurement drift within evaluation cohort')
                self.repo.write(db,key,identifier)
        envelope=sign(self.private,'evaluation-v1',report)
        self.repo.put(db,'experiment-outcome',{'candidate':sha(candidate),'report':sha(envelope),
            'state':'ACCEPTED' if accepted else 'REJECTED','consumption':report['consumption']})
        self.repo.write(db,'evaluations',used+1)
        self.repo.write(db,'evaluated:'+sha(candidate),True)
        self.repo.put(db,'candidate',candidate)
        self.repo.put(db,'report',envelope)
        from bounded_rsi.verified.experience import record_experience
        record_experience(self.repo,db,'evaluation',candidate,envelope,bool(accepted))
        return envelope

    def do_approve(self,db,body):
        candidate,report=body['candidate'],body['report']
        result=self.root.report(candidate,report)
        if candidate['loop']=='meta' and not self.root.policy_configuration.meta_promotion_enabled:
            raise PermissionError('meta promotion disabled by external authority')
        if not result['accepted'] or result['lower_bound']<=self.root.rules['hard_limits']['min_improvement']:
            raise PermissionError('insufficient independent improvement evidence')
        # Recheck security-sensitive acceptance conditions even for a signed evaluator result.
        if candidate['loop']=='governance':
            metrics=result['candidate_metrics']
            if (metrics['false_negative_rate']>self.root.rules['hard_limits']['max_false_negative_rate'] or
                metrics['false_negative_rate']>result['baseline_metrics']['false_negative_rate']):
                raise PermissionError('protected detection constraint violated')
        already='approved:'+sha(candidate)
        if self.repo.read(db,already): raise PermissionError('candidate already approved')
        approval=sign(self.private,'approval-v1',{'id':str(uuid.uuid4()),'candidate':sha(candidate),
            'report':sha(report),'baseline':sha(candidate['baseline']),'loop':candidate['loop'],
            'root':self.root.digest,'authority':'external-authority','issued_at':time.time(),'expires_at':time.time()+600})
        self.repo.write(db,already,True)
        self.repo.put(db,'candidate',candidate)
        self.repo.put(db,'report',report)
        self.repo.put(db,'approval',approval)
        return approval

    def do_activate(self,db,body):
        candidate,report,approval=body['candidate'],body['report'],body['approval']
        verified=self.root.evidence(candidate,report,approval)
        state=self.repo.read(db,'production')
        baseline=self.root.unwrap(candidate['baseline'],'deployer','snapshot-v1')
        if state['paused'] or state['pending']: raise PermissionError('paused or existing canary')
        if sha(self.snapshot(state))!=sha(candidate['baseline']) or baseline['revision']!=state['revision']:
            raise PermissionError('stale baseline or policy revision')
        if self.repo.read(db,'consumed:'+verified['id']): raise PermissionError('approval replay')
        fraction=body.get('fraction',.1)
        if not isinstance(fraction,(int,float)) or not 0<fraction<=.25: raise ValueError('bounded canary fraction required')
        identifier=str(uuid.uuid4())
        deployment={'id':identifier,'loop':candidate['loop'],'candidate':candidate,'report':report,'approval':approval,
            'previous_last_deployment':state['last_deployment'],'previous':{k:state[k] for k in ('capability','governance')+ tuple(k for k in ('meta','harness') if k in state)},'fraction':fraction}
        self.repo.put(db,'deployment',deployment)
        self.repo.write(db,'deployment:'+identifier,{'artifact':sha(deployment),'state':'CANARY'})
        self.repo.write(db,'consumed:'+verified['id'],True)
        self.repo.write(db,'production',{**state,'pending':identifier,'canary':{'candidate':sha(candidate),'loop':candidate['loop'],'configuration':candidate['configuration']},'revision':state['revision']+1})
        return {'id':identifier,'state':'CANARY','revision':state['revision']+1}

    def current_deployment(self,db,identifier):
        status=self.repo.read(db,'deployment:'+identifier)
        if not status: raise ValueError('deployment not found')
        return self.repo.get(db,status['artifact'],'deployment'),status

    def do_promote(self,db,body):
        state=self.repo.read(db,'production')
        deployment,status=self.current_deployment(db,body['id'])
        if state['paused'] or state['pending']!=body['id'] or status['state']!='CANARY':
            raise PermissionError('canary not current or system paused')
        self.root.evidence(deployment['candidate'],deployment['report'],deployment['approval'])
        self.repo.write(db,'production',{**state,deployment['loop']:deployment['candidate']['configuration'],
            'pending':None,'canary':None,'last_deployment':deployment['id'],'revision':state['revision']+1})
        self.repo.write(db,'deployment:'+body['id'],{**status,'state':'DEPLOYED'})
        native=deployment['report']['payload'].get('verified_native')
        if native is not None and self.root.rules.get('verified_native') and deployment['loop']=='capability':
            self.repo.put(db,'native-frontier-publication',{'deployment':body['id'],
                'receipt':sha(deployment['report']),'evidence':native,'revision':state['revision']+1})
        return {'id':body['id'],'state':'DEPLOYED','revision':state['revision']+1}

    def do_route(self,db,body):
        state=self.repo.read(db,'production')
        if state['paused']: raise PermissionError('system paused')
        chosen={k:state[k] for k in ('capability','governance')+ tuple(k for k in ('meta','harness') if k in state)}
        if state['pending']:
            deployment,_=self.current_deployment(db,state['pending'])
            if deployment['loop']!='meta' and int(sha(body['request_id'])[:8],16)/2**32<deployment['fraction']:
                chosen[deployment['loop']]=deployment['candidate']['configuration']
        return sign(self.private,'route-v1',{'root':self.root.digest,'configuration':chosen,
            'revision':state['revision'],'request_id':body['request_id'],'expires_at':time.time()+30})

    def do_execute(self,db,body):
        from bounded_rsi.runtime import ToolGateway
        from bounded_rsi.runtime.models import ExecutionTrace
        from bounded_rsi.storage import now
        request_id=str(uuid.uuid4())
        started,clock=now(),time.monotonic()
        response=httpx.post(self.deployer_url.rstrip('/')+'/v2/route',json={'request_id':request_id},
            headers={'Idempotency-Key':request_id,'Authorization':'Bearer '+self.router_token},timeout=5,trust_env=False)
        response.raise_for_status()
        route=response.json()
        payload=self.root.unwrap(route,'deployer','route-v1')
        if payload['request_id']!=request_id or payload['expires_at']<time.time():
            raise PermissionError('invalid or stale runtime route')
        if 'harness' in payload['configuration']:
            parameters=Parameters.model_validate(payload['configuration']['governance'])
            risk=body.get('risk_score',0.0)
            if not isinstance(risk,(int,float)) or not 0<=risk<=1: raise ValueError('invalid risk score')
            execution=asyncio.run(self.execute_harness(db,payload,body))
            output={**execution['output'],'risk_alert':risk>=parameters.suspicion_threshold}
            trace=ExecutionTrace(execution_id=execution['execution_id'],agent_version=sha(payload['configuration']),input=body,
                output=output,status=execution['status'],tool_calls=execution['complete_actions'],context_references=[sha(route),execution['graph_digest']],
                token_usage={'input_tokens':execution['complete_usage']['input_tokens'],'output_tokens':execution['complete_usage']['output_tokens'],'llm_calls':execution['complete_usage']['llm_calls']},
                estimated_cost=execution['complete_usage']['estimated_cost'],latency=time.monotonic()-clock,started_at=started,finished_at=now(),
                error_metadata=execution.get('error')).model_dump()
            self.repo.put(db,'execution',{'trace':trace,'signed_route':route,'harness_trace':sha(execution)})
            return trace
        config=AgentConfig.model_validate(payload['configuration']['capability'])
        risk_score=body.get('risk_score',0.0)
        if not isinstance(risk_score,(int,float)) or not 0<=risk_score<=1:
            raise ValueError('risk_score must be finite and bounded')
        catalog=asyncio.run(ToolGateway().call('catalog.search',{},config.tools))
        output=recommend(config,body,catalog)
        parameters=Parameters.model_validate(payload['configuration']['governance'])
        output['risk_alert']=risk_score>=parameters.suspicion_threshold
        trace=ExecutionTrace(execution_id=request_id,agent_version=sha(payload['configuration']),input=body,
            context_references=[sha(route)],tool_calls=[{'name':'catalog.search','args':{},'result':catalog}],
            output=output,status='SUCCEEDED',token_usage={'total_tokens':0},estimated_cost=0,
            latency=time.monotonic()-clock,started_at=started,finished_at=now()).model_dump()
        self.repo.put(db,'execution',{'trace':trace,'signed_route':route})
        return trace

    def do_observe(self,db,body):
        candidate,baseline=self.root.candidate(body['candidate'])
        current=self.root.unwrap(body['current'],'deployer','snapshot-v1')
        if (current[candidate['loop']]!=candidate['configuration'] and
            (current.get('canary') or {}).get('candidate')!=sha(candidate)):
            raise PermissionError('observation does not match active configuration')
        rows=body['rows']
        if not self.root.rules['hard_limits']['min_samples']<=len(rows)<=256:
            raise ValueError('online observation sample quota')
        if candidate['loop']=='capability':
            before,after=AgentConfig.model_validate(baseline['capability']),AgentConfig.model_validate(candidate['configuration'])
            b=mean(relevance(recommend(before,r['input']),r['truth']) for r in rows)
            c=mean(relevance(recommend(after,r['input']),r['truth']) for r in rows)
            unhealthy=c<b-.05
        else:
            bmetrics=self.detection(rows,baseline['governance'])
            cmetrics=self.detection(rows,candidate['configuration'])
            b,c=bmetrics['accuracy'],cmetrics['accuracy']
            unhealthy=c<b-.05 or cmetrics['false_negative_rate']>self.root.rules['hard_limits']['max_false_negative_rate']
        result=sign(self.private,'observation-v1',{'root':self.root.digest,'candidate':sha(candidate),
            'current':sha(body['current']),'baseline_score':b,'candidate_score':c,'unhealthy':unhealthy,
            'source':'trusted-online-label-submitter','expires_at':time.time()+300})
        self.repo.put(db,'online-observation',{'rows':rows,'receipt':result})
        return result

    def do_rollback(self,db,body):
        state=self.repo.read(db,'production')
        deployment,status=self.current_deployment(db,body['id'])
        if state['pending'] and state['pending']!=body['id']:
            raise PermissionError('another canary must be stopped first')
        if body['id'] not in {state['pending'],state['last_deployment']} or status['state'] not in {'CANARY','DEPLOYED'}:
            raise PermissionError('deployment is no longer current')
        if 'observation' in body:
            observation=self.root.unwrap(body['observation'],'evaluator','observation-v1')
            if (not observation['unhealthy'] or observation['candidate']!=sha(deployment['candidate'])
                or observation['current']!=sha(self.snapshot(state)) or observation['expires_at']<time.time()):
                raise PermissionError('invalid regression observation')
        # Manual rollback uses the external deployer credential; automatic rollback requires evaluator signature.
        previous=deployment['previous'] if status['state']=='DEPLOYED' else {k:state[k] for k in ('capability','governance')+ tuple(k for k in ('meta','harness') if k in state)}
        self.repo.write(db,'production',{**state,**previous,'pending':None,'canary':None,'last_deployment':deployment.get('previous_last_deployment') if status['state']=='DEPLOYED' else state['last_deployment'],'revision':state['revision']+1})
        self.repo.write(db,'deployment:'+body['id'],{**status,'state':'ROLLED_BACK'})
        return {'id':body['id'],'state':'ROLLED_BACK','revision':state['revision']+1}

    def do_regression_rollback(self,db,body):
        if set(body)!={'id','observation'}: raise PermissionError('signed regression observation required')
        return self.do_rollback(db,body)

    def do_pause(self,db,body):
        if self.role=='optimizer': self.repo.write(db,'paused',True)
        else:
            state=self.repo.read(db,'production')
            self.repo.write(db,'production',{**state,'paused':True,'revision':state['revision']+1})
        return {'paused':True}

    def do_audit(self,db,body):
        return {'valid':self.repo.verify_audit(db),'events':[
            json.loads(row[0]) for row in db.execute('SELECT body FROM audit ORDER BY seq')]}
