import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import create_engine, String, JSON, ForeignKey, Integer, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return str(uuid4())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

class Base(DeclarativeBase):
    pass

class Artifact(Base):
    __tablename__ = 'artifacts'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String, index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey('artifacts.id'), nullable=True)
    data: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String)
    state: Mapped[str] = mapped_column(String, default='CREATED')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String, default=now)

class AuditEvent(Base):
    __tablename__ = 'audit_events'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    target: Mapped[str] = mapped_column(String)
    timestamp: Mapped[str] = mapped_column(String, default=now)
    previous: Mapped[str] = mapped_column(String)
    hash: Mapped[str] = mapped_column(String)

class Control(Base):
    __tablename__ = 'control'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(Integer, default=0)

class Idempotency(Base):
    __tablename__ = 'idempotency'
    id: Mapped[str] = mapped_column(String, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String)
    response: Mapped[dict] = mapped_column(JSON)

class Store:
    def __init__(self, url='sqlite:///rsi.db'):
        opts = {'connect_args': {'check_same_thread': False}} if url.startswith('sqlite') else {}
        if url == 'sqlite://':
            opts['poolclass'] = StaticPool
        self.engine = create_engine(url, **opts)
        if url.startswith('sqlite'):
            @event.listens_for(self.engine, 'connect')
            def foreign_keys(db, _):
                db.execute('PRAGMA foreign_keys=ON')
        Base.metadata.create_all(self.engine)
        if url.startswith('sqlite'):
            with self.engine.begin() as connection:
                for operation in ('UPDATE', 'DELETE'):
                    connection.exec_driver_sql(f"CREATE TRIGGER IF NOT EXISTS audit_no_{operation.lower()} BEFORE {operation} ON audit_events BEGIN SELECT RAISE(ABORT, 'audit is append-only'); END")
        self.session = sessionmaker(self.engine, expire_on_commit=False)

    def add(self, s, kind, data, parent=None, state='CREATED'):
        from bounded_rsi.models import SCHEMAS
        if kind in SCHEMAS:
            SCHEMAS[kind].model_validate(data)
        row = Artifact(id=uid(), kind=kind, data=data, digest=digest(data), parent_id=parent, state=state)
        s.add(row)
        s.flush()
        return row

    def get(self, s, identifier, kind=None):
        row = s.get(Artifact, identifier)
        if not row or (kind and row.kind != kind):
            raise ValueError('artifact not found')
        if digest(row.data) != row.digest:
            raise ValueError('artifact integrity failure')
        return row

    def audit(self, s, actor, action, target):
        last = s.query(AuditEvent).order_by(AuditEvent.id.desc()).first()
        previous = last.hash if last else '0' * 64
        stamp = now()
        s.add(AuditEvent(actor=actor, action=action, target=target, timestamp=stamp, previous=previous,
                         hash=digest([previous, actor, action, target, stamp])))
        s.flush()

    def verify_audit(self, s):
        previous = '0' * 64
        for row in s.query(AuditEvent).order_by(AuditEvent.id):
            if row.previous != previous or row.hash != digest([previous, row.actor, row.action, row.target, row.timestamp]):
                return False
            previous = row.hash
        return True
