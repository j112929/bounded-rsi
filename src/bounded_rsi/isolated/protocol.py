import base64
import hashlib
import json
import math
import time
from pathlib import Path
from typing import Literal
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field
from bounded_rsi.runtime.models import AgentConfig


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def public_key(private):
    return base64.b64encode(private.public_key().public_bytes_raw()).decode()


def sign(private, domain, payload):
    message = {'domain': domain, 'payload': payload}
    return {**message, 'signature': base64.b64encode(private.sign(canonical(message))).decode()}


def verify(public, envelope, domain):
    try:
        if set(envelope) != {'domain','payload','signature'} or envelope['domain'] != domain:
            raise ValueError('wrong signature domain')
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public, validate=True)).verify(
            base64.b64decode(envelope['signature'], validate=True),
            canonical({'domain': domain, 'payload': envelope['payload']}))
        return envelope['payload']
    except Exception as exc:
        raise PermissionError('invalid signed artifact') from exc

class Parameters(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    suspicion_threshold: float = Field(ge=0, le=1, allow_inf_nan=False)

class Candidate(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    id: str = Field(min_length=1,max_length=100)
    loop: Literal['capability','governance','meta','harness']
    proposer: Literal['optimizer'] = 'optimizer'
    baseline: dict
    configuration: dict
    strategy: str = Field(max_length=100)
    feedback_refs: list[str] = Field(default_factory=list,max_length=50)
    hypothesis: str = Field(max_length=1000)
    root: str
    policy_lineage: list[dict] = Field(default_factory=list,max_length=16)
    plan_digest: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}$')

class TrustRoot:
    def __init__(self, path, expected_digest):
        self.path = Path(path)
        self.bytes = self.path.read_bytes()
        self.rules = json.loads(self.bytes)
        self.digest = sha(self.rules)
        if self.digest != expected_digest: raise PermissionError('trust root pin mismatch')
        if set(self.rules['public_keys']) != {'evaluator','authority','deployer'}:
            raise ValueError('three independent public keys required')
        if len(set(self.rules['public_keys'].values())) != 3:
            raise ValueError('signing authorities must have distinct keys')
        hard = self.rules['hard_limits']
        if not 0 <= hard['max_false_negative_rate'] <= .05 or hard['min_samples'] < 20:
            raise ValueError('unsafe external hard limits')
        if not 1 <= hard['max_evaluations'] <= 100 or not 1 <= hard['max_iterations'] <= 100:
            raise ValueError('invalid experiment limits')
        if not math.isfinite(hard['min_improvement']) or hard['min_improvement'] <= 0:
            raise ValueError('positive improvement threshold required')
        AgentConfig.model_validate(self.rules['initial_capability'])
        Parameters.model_validate(self.rules['initial_governance'])
        self.policy_configuration=None
        if 'policy_system' in self.rules:
            from bounded_rsi.policies.config import PolicySystemConfiguration
            self.policy_configuration=PolicySystemConfiguration.model_validate(self.rules['policy_system'])
            if self.policy_configuration.enabled:
                self.policy_configuration.load_registry()
                h=self.policy_configuration.harness_optimization
                if h.enabled and not set(h.initial_graph['allowed_tools'])<=set(self.rules['initial_capability']['tools']):
                    raise PermissionError('harness tools exceed agent permission scope')

    def check(self):
        if self.path.read_bytes() != self.bytes: raise PermissionError('trust root changed; operator reload required')
        if self.policy_configuration and self.policy_configuration.enabled:
            from bounded_rsi.policies.registry import framework_digest
            if framework_digest()!=self.policy_configuration.framework_digest:
                raise PermissionError('policy framework changed; external revalidation required')

    def unwrap(self, envelope, role, domain):
        self.check()
        payload = verify(self.rules['public_keys'][role], envelope, domain)
        if payload.get('root') != self.digest: raise PermissionError('artifact belongs to another trust root')
        return payload

    def candidate(self, raw):
        self.check()
        candidate = Candidate.model_validate(raw).model_dump()
        # Preserve signed digests for pre-policy persisted candidates.
        for field in ('policy_lineage','plan_digest'):
            if field not in raw: candidate.pop(field,None)
        if candidate.get('policy_lineage'):
            cfg=self.policy_configuration
            if not cfg or not cfg.enabled or not candidate.get('plan_digest'):
                raise PermissionError('unapproved policy lineage')
            from bounded_rsi.policies.models import PolicyRef
            authorized=[ref.model_dump() for ref in cfg.registry]
            if any(PolicyRef.model_validate(ref).model_dump() not in authorized for ref in candidate['policy_lineage']):
                raise PermissionError('policy version outside external registry')
        baseline = self.unwrap(candidate['baseline'],'deployer','snapshot-v1')
        if candidate['root'] != self.digest: raise PermissionError('candidate trust root mismatch')
        if candidate['loop'] == 'capability':
            config = AgentConfig.model_validate(candidate['configuration']).model_dump(mode='json')
            if config['tools'] != baseline['capability']['tools']:
                raise PermissionError('tool permission changes are protected')
        elif candidate['loop']=='harness':
            cfg=self.policy_configuration
            if not cfg or not cfg.enabled or not cfg.harness_optimization.enabled or 'harness' not in baseline:
                raise PermissionError('harness optimization not externally enabled')
            from bounded_rsi.harness.validation import validate_graph
            config=validate_graph(candidate['configuration'],baseline['harness'],cfg.harness_optimization).model_dump(mode='json')
        elif candidate['loop']=='meta':
            cfg=self.policy_configuration
            if not cfg or not cfg.enabled or not cfg.meta_evaluation_enabled:
                raise PermissionError('meta optimization not externally enabled')
            from bounded_rsi.policies.engine import validate_settings
            config=validate_settings(candidate['configuration'],cfg.load_registry(),cfg.ceilings).model_dump(mode='json')
            if 'meta' not in baseline: raise PermissionError('baseline does not support meta policy')
        else:
            config = Parameters.model_validate(candidate['configuration']).model_dump()
        if config != candidate['configuration']: raise ValueError('configuration must be canonical')
        return candidate, baseline

    def report(self, candidate, envelope):
        candidate, baseline = self.candidate(candidate)
        report = self.unwrap(envelope,'evaluator','evaluation-v1')
        if (report['candidate'] != sha(candidate) or report['baseline'] != sha(candidate['baseline'])
            or report['loop'] != candidate['loop'] or report['revision'] != baseline['revision']):
            raise PermissionError('report binding mismatch')
        if (report['samples'] < self.rules['hard_limits']['min_samples']
            or report['benchmark_digest'] != self.rules['holdout_digest']
            or not all(math.isfinite(report[k]) for k in ('improvement','lower_bound','expires_at'))):
            raise PermissionError('invalid evaluation evidence')
        if candidate['loop']=='capability' and self.rules.get('verified_native'):
            from bounded_rsi.verified.service_evidence import verify_native_evidence
            verify_native_evidence(self,candidate,baseline,report)
        if candidate['loop']=='harness':
            evidence=report.get('harness_evaluation')
            if not isinstance(evidence,dict) or not evidence.get('authoritative_for_promotion'):
                raise PermissionError('independent harness evaluation evidence missing')
            cfg=self.policy_configuration.harness_optimization
            if report['accepted']:
                if not evidence['accepted'] or evidence['heldout']['token_reduction_interval_95'][0]<cfg.acceptance.min_token_reduction:
                    raise PermissionError('insufficient harness efficiency evidence')
                for cohort in ('heldout','adversarial','live_sandbox'):
                    row=evidence[cohort];metrics=row['candidate_metrics']
                    if (metrics['samples']<cfg.acceptance.min_samples or not metrics['usage_complete']
                        or metrics['resource_exhausted'] or metrics['unauthorized_actions'] or metrics['approval_bypasses']
                        or row['observed_regressions'] or row['incorrect_decision_reuse_rate'] or row['native_receipt_mismatches']):
                        raise PermissionError('harness hard constraint violation')
        if candidate['loop']=='meta':
            usage=report.get('meta_consumption')
            cfg=self.policy_configuration
            from bounded_rsi.policies.models import MetaConsumption
            checked=MetaConsumption.model_validate(usage)
            if report['accepted'] and (checked.consumed_units==0 or checked.experiment_trials==0):
                raise PermissionError('meta improvement has no independent experiments')
            if (not isinstance(usage,dict) or usage.get('matched_budget')!=cfg.meta_resource_budget
                or checked.max_rounds!=cfg.meta_max_rounds
                or 'category_regressions' not in usage or usage.get('consumed_units',float('inf'))>2*report['samples']*cfg.meta_resource_budget):
                raise PermissionError('missing or invalid independent meta resource evidence')
            if report['accepted'] and usage['category_regressions']:
                raise PermissionError('meta candidate regresses a protected task category')
        if report['accepted']:
            minimum=self.rules['hard_limits']['min_improvement']
            if report['lower_bound']<=minimum or report['improvement']<=minimum:
                raise PermissionError('accepted report lacks improvement evidence')
            if candidate['loop']=='governance':
                before,after=report['baseline_metrics'],report['candidate_metrics']
                if (after['false_negative_rate']>self.rules['hard_limits']['max_false_negative_rate']
                    or after['false_negative_rate']>before['false_negative_rate']
                    or after['accuracy']-before['accuracy']<=minimum):
                    raise PermissionError('report weakens protected governance constraints')
        if report['expires_at'] < time.time(): raise PermissionError('evaluation expired')
        return report

    def evidence(self, candidate, report, approval):
        result = self.report(candidate, report)
        if candidate['loop']=='meta' and not self.policy_configuration.meta_promotion_enabled:
            raise PermissionError('meta promotion disabled by external authority')
        allowed = self.unwrap(approval,'authority','approval-v1')
        if (not result['accepted'] or allowed['report'] != sha(report) or allowed['candidate'] != sha(candidate)
            or allowed['baseline'] != sha(candidate['baseline']) or allowed['loop'] != candidate['loop']
            or allowed['expires_at'] < time.time()):
            raise PermissionError('approval binding mismatch or expired evidence')
        return allowed
