"""Read-only checks; this does not deploy, change roles, migrate or write files."""
import asyncio
import os
from sqlalchemy import text

from app.core.config import settings
from app.core.health import check_database_ready, SchemaNotReady
from app.database import engine


def configuration_checks():
    root = settings.resolved_storage_root
    return {
        'production_environment': settings.app_env == 'production',
        'explicit_hosts': '*' not in settings.allowed_hosts,
        'persistent_storage_directory_exists': root.is_absolute() and root.is_dir(),
        'storage_access_advertised': root.is_dir() and os.access(root, os.R_OK | os.W_OK | os.X_OK),
        'database_connection_ceiling_per_process': settings.database_pool_size + settings.database_max_overflow,
    }


async def database_privilege_checks():
    async with engine.connect() as connection:
        async with connection.begin():
            await connection.execute(text('SET TRANSACTION READ ONLY'))
            role = (await connection.execute(text('''SELECT rolsuper, rolcreatedb, rolcreaterole,
                rolreplication, rolbypassrls FROM pg_roles WHERE rolname=current_user'''))).one()
            owns_tables = bool(await connection.scalar(text('''SELECT EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relkind IN ('r','p')
                AND pg_has_role(c.relowner, 'MEMBER'))''')))
            return {'runtime_role_has_administrative_flags': any(role),
                    'runtime_role_owns_tables_or_is_owner_member': owns_tables}


async def inspect_deployment(config_only=False):
    checks=configuration_checks()
    issues=[key for key in ('production_environment','explicit_hosts','persistent_storage_directory_exists','storage_access_advertised') if not checks[key]]
    if not config_only:
        try:
            await asyncio.wait_for(check_database_ready(),settings.readiness_timeout_seconds)
            checks['database_schema']='compatible'
            privileges=await asyncio.wait_for(database_privilege_checks(),settings.readiness_timeout_seconds)
            checks.update(privileges)
            issues.extend(key for key,value in privileges.items() if value)
        except SchemaNotReady:
            checks['database_schema']='incompatible';issues.append('database_schema')
        except Exception:
            checks['database_schema']='unverified';issues.append('database_access')
    else:
        checks['database_schema']='not_checked'
    return {'scope':'phase10_read_only_deployment_preflight',
            'status':'blocked' if issues else ('configuration_only' if config_only else 'pass'),
            'checks':checks,'issues':issues,'mutations_performed':False,
            'not_certified':['actual file write/shared persistence','backup restore and recovery time',
                             'edge TLS/proxy/tenant routing','peak load','operator UAT',
                             'complete least-privilege grant matrix']}
