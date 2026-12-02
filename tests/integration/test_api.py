from fastapi.testclient import TestClient
from bounded_rsi.api import create_app, Identity


def test_full_authorized_api_lineage_and_rollback(prepared):
    sv,baseline,fid,_,_ = prepared
    roles = ['execution','optimization','evaluation','approval','deployment','administration']
    app = create_app(sv,{r:Identity('api-'+r,r) for r in roles})
    client = TestClient(app)
    def post(path,role,payload=None,key=None):
        response = client.post(path,headers={'Authorization':'Bearer '+role,'Idempotency-Key':key or path},json={'payload':payload or {}})
        assert response.status_code==200,response.text
        return response.json()
    candidate = post('/v1/improvements/propose','optimization',{'baseline_id':baseline,'feedback_ids':[fid]})
    report = post(f"/v1/candidates/{candidate['id']}/evaluate",'evaluation')
    approval = post(f"/v1/candidates/{candidate['id']}/approve",'approval',{'report_id':report['id']})
    deployment = post('/v1/deployments','deployment',{'candidate_id':candidate['id'],'approval_id':approval['id']})
    post(f"/v1/deployments/{deployment['id']}/promote",'deployment')
    observation = post(f"/v1/deployments/{deployment['id']}/observations",'evaluation',{'baseline_scores':[1]*24,'candidate_scores':[0]*24})
    assert observation['state']=='ROLLED_BACK'
    result = post('/v1/tasks/execute','execution',{'genre':'puzzle'})
    assert result['data']['agent_version']==baseline
    audit = client.get('/v1/audit',headers={'Authorization':'Bearer administration'})
    assert audit.status_code==200 and audit.json()['valid_chain']
    post('/v1/system/pause','administration')
    response = client.post('/v1/tasks/execute',headers={'Authorization':'Bearer execution','Idempotency-Key':'after-pause'},json={'payload':{}})
    assert response.status_code==403
