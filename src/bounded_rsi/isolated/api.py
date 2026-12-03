import hmac
import json
import os
import sqlite3
import httpx
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from .services import Service, ACTIONS


def create_app(service,token,reader_token=None):
    if len(token)<32: raise ValueError('service token must have at least 32 characters')
    if service.role=='runtime': service.router_token=token
    app=FastAPI(title='Bounded RSI isolated '+service.role)

    @app.middleware('http')
    async def bounded_body(request: Request,call_next):
        chunks=[]
        size=0
        async for chunk in request.stream():
            size+=len(chunk)
            if size>65536: return JSONResponse({'detail':'body quota exceeded'},status_code=413)
            chunks.append(chunk)
        request._body=b''.join(chunks)
        return await call_next(request)

    @app.get('/health')
    def health():
        try: service.root.check()
        except (PermissionError,OSError): raise HTTPException(503,'trust root unavailable')
        return {'role':service.role,'ready':True}

    def register(action):
        def endpoint(body: dict,authorization: str | None=Header(default=None),idempotency_key: str | None=Header(default=None)):
            authorized=bool(authorization) and (hmac.compare_digest(authorization.encode(),('Bearer '+token).encode())
                or (action=='route' and reader_token and hmac.compare_digest(authorization.encode(),('Bearer '+reader_token).encode())))
            if action!='regression-rollback' and not authorized:
                raise HTTPException(401,'service credential required')
            try: return service.invoke(action,body,idempotency_key)
            except PermissionError as exc: raise HTTPException(403,str(exc)) from exc
            except (ValueError,KeyError,TypeError) as exc: raise HTTPException(422,str(exc)) from exc
            except httpx.HTTPError as exc: raise HTTPException(503,'deployment routing unavailable') from exc
            except OSError as exc: raise HTTPException(503,'protected dependency unavailable') from exc
            except sqlite3.OperationalError as exc: raise HTTPException(503,'service storage unavailable') from exc
        app.add_api_route('/v2/'+action,endpoint,methods=['POST'],name=action)
    for action in sorted(ACTIONS[service.role]): register(action)
    return app


def from_env():
    from bounded_rsi.observability import configure_logging
    configure_logging()
    # Exactly one role credential, never a map of all authorities or a global DB URL.
    role=os.environ['RSI_SERVICE_ROLE']
    if 'RSI_IDENTITIES' in os.environ or 'RSI_APPROVAL_SECRET' in os.environ:
        raise PermissionError('legacy shared credentials are forbidden in isolated services')
    forbidden={'optimizer':{'RSI_SIGNING_KEY','RSI_HOLDOUT_PATH'},
               'authority':{'RSI_HOLDOUT_PATH'},'deployer':{'RSI_HOLDOUT_PATH'},
               'runtime':{'RSI_SIGNING_KEY','RSI_HOLDOUT_PATH'}}
    if any(name in os.environ for name in forbidden.get(role,set())):
        raise PermissionError('service received credentials or data outside its role')
    service=Service(role,os.environ['RSI_TRUST_ROOT'],os.environ['RSI_TRUST_ROOT_DIGEST'],
        os.environ['RSI_SERVICE_DB'],os.getenv('RSI_SIGNING_KEY'),os.getenv('RSI_HOLDOUT_PATH'),os.getenv('RSI_DEPLOYER_URL'))
    token=Path(os.environ['RSI_SERVICE_TOKEN_FILE']).read_text().strip()
    reader=(Path(os.environ['RSI_ROUTER_TOKEN_FILE']).read_text().strip()
            if role=='deployer' and 'RSI_ROUTER_TOKEN_FILE' in os.environ else None)
    if reader and len(reader)<32: raise ValueError('routing credential must have at least 32 characters')
    return create_app(service,token,reader)
