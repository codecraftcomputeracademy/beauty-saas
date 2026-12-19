"""Commission only synthetic tenants in the marked disposable database."""
import asyncio
from contextlib import redirect_stdout
from datetime import date, timedelta
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys

from check_authorization import validate_environment


async def run():
    marker = validate_environment()
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / 'backend'))
    from sqlalchemy import select, delete, text
    from app.database import AsyncSessionLocal, engine
    from app.modules.organization.models.organization import Organization
    from app.modules.organization.models.branch import Branch
    from app.modules.identity.models.user import User
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.models.role_assignment import RoleAssignment
    from app.modules.authorization.models.permission import Permission
    from app.modules.configuration.models.organization_capability import OrganizationCapability
    from app.modules.configuration.models.capability_definition import CapabilityDefinition
    from app.modules.scheduling.models.appointment_settings import AppointmentSettings
    from app.modules.catalog.models.service_audience import ServiceAudience
    from app.infrastructure.storage.local import LocalStorage
    from scripts.seeds.seed_permissions import seed_permissions
    from scripts.seeds.seed_capabilities import main as seed_capabilities
    from PIL import Image

    spec = importlib.util.spec_from_file_location('commission_defaults', root / 'organization-onboarding/initial-scripts/provision_organization_defaults.py')
    provisioner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(provisioner)
    defaults = json.loads(provisioner.DEFAULTS_PATH.read_text(encoding='utf-8'))
    passed = []
    def check(value, label):
        if not value: raise AssertionError(label)
        passed.append(label)

    async with engine.connect() as connection:
        if await connection.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError('Disposable ownership marker mismatch')
    tenants = []
    async with AsyncSessionLocal.begin() as db:
        for suffix in ('a', 'b'):
            org = Organization(client_id=marker+suffix, code=marker+suffix, slug=marker+suffix,
                name='Commission '+suffix, hostname=marker+suffix+'.invalid', validity_until=date.today()+timedelta(days=30))
            db.add(org); await db.flush()
            owner = User(organization_id=org.id, username='owner', password_hash='synthetic-no-login')
            delegate = User(organization_id=org.id, username='delegate', password_hash='synthetic-no-login')
            branch = Branch(organization_id=org.id, code='A', name='Initial', country_code='IN')
            db.add_all([owner, delegate, branch]); await db.flush()
            org.administrator_user_id = owner.id
            tenants.append((org.id, owner.id, delegate.id))

    async def state(org_id):
        async with AsyncSessionLocal() as db:
            roles = list(await db.scalars(select(Role).where(Role.organization_id == org_id)))
            links = (await db.execute(select(RolePermission.role_id, RolePermission.permission_id)
                .join(Role).where(Role.organization_id == org_id))).all()
            assignments = list(await db.scalars(select(RoleAssignment).where(RoleAssignment.organization_id == org_id)))
            capabilities = list(await db.scalars(select(OrganizationCapability).where(OrganizationCapability.organization_id == org_id)))
            settings = list(await db.scalars(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id)))
            audiences = list(await db.scalars(select(ServiceAudience).where(ServiceAudience.organization_id == org_id)))
            return {'roles': sorted((str(r.id), r.code, r.name, r.status) for r in roles),
                'links': sorted((str(r), str(p)) for r, p in links),
                'assignments': sorted((str(a.id), str(a.user_id), str(a.role_id), a.status) for a in assignments),
                'capabilities': sorted((str(c.id), c.configured_state) for c in capabilities),
                'settings': sorted((str(s.id), json.dumps(s.settings, sort_keys=True)) for s in settings),
                'audiences': sorted((str(a.id), a.code, a.status) for a in audiences)}

    with redirect_stdout(io.StringIO()):
        await seed_permissions(); await seed_capabilities()
        for org_id, _, _ in tenants:
            await provisioner.provision(org_id, defaults, set())
        before = await state(tenants[0][0])
        await asyncio.gather(*(provisioner.provision(tenants[0][0], defaults, set()) for _ in range(2)))
        check(before == await state(tenants[0][0]), 'simultaneous commissioning reruns retain original rows and grants')
        other_before = await state(tenants[1][0])
        org_id, owner_id, delegate_id = tenants[0]
        async with AsyncSessionLocal.begin() as db:
            manager = await db.scalar(select(Role).where(Role.organization_id == org_id, Role.code == 'SALON_MANAGER'))
            removed = await db.scalar(select(Permission.id).where(Permission.code == 'CUSTOMER_CREATE'))
            await db.execute(delete(RolePermission).where(RolePermission.role_id == manager.id, RolePermission.permission_id == removed))
            manager.name = 'Tenant reviewed manager'
            db.add(RoleAssignment(organization_id=org_id, user_id=delegate_id, role_id=manager.id))
            owner_roles = list(await db.scalars(select(RoleAssignment).join(Role).where(
                RoleAssignment.organization_id == org_id, RoleAssignment.user_id == owner_id,
                Role.code.in_(['ORGANIZATION_ADMINISTRATOR', 'PLATFORM_OWNER_SECURITY']))))
            check(len(owner_roles) == 2, 'initial commissioning grants owner administration and isolated security')
            for assignment in owner_roles: assignment.status = 'INACTIVE'
            receptionist = await db.scalar(select(Role).where(Role.organization_id == org_id, Role.code == 'RECEPTIONIST'))
            receptionist.status = 'INACTIVE'
            policy = await db.scalar(select(AppointmentSettings).where(AppointmentSettings.organization_id == org_id))
            policy.settings = {**policy.settings, 'slot_interval_minutes': 30}
            audience = await db.scalar(select(ServiceAudience).where(ServiceAudience.organization_id == org_id, ServiceAudience.code == 'WOMEN'))
            audience.status = 'INACTIVE'
            retail = await db.scalar(select(OrganizationCapability).join(CapabilityDefinition).where(
                OrganizationCapability.organization_id == org_id, CapabilityDefinition.capability_key == 'RETAIL_PRODUCTS'))
            retail.configured_state = 'DISABLED'
            permission = await db.get(Permission, removed); permission.status = 'INACTIVE'
        reviewed = await state(org_id)
        await seed_permissions()
        await provisioner.provision(org_id, defaults, {'RETAIL_PRODUCTS'})
        check(reviewed == await state(org_id), 'rerun preserves revoked owner grants, removed role links, inactive roles and customized defaults')
        check(other_before == await state(tenants[1][0]), 'targeted commissioning does not change another tenant')
        async with AsyncSessionLocal() as db:
            check((await db.get(Permission, removed)).status == 'INACTIVE', 'global permission seed preserves intentional deactivation')
            sensitive = await db.scalar(select(RolePermission.permission_id).join(Role).join(Permission).where(
                Role.organization_id == org_id, Role.code == 'SALON_MANAGER', Permission.code == 'USER_PASSWORD_RESET'))
            check(sensitive is None, 'shared manager role does not receive isolated owner security powers')
        async with AsyncSessionLocal.begin() as db:
            (await db.get(User, owner_id)).status = 'INACTIVE'
        try:
            await provisioner.provision(org_id, defaults, set())
        except RuntimeError:
            check(reviewed == await state(org_id), 'inactive owner blocks provisioning without partial tenant writes')
        else: raise AssertionError('Inactive owner was accepted')
        async with AsyncSessionLocal.begin() as db:
            (await db.get(User, owner_id)).status = 'ACTIVE'
            (await db.get(Permission, removed)).status = 'ACTIVE'

    storage_root = root / '.test-tmp' / ('phase10-recovery-' + marker) / 'source-files'
    if storage_root.exists(): raise RuntimeError('Synthetic storage path already exists')
    storage = LocalStorage(storage_root)
    files = []
    async with AsyncSessionLocal.begin() as db:
        for index, (org_id, _, _) in enumerate(tenants):
            content = io.BytesIO(); Image.new('RGB', (4, 4), ['blue', 'green'][index]).save(content, format='PNG')
            key = await storage.save_image(org_id, 'organization-branding', content.getvalue())
            (await db.get(Organization, org_id)).logo_file_key = key
            saved, _ = await storage.read_image(org_id, key)
            files.append({'organization_id': str(org_id), 'key': key, 'sha256': hashlib.sha256(saved).hexdigest()})
    try:
        await storage.read_image(tenants[1][0], files[0]['key'])
    except ValueError:
        check(True, 'stored files enforce organization ownership before recovery')
    else: raise AssertionError('Cross-tenant file was readable')
    await engine.dispose()
    return {'status': 'pass', 'cases_passed': len(passed), 'cases': passed, 'files': files,
        'fixtures': 'Synthetic tenants and generated images only in owned disposable rehearsal'}


if __name__ == '__main__':
    print(json.dumps(asyncio.run(run()), indent=2))
