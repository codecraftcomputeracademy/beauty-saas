import json
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError, ProgrammingError, TimeoutError as PoolTimeout
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core import health
from app.core.config import BASE_DIR, Settings, settings
from app.core.operational_logging import SafeJsonFormatter
from app.core.request_context import RequestContextMiddleware
from app.infrastructure.storage.local import LocalStorage
from app.modules.identity.api import authentication
from main import app


@pytest.mark.parametrize('body_host', ['other.invalid', 'tenant.invalid:8000', 'https://tenant.invalid'])
def test_login_tenant_hint_cannot_override_http_host(monkeypatch, body_host):
    authenticate = AsyncMock()
    monkeypatch.setattr(authentication, 'AuthenticationService', lambda session: SimpleNamespace(authenticate=authenticate))
    with TestClient(app, base_url='http://tenant.invalid') as client:
        response = client.post('/auth/login', json={'hostname': body_host, 'username': 'user', 'password': 'private'},
                               headers={'X-Forwarded-Host': body_host, 'Forwarded': 'host='+body_host})
    assert response.status_code == 401
    assert response.json() == {'detail': 'Authentication failed'}
    authenticate.assert_not_awaited()


def test_login_uses_validated_http_host_and_preserves_response(monkeypatch):
    budget = AsyncMock()
    monkeypatch.setattr(authentication, 'require_current_schema', AsyncMock())
    authenticate = AsyncMock(return_value={'access_token':'synthetic','user_id':str(uuid4()),'organization_id':str(uuid4())})
    monkeypatch.setattr(authentication, 'check_login_budget', budget)
    monkeypatch.setattr(authentication, 'AuthenticationService', lambda session: SimpleNamespace(authenticate=authenticate))
    with TestClient(app, base_url='http://tenant.invalid:8000') as client:
        response = client.post('/auth/login', json={'hostname':' TENANT.INVALID ', 'username':'user','password':'private'})
    assert response.status_code == 200
    authenticate.assert_awaited_once_with('tenant.invalid','user','private')
    assert budget.await_args.args[2] == 'tenant.invalid'
    assert response.headers['cache-control'] == 'no-store'


@pytest.mark.parametrize('installed', [['older'], ['unknown'], [], None])
def test_login_on_incompatible_database_stops_before_checking_credentials(monkeypatch, installed):
    session = AsyncMock()
    if installed is None:
        cause = Exception('private database information')
        cause.sqlstate = '42P01'
        session.scalars.side_effect = ProgrammingError('private SQL', {}, cause)
    else:
        session.scalars.return_value = installed
    budget, authenticate = AsyncMock(), AsyncMock()
    monkeypatch.setattr(health, 'expected_schema_heads', lambda: ('current',))
    monkeypatch.setattr(authentication, 'check_login_budget', budget)
    monkeypatch.setattr(authentication, 'AuthenticationService', lambda db: SimpleNamespace(authenticate=authenticate))
    monkeypatch.setitem(app.dependency_overrides, authentication.get_db_session, lambda: session)
    with TestClient(app, base_url='http://tenant.invalid') as client:
        response = client.post('/auth/login', json={'hostname':'tenant.invalid', 'username':'user', 'password':'private'})
    assert response.status_code == 503
    assert 'database update' in response.json()['detail']
    assert all(value not in response.text for value in ('private', 'older', 'unknown', 'current'))
    assert response.headers['cache-control'] == 'no-store'
    budget.assert_not_awaited()
    authenticate.assert_not_awaited()
    session.commit.assert_not_awaited()


def test_trusted_host_rejects_unknown_host_even_with_forwarded_hint():
    isolated=FastAPI()
    isolated.add_middleware(TrustedHostMiddleware, allowed_hosts=['tenant.invalid'], www_redirect=False)
    @isolated.get('/probe')
    def probe(): return {'ok': True}
    with TestClient(isolated, base_url='http://tenant.invalid') as client:
        assert client.get('/probe').status_code == 200
        assert client.get('http://evil.invalid/probe', headers={'X-Forwarded-Host':'tenant.invalid'}).status_code == 400


