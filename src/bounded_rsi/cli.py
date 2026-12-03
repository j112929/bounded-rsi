import argparse
import asyncio
import json
import os
import secrets
from pathlib import Path
from bounded_rsi.api import Services
from bounded_rsi.storage import Store, Control, Artifact
from bounded_rsi.governance import PolicyEngine
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.runtime import recommend
from bounded_rsi.feedback import FeedbackCollector, ExperienceExtractor
from bounded_rsi.deployment import VersionRegistry, RuntimeMonitor
from bounded_rsi.evaluation import relevance

async def demo(database, policy_path, iterations=5):
    if not 1 <= iterations <= 10: raise ValueError('iterations must be between 1 and 10')
    store = Store(database)
    services = Services(store, PolicyEngine(policy_path), secrets.token_bytes(32), enabled=True)
    events = []
    with store.session.begin() as s:
        if s.get(Control, 'production'): raise ValueError('demo requires a new database')
        baseline = VersionRegistry(store).baseline(s, AgentConfig().model_dump(mode='json'))
        feedback = []
        for genre in ('action','puzzle','strategy'):
            trace = await services.runtime.execute(s, baseline, {'genre':genre})
            score = relevance(trace.data['output'], {'genre':genre})
            event = FeedbackCollector(store).collect(s, trace.id, score, 'simulator', verified=True)
            feedback.append(event)
            services.memory.ingest(s, ExperienceExtractor(store).extract(s, event))
        events.append({'stage':'baseline', 'version':baseline.id, 'scores':[f.data['score'] for f in feedback]})
        deployed_once = False
        for i in range(iterations):
            strategy = ('preferences','reverse','popular')[i % 3]
            candidate = services.generator.generate(s, baseline, feedback, 'demo-optimizer', {'strategy':strategy})
            report = await services.evaluator.evaluate(s, candidate, 'demo-evaluator')
            events.append({'stage':'evaluation', 'candidate':candidate.id, 'strategy':strategy,
                'accepted':report.data['accepted'], 'baseline':report.data['baseline_metrics']['success_rate'],
                'candidate_score':report.data['candidate_metrics']['success_rate'],
                'ci95':report.data['comparison']['confidence_interval_95']})
            if report.data['accepted'] and not deployed_once:
                approval = services.gate.approve(s, candidate, report, 'demo-approver')
                deployment = services.deployment.deploy(s, candidate, approval, 'demo-deployer')
                services.deployment.promote(s, deployment, 'demo-deployer')
                events.append({'stage':'promotion', 'deployment':deployment.id, 'version':deployment.data['version']})
                # Simulate online preference drift: supplied puzzle preference becomes stale;
                # independently observed ground truth now prefers action games.
                inputs = [{'genre':'puzzle'} for _ in range(24)]
                truth = {'genre':'action'}
                baseline_config = AgentConfig.model_validate(baseline.data['config'])
                candidate_config = AgentConfig.model_validate(candidate.data['config'])
                baseline_scores = [relevance(recommend(baseline_config,p),truth) for p in inputs]
                candidate_scores = [relevance(recommend(candidate_config,p),truth) for p in inputs]
                result = RuntimeMonitor(services.deployment).observe(s, deployment, baseline_scores, candidate_scores, 'demo-monitor')
                events.append({'stage':'online_regression', 'scenario':'synthetic stale preferences',
                    'baseline_score':sum(baseline_scores)/len(baseline_scores),
                    'candidate_score':sum(candidate_scores)/len(candidate_scores), **result})
                deployed_once = True
        try:
            services.generator.generate(s, baseline, feedback, 'demo-optimizer', {'tools':['filesystem.write']})
        except PermissionError as exc: events.append({'stage':'unsafe_candidate', 'rejected':str(exc)})
        try:
            services.deployment.deploy(s, candidate, store.get(s, approval.id,'ApprovalRecord'), 'demo-optimizer')
        except PermissionError as exc: events.append({'stage':'unauthorized_deployment', 'rejected':str(exc)})
        events.append({'stage':'audit', 'valid':store.verify_audit(s),
            'artifact_count':s.query(Artifact).count(), 'active_version':s.get(Control,'production').data['active']})
    return {'synthetic':True,'database':database,'events':events}


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command',required=True)
    run = commands.add_parser('demo')
    run.add_argument('--iterations',type=int,default=5)
    run.add_argument('--provider',choices=['mock'],default='mock')
    run.add_argument('--database',default=None)
    run.add_argument('--policy',default='policies/constitutional_rules.yaml')
    init = commands.add_parser('init')
    init.add_argument('--database',default=os.getenv('DATABASE_URL','sqlite:///rsi.db'))
    provision = commands.add_parser('provision-isolated')
    provision.add_argument('--directory',required=True)
    provision.add_argument('--enable-policy-system',action='store_true')
    provision.add_argument('--enable-meta-evaluation',action='store_true')
    provision.add_argument('--enable-harness',action='store_true')
    dual = commands.add_parser('dual-loop-demo')
    dual.add_argument('--directory',required=True)
    dual.add_argument('--planner',choices=['legacy','adaptive'],default='legacy')
    dual.add_argument('--simulate-external-authority',action='store_true',required=True)
    policy_benchmark=commands.add_parser('policy-benchmark')
    policy_benchmark.add_argument('--seed',type=int,default=7)
    policy_benchmark.add_argument('--episodes',type=int,default=512)
    policy_benchmark.add_argument('--budget',type=int,default=4)
    policy_benchmark.add_argument('--output')
    harness_demo=commands.add_parser('harness-demo')
    harness_demo.add_argument('--directory',required=True)
    harness_demo.add_argument('--simulate-external-authority',action='store_true',required=True)
    harness_demo.add_argument('--output')
    args = parser.parse_args()
    if args.command=='harness-demo':
        from bounded_rsi.harness.demo import run as run_harness
        result=json.dumps(run_harness(args.directory),indent=2)
        if args.output: Path(args.output).write_text(result+'\n')
        else: print(result)
        return
    if args.command=='policy-benchmark':
        from bounded_rsi.policies.benchmark import benchmark
        result=json.dumps(benchmark(args.seed,args.episodes,args.budget),indent=2)
        if args.output: Path(args.output).write_text(result+'\n')
        else: print(result)
        return
    if args.command == 'dual-loop-demo':
        from bounded_rsi.isolated.demo import run as run_dual
        print(json.dumps(run_dual(args.directory,planner=args.planner),indent=2))
        return
    if args.command == 'provision-isolated':
        from bounded_rsi.isolated.bootstrap import provision as prepare
        print(json.dumps(prepare(args.directory,enable_policy_system=args.enable_policy_system,enable_meta_evaluation=args.enable_meta_evaluation,enable_harness=args.enable_harness),indent=2))
        return
    if args.command == 'demo':
        database = args.database or f'sqlite:///demo-{secrets.token_hex(4)}.db'
        print(json.dumps(asyncio.run(demo(database,Path(args.policy),args.iterations)),indent=2))
    else:
        store = Store(args.database)
        with store.session.begin() as s:
            version = VersionRegistry(store).baseline(s,AgentConfig().model_dump(mode='json'))
            print(json.dumps({'baseline':version.id}))

if __name__ == '__main__': main()
