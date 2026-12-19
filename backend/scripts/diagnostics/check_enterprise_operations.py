"""Portable runtime checks, strictly confined to the owned disposable database."""
import asyncio
from datetime import date,timedelta
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from time import perf_counter
from check_authorization import validate_environment


async def run():
    marker=validate_environment()
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from httpx import AsyncClient,ASGITransport
    from fastapi import FastAPI
    from sqlalchemy import text,select,func
    from sqlalchemy.exc import DBAPIError
    from main import app
    from app.database import engine,AsyncSessionLocal
    from app.core.security import hash_password
    from app.core.request_context import RequestContextMiddleware
    from app.core.deployment_preflight import database_privilege_checks
    from app.modules.organization.models.organization import Organization
    from app.modules.organization.models.branch import Branch
    from app.modules.identity.models.user import User
    from app.modules.identity.models.security_session import UserSession
    from app.modules.customer.models.customer import Customer
    from app.modules.authorization.models.permission import Permission
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.models.role_assignment import RoleAssignment
    passed=[]
    def check(value,label):
        if not value:raise AssertionError(label)
        passed.append(label)
    tenants=[];password=token_urlsafe(24)
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)"))!=marker:
            raise RuntimeError('Disposable ownership marker mismatch')
        permissions={p.code:p.id for p in await db.scalars(select(Permission))}
        for code in ('CUSTOMER_VIEW','APPOINTMENT_VIEW'):
            if code not in permissions:
                p=Permission(code=code,name=code,module=code.split('_')[0],status='ACTIVE')
                db.add(p);await db.flush();permissions[code]=p.id
        for suffix in ('alpha','beta'):
            host=suffix+'-enterprise.invalid'
            org=Organization(client_id=marker+suffix,code=marker+suffix,name='Enterprise '+suffix,
                slug=marker+suffix,hostname=host,timezone='UTC',validity_until=date.today()+timedelta(days=30))
            db.add(org);await db.flush()
            branch=Branch(organization_id=org.id,code='A',name='Assigned',country_code='IN',timezone='Asia/Kolkata',currency_code='INR')
            hidden=Branch(organization_id=org.id,code='B',name='Unassigned',country_code='US',timezone='America/New_York',currency_code='USD')
            user=User(organization_id=org.id,username='same-operator',password_hash=hash_password(password))
            role=Role(organization_id=org.id,code='DESK',name='Narrow desk',role_type='CUSTOM')
            customer=Customer(organization_id=org.id,customer_code='C1',first_name=suffix)
            db.add_all([branch,hidden,user,role,customer]);await db.flush()
            db.add_all([RolePermission(role_id=role.id,permission_id=value) for key,value in permissions.items() if key in ('CUSTOMER_VIEW','APPOINTMENT_VIEW')])
            db.add(RoleAssignment(organization_id=org.id,user_id=user.id,role_id=role.id,branch_id=branch.id))
            tenants.append((host,org.id,branch.id,hidden.id,customer.id,user.id))
    async with AsyncClient(transport=ASGITransport(app=app),base_url='http://'+tenants[0][0]) as client:
        ready=await client.get('/health/ready')
        check(ready.status_code==200 and ready.json()['checks']['schema']=='ok','current migration is ready')
        async with engine.begin() as db:
            head=await db.scalar(text('SELECT version_num FROM alembic_version'))
            await db.execute(text("UPDATE alembic_version SET version_num='phase10-incompatible'"))
        try:
            ready=await client.get('/health/ready')
            check(ready.status_code==503 and ready.json()['checks']['schema']=='incompatible','incompatible migrated database is not advertised ready')
            check((await client.get('/health')).status_code==200,'liveness survives migration mismatch')
        finally:
            async with engine.begin() as db:
                await db.execute(text('UPDATE alembic_version SET version_num=:head'),{'head':head})
        headers={}
        for host,org_id,branch_id,hidden_id,customer_id,user_id in tenants:
            response=await client.post('http://'+host+'/auth/login',json={'hostname':host,'username':'same-operator','password':password})
            check(response.status_code==200 and response.json()['organization_id']==str(org_id),'same login name resolves only its addressed tenant: '+host)
            headers[host]={'Authorization':'Bearer '+response.json()['access_token']}
            manifest=await client.get('http://'+host+'/users/me/access',headers=headers[host])
            check(manifest.status_code==200 and set(manifest.json()['branch_grants'])=={str(branch_id)},'manifest retains only assigned own branch: '+host)
        async with AsyncSessionLocal() as db:
            before=await db.scalar(select(func.count()).select_from(UserSession).where(UserSession.user_id==tenants[1][5]))
        mismatch=await client.post('/auth/login',json={'hostname':tenants[1][0],'username':'same-operator','password':password},headers={'X-Forwarded-Host':tenants[1][0]})
        async with AsyncSessionLocal() as db:
            after=await db.scalar(select(func.count()).select_from(UserSession).where(UserSession.user_id==tenants[1][5]))
        check(mismatch.status_code==401 and before==after,'body and forwarded host cannot mint another tenant session')
        foreign=await client.get('http://'+tenants[1][0]+'/customers',headers=headers[tenants[0][0]])
        check(foreign.status_code==401,'a valid staff token cannot move to another tenant host')
        wrong_id=await client.get('/customers/'+str(tenants[1][4]),headers=headers[tenants[0][0]])
        check(wrong_id.status_code==404,'foreign customer IDs remain inaccessible on own host')
        async def request(index):
            host,org_id,branch_id,hidden_id,customer_id,user_id=tenants[index%2]
            start=perf_counter()
            response=await client.get('http://'+host+'/customers?include_total=true',headers=headers[host])
            elapsed=(perf_counter()-start)*1000
            if response.status_code!=200 or {row['id'] for row in response.json()['items']}!={str(customer_id)}:
                raise AssertionError('Concurrent tenant read returned another scope or failed')
            if response.headers.get('Cache-Control')!='no-store':raise AssertionError('Private API response can be cached')
            return elapsed
        timings=[];start=perf_counter()
        # Ten concurrent requests per wave, fifty total. Measurement only, no fabricated production SLO.
        for wave in range(5):timings.extend(await asyncio.gather(*(request(wave*10+i) for i in range(10))))
        elapsed=perf_counter()-start;timings.sort()
        check(len(timings)==50,'concurrent mixed-tenant reads remain isolated and noncacheable')
        load={'requests':50,'concurrency':10,'duration_seconds':round(elapsed,3),
            'requests_per_second':round(50/elapsed,2),'p50_ms':round(timings[24],2),'p95_ms':round(timings[47],2),
            'max_ms':round(timings[-1],2),'unexpected_failures':0,'scope':'in-process ASGI and disposable PostgreSQL; not edge/network or production capacity'}
        check((await client.get('/health/ready')).status_code==200,'pool remains usable after concurrent traffic')
    isolated=FastAPI();isolated.add_middleware(RequestContextMiddleware)
    @isolated.post('/timeout')
    async def slow():
        async with engine.begin() as db:
            await db.execute(text("SET LOCAL statement_timeout='50ms'"))
            await db.execute(text('SELECT pg_sleep(1)'))
    async with AsyncClient(transport=ASGITransport(app=isolated),base_url='http://probe.invalid') as client:
        response=await client.post('/timeout')
        check(response.status_code==503 and response.headers.get('Retry-After')=='2','actual statement timeout returns safe retry guidance after rollback')
    async with engine.begin() as first:
        await first.execute(text('SELECT pg_advisory_xact_lock(10010010)'))
        try:
            async with engine.begin() as second:
                await second.execute(text("SET LOCAL lock_timeout='50ms'"))
                await second.execute(text('SELECT pg_advisory_xact_lock(10010010)'))
        except DBAPIError as exc:
            check(getattr(exc.orig,'sqlstate',None)=='55P03','contended transaction lock has a bounded wait')
        else:raise AssertionError('Lock wait was not bounded')
    async with engine.connect() as db:
        check(await db.scalar(text('SELECT 1'))==1,'failed query and lock wait do not poison pooled connections')
        check(await db.scalar(text('SHOW statement_timeout'))=='30s','runtime connections apply configured statement budget')
        check(await db.scalar(text('SHOW lock_timeout'))=='5s','runtime connections apply configured lock budget')
    privileges=await database_privilege_checks()
    check(all(privileges.values()),'deployment preflight identifies disposable owner credentials as too privileged for runtime')
    await engine.dispose()
    return {'status':'pass','cases_passed':len(passed),'cases':passed,'load_measurement':load,
            'fixtures':'Owned disposable database only; no salon data, no production performance claim'}


if __name__=='__main__':
    print(json.dumps(asyncio.run(run()),indent=2))