def test_schema_mismatch_is_not_ready_without_disclosing_versions(monkeypatch):
    monkeypatch.setattr(health, 'check_database_ready', AsyncMock(side_effect=health.SchemaNotReady('internal-head')))
    with TestClient(app) as client:
        response=client.get('/health/ready')
        assert client.get('/health').status_code == 200
    assert response.status_code == 503
    assert response.json()['checks'] == {'database':'ok','schema':'incompatible'}
    assert 'internal-head' not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize('installed', [[], ['older'], ['future'], ['current','extra']])
async def test_database_probe_requires_exact_release(monkeypatch, installed):
    conn=AsyncMock();conn.begin=MagicMock();conn.begin.return_value.__aenter__=AsyncMock()
    conn.begin.return_value.__aexit__=AsyncMock(return_value=False)
    conn.scalar.return_value='alembic_version';conn.scalars.return_value=installed
    fake=MagicMock();fake.connect.return_value.__aenter__=AsyncMock(return_value=conn)
    fake.connect.return_value.__aexit__=AsyncMock(return_value=False)
    monkeypatch.setattr(health,'engine',fake);monkeypatch.setattr(health,'expected_schema_heads',lambda:('current',))
    with pytest.raises(health.SchemaNotReady):await health.check_database_ready()
    assert str(conn.execute.await_args_list[0].args[0]) == 'SET TRANSACTION READ ONLY'


def test_storage_default_does_not_follow_process_directory(monkeypatch, tmp_path):
    configured=BASE_DIR/'backend'/'var'/'uploads'
    monkeypatch.setattr(settings,'file_storage_root',Path('var/uploads'))
    monkeypatch.chdir(tmp_path)
    assert LocalStorage().root == configured.resolve()
    assert LocalStorage(root=tmp_path/'explicit').root == tmp_path/'explicit'


@pytest.mark.parametrize('change', [
    {'allowed_hosts':['*']}, {'allowed_hosts':[]}, {'allowed_hosts':['https://tenant.invalid']},
    {'cors_origins':['http://tenant.invalid']}, {'cors_origins':['https://tenant.invalid/path']},
    {'file_storage_root':Path('relative')}, {'database_lock_timeout_ms':31000}, {'database_pool_size':0},
])
def test_production_configuration_rejects_unsafe_deployment(change,tmp_path):
    values={'app_env':'production','allowed_hosts':['tenant.invalid'],'cors_origins':[],
            'file_storage_root':tmp_path,'jwt_secret_key':'a-valid-length-key-for-this-test-only','postgres_password':'fixture-local-password'}
    values.update(change)
    with pytest.raises(ValidationError):Settings(_env_file=None,**values)


def test_production_explicit_portable_configuration(tmp_path):
    config=Settings(_env_file=None,app_env='production',allowed_hosts=['tenant.invalid','*.salon.invalid'],
                    cors_origins=[],file_storage_root=tmp_path,jwt_secret_key='a-valid-length-key-for-this-test-only',postgres_password='fixture-local-password')
    assert config.resolved_storage_root==tmp_path
    assert config.database_pool_size+config.database_max_overflow==15


@pytest.mark.parametrize('kind',[PoolTimeout, '57014', '55P03'])
def test_busy_database_returns_recoverable_sanitized_response(kind,caplog):
    isolated=FastAPI();isolated.add_middleware(RequestContextMiddleware)
    @isolated.post('/commands/{operation_id}')
    def command(operation_id:str):
        if kind is PoolTimeout:raise PoolTimeout('private-database-url')
        error=Exception('private-row');error.sqlstate=kind
        raise DBAPIError('secret SQL',{'password':'private-password'},error)
    with caplog.at_level(logging.INFO),TestClient(isolated) as client:
        response=client.post('/commands/private-id?token=private-token')
    assert response.status_code==503 and response.headers['retry-after']=='2'
    records=[SafeJsonFormatter().format(r) for r in caplog.records if r.name=='beauty.requests']
    text=''.join(records)+response.text
    assert 'private' not in text and 'secret SQL' not in text
    assert any(json.loads(r).get('status')==503 for r in records)
    assert any(json.loads(r).get('route')=='/commands/{operation_id}' for r in records)


