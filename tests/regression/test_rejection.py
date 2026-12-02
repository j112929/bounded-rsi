import asyncio
import pytest

@pytest.mark.parametrize('strategy',['popular','reverse'])
def test_no_gain_or_regression_never_approved(prepared,strategy):
    sv,b,f,_,_ = prepared
    with sv.store.session.begin() as s:
        candidate = sv.generator.generate(s,sv.store.get(s,b),[sv.store.get(s,f)],'optimizer',{'strategy':strategy})
        report = asyncio.run(sv.evaluator.evaluate(s,candidate,'evaluator'))
        assert not report.data['accepted'] and candidate.state=='REJECTED'
        with pytest.raises(PermissionError): sv.gate.approve(s,candidate,report,'approver')
