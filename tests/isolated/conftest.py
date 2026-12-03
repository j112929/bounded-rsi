import pytest
from bounded_rsi.isolated.bootstrap import provision
from bounded_rsi.isolated.local import LocalCluster

@pytest.fixture
def cluster(tmp_path):
    provision(tmp_path/'cluster')
    cluster=LocalCluster(tmp_path/'cluster')
    try: yield cluster.start()
    finally: cluster.close()
