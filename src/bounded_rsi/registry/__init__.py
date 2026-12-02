from bounded_rsi.deployment import VersionRegistry, ArtifactStore

class LineageVerifier:
    def __init__(self, store, gate): self.store, self.gate = store, gate
    def verify(self, s, version_id):
        version = self.store.get(s,version_id,'AgentVersion')
        if version.data.get('baseline'): return {'baseline':version.id}
        candidate = self.store.get(s,version.data['candidate'],'Candidate')
        proposal = self.store.get(s,candidate.data['proposal'],'ImprovementProposal')
        approval = self.store.get(s,version.data['approval'],'ApprovalRecord')
        report = self.gate.verify(s,candidate,approval)
        experiment = self.store.get(s,report.data['experiment'],'Experiment')
        if (version.data['candidate_digest'] != candidate.digest or version.data['config'] != candidate.data['config']
            or version.data['parent_version'] != candidate.data['parent_version']
            or report.id != version.data['evaluation'] or version.data['policy'] != self.gate.policy.version
            or experiment.parent_id != candidate.id or report.parent_id != experiment.id
            or experiment.data['candidate_digest'] != candidate.digest):
            raise PermissionError('broken version lineage')
        traces = []
        for fid in proposal.data['feedback']:
            feedback = self.store.get(s,fid,'FeedbackEvent')
            trace = self.store.get(s,feedback.data['trace'],'ExecutionTrace')
            if trace.data['agent_version'] != candidate.data['parent_version']:
                raise PermissionError('feedback baseline lineage mismatch')
            traces.append(trace.id)
        return {'version':version.id,'candidate':candidate.id,'proposal':proposal.id,
            'feedback':proposal.data['feedback'],'traces':traces,'experiment':experiment.id,
            'report':report.id,'approval':approval.id,'decision':approval.data['decision']}
