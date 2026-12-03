import json
import sqlite3
import pytest
from bounded_rsi.isolated.bootstrap import provision
from bounded_rsi.isolated.services import Service
from bounded_rsi.isolated.repository import Repository


def test_storage_cannot_be_reused_by_another_role(tmp_path):
    provision(tmp_path/'root')
    path=tmp_path/'root'
    digest=json.loads((path/'manifest.json').read_text())['root_digest']
    Service('optimizer',path/'root.json',digest,tmp_path/'db.sqlite')
    with pytest.raises(PermissionError):
        Service('authority',path/'root.json',digest,tmp_path/'db.sqlite',path/'authority'/'signing.key')


def test_append_only_and_failure_atomicity(tmp_path):
    repo=Repository(tmp_path/'service.db')
    with repo.transaction() as db:
        repo.audit(db,'role','original','artifact')
        identifier=repo.put(db,'candidate',{'configuration':'original'})
    with pytest.raises(sqlite3.IntegrityError):
        with repo.transaction() as db: db.execute('UPDATE audit SET body=?',('{}',))
    with pytest.raises(sqlite3.IntegrityError):
        with repo.transaction() as db: db.execute('DELETE FROM objects WHERE id=?',(identifier,))
    with pytest.raises(RuntimeError):
        with repo.transaction() as db:
            repo.write(db,'consumed',True)
            repo.audit(db,'role','should_rollback','candidate')
            raise RuntimeError('failure injected before commit')
    with repo.transaction() as db:
        assert repo.read(db,'consumed') is None
        assert repo.verify_audit(db)
        assert db.execute('SELECT COUNT(*) FROM audit').fetchone()[0]==1


def test_holdout_budget_survives_new_ids_and_restart(tmp_path):
    import copy
    provision(tmp_path/'root')
    path=tmp_path/'root'
    digest=json.loads((path/'manifest.json').read_text())['root_digest']
    deployer=Service('deployer',path/'root.json',digest,tmp_path/'deploy.db',path/'deployer'/'signing.key')
    optimizer=Service('optimizer',path/'root.json',digest,tmp_path/'opt.db')
    evaluator=Service('evaluator',path/'root.json',digest,tmp_path/'eval.db',path/'evaluator'/'signing.key',path/'evaluator'/'holdout.json')
    snapshot=deployer.invoke('snapshot',{},'snapshot')
    candidate=optimizer.invoke('propose',{'baseline':snapshot,'loop':'capability','strategy':'preferences'},'proposal')['candidate']
    maximum=evaluator.root.rules['hard_limits']['max_evaluations']
    for index in range(maximum):
        trial=copy.deepcopy(candidate)
        trial['id']=str(index)
        evaluator.invoke('evaluate',{'candidate':trial},str(index))
    evaluator=Service('evaluator',path/'root.json',digest,tmp_path/'eval.db',path/'evaluator'/'signing.key',path/'evaluator'/'holdout.json')
    candidate['id']='after-restart'
    with pytest.raises(PermissionError,match='budget'):
        evaluator.invoke('evaluate',{'candidate':candidate},'after-restart')


def test_unreported_proposals_cannot_bypass_iteration_limit(tmp_path):
    provision(tmp_path/'root')
    path=tmp_path/'root'
    digest=json.loads((path/'manifest.json').read_text())['root_digest']
    deployer=Service('deployer',path/'root.json',digest,tmp_path/'deploy.db',path/'deployer'/'signing.key')
    optimizer=Service('optimizer',path/'root.json',digest,tmp_path/'opt.db')
    snapshot=deployer.invoke('snapshot',{},'snapshot')
    maximum=optimizer.root.rules['hard_limits']['max_iterations']
    for index in range(maximum):
        assert 'candidate' in optimizer.invoke('propose',{'baseline':snapshot,'loop':'capability'},str(index))
    optimizer=Service('optimizer',path/'root.json',digest,tmp_path/'opt.db')
    assert optimizer.invoke('propose',{'baseline':snapshot,'loop':'capability'},'after-restart')['terminated']=='iteration_limit'
