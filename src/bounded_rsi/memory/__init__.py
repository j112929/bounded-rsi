from datetime import datetime, timezone, timedelta
from bounded_rsi.storage import Artifact, digest

class MemoryManager:
    types = {'working', 'episodic', 'semantic', 'failure', 'candidate_strategy'}
    def __init__(self, store): self.store = store
    def ingest(self, s, experience, memory_type='failure', ttl=86400):
        if memory_type not in self.types or not 0 < ttl <= 2592000:
            raise ValueError('invalid memory type or expiration')
        content = experience.data
        key = digest(content)
        for row in s.query(Artifact).filter_by(kind='MemoryRecord'):
            if row.data['key'] == key and row.state != 'INVALIDATED': return row
        return self.store.add(s, 'MemoryRecord', {'key': key, 'type': memory_type, 'content': content,
            'version': 1, 'expires_at': (datetime.now(timezone.utc)+timedelta(seconds=ttl)).isoformat(),
            'untrusted': True}, experience.id, 'ACTIVE' if content['trusted'] else 'QUARANTINED')
    def retrieve(self, s, memory_type='failure', limit=10):
        return [r for r in s.query(Artifact).filter_by(kind='MemoryRecord', state='ACTIVE')
                if r.data['type'] == memory_type and datetime.fromisoformat(r.data['expires_at']) > datetime.now(timezone.utc)][:limit]
    def invalidate(self, s, identifier):
        row = self.store.get(s, identifier, 'MemoryRecord')
        row.state = 'INVALIDATED'
        row.revision += 1
        self.store.audit(s, 'memory', 'INVALIDATED', identifier)