def test_formatter_drops_arbitrary_messages_and_exception_details():
    record=logging.LogRecord('app.test',logging.ERROR,'',0,'password=%s',('private',),None)
    record.authorization='Bearer private';record.body={'customer':'private'}
    record.request_id='abc123'
    value=json.loads(SafeJsonFormatter().format(record))
    assert value['event']=='application_event' and value['request_id']=='abc123'
    assert 'private' not in json.dumps(value)


def test_all_api_responses_are_noncacheable_across_tenants():
    with TestClient(app) as client:
        for path in ('/health','/users/me/access','/missing-route'):
            response=client.get(path)
            assert response.headers['cache-control']=='no-store'
            assert response.headers['referrer-policy']=='no-referrer'
            assert response.headers['x-content-type-options']=='nosniff'


@pytest.mark.asyncio
async def test_config_only_preflight_never_connects(monkeypatch,tmp_path):
    from app.core import deployment_preflight as preflight
    monkeypatch.setattr(settings,'app_env','production')
    monkeypatch.setattr(settings,'allowed_hosts',['tenant.invalid'])
    monkeypatch.setattr(settings,'file_storage_root',tmp_path)
    database=AsyncMock(side_effect=AssertionError('No database allowed'))
    monkeypatch.setattr(preflight,'check_database_ready',database)
    report=await preflight.inspect_deployment(config_only=True)
    assert report['status']=='configuration_only' and not report['mutations_performed']
    assert report['checks']['database_schema']=='not_checked'
    database.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('owner',[True,False])
async def test_preflight_distinguishes_runtime_privileges(monkeypatch,tmp_path,owner):
    from app.core import deployment_preflight as preflight
    monkeypatch.setattr(settings,'app_env','production')
    monkeypatch.setattr(settings,'allowed_hosts',['tenant.invalid'])
    monkeypatch.setattr(settings,'file_storage_root',tmp_path)
    monkeypatch.setattr(preflight,'check_database_ready',AsyncMock())
    monkeypatch.setattr(preflight,'database_privilege_checks',AsyncMock(return_value={
        'runtime_role_has_administrative_flags':owner,
        'runtime_role_owns_tables_or_is_owner_member':owner}))
    report=await preflight.inspect_deployment()
    assert report['status']==('blocked' if owner else 'pass')
    assert len(report['issues'])==(2 if owner else 0)


@pytest.mark.asyncio
async def test_preflight_sanitizes_connection_error(monkeypatch,tmp_path):
    from app.core import deployment_preflight as preflight
    monkeypatch.setattr(settings,'file_storage_root',tmp_path)
    monkeypatch.setattr(preflight,'check_database_ready',AsyncMock(side_effect=RuntimeError('private-db-credentials')))
    result=await preflight.inspect_deployment()
    assert result['status']=='blocked' and 'database_access' in result['issues']
    assert 'private' not in json.dumps(result)


def test_production_requires_explicit_absolute_storage(monkeypatch):
    monkeypatch.delenv('FILE_STORAGE_ROOT',raising=False)
    with pytest.raises(ValidationError,match='explicit absolute persistent'):
        Settings(_env_file=None,app_env='production',allowed_hosts=['tenant.invalid'],cors_origins=[],
                 jwt_secret_key='a-valid-length-key-for-this-test-only',postgres_password='fixture-local-password')


@pytest.mark.parametrize('field',['jwt_secret_key','postgres_password'])
def test_development_placeholders_cannot_be_used_in_production(field,tmp_path):
    values={'app_env':'production','allowed_hosts':['tenant.invalid'],'cors_origins':[],
            'file_storage_root':tmp_path,'jwt_secret_key':'a-valid-length-key-for-this-test-only','postgres_password':'fixture-local-password'}
    values[field]='replace-with-a-long-random-local-secret'
    with pytest.raises(ValidationError,match='placeholders'):Settings(_env_file=None,**values)


def test_launcher_refuses_wildcard_forwarded_trust():
    import argparse,importlib.util
    spec=importlib.util.spec_from_file_location('phase10_launcher',BASE_DIR/'scripts/run_api.py')
    launcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(launcher)
    assert launcher.trusted_proxy('127.0.0.1')=='127.0.0.1'
    assert launcher.trusted_proxy('10.20.0.0/24')=='10.20.0.0/24'
    with pytest.raises(argparse.ArgumentTypeError):launcher.trusted_proxy('*')
