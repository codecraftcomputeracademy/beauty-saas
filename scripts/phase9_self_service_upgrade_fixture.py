"""Upgrade retained access/visit data without granting policy control to delegates."""
import sys
from verify_phase0_environment import command, CheckFailed
from phase9_customer_access_upgrade_fixture import existing_customer_access_upgrade


def existing_self_service_upgrade(docker, name, env):
    foundation = existing_customer_access_upgrade(docker, name, env)
    database = "phase9_existing_access"
    old = {**env, "POSTGRES_DB": database}
    def sql(statement):
        return command([docker,"exec",name,"psql","-U","phase0","-d",database,"-v","ON_ERROR_STOP=1","-At","-c",statement]).stdout.strip()
    sql("""INSERT INTO customer_portal_accounts(id,organization_id,customer_id,status,generation,created_by_user_id)
        SELECT gen_random_uuid(),c.organization_id,c.id,'INVITED',1,u.id FROM customers c JOIN users u
        ON u.organization_id=c.organization_id AND u.username='owner';
        INSERT INTO appointments(id,organization_id,branch_id,customer_id,appointment_number,scheduled_start,scheduled_end,status,booking_source)
        SELECT gen_random_uuid(),c.organization_id,b.id,c.id,'LEGACY-VISIT',now()+interval '2 days',now()+interval '2 days 1 hour','BOOKED','PHONE'
        FROM customers c JOIN branches b ON b.organization_id=c.organization_id;
        INSERT INTO appointment_events(id,organization_id,appointment_id,event_type,created_by_user_id)
        SELECT gen_random_uuid(),a.organization_id,a.id,'BOOKED',u.id FROM appointments a JOIN users u
        ON u.organization_id=a.organization_id AND u.username='owner';""")
    original = {table:sql(f"SELECT row_to_json(x)::text FROM {table} x ORDER BY id") for table in ("customers","customer_portal_accounts","appointments")}
    event = sql("SELECT id||':'||appointment_id||':'||created_by_user_id FROM appointment_events ORDER BY id")
    command([sys.executable,"-m","alembic","upgrade","e41b3f52a9c6"],env=old,timeout=180)
    for table, before in original.items():
        if sql(f"SELECT row_to_json(x)::text FROM {table} x ORDER BY id") != before:
            raise CheckFailed("Self-service upgrade changed retained " + table)
    if sql("SELECT id||':'||appointment_id||':'||created_by_user_id FROM appointment_events ORDER BY id") != event:
        raise CheckFailed("Original staff event changed")
    def grants(name):
        return sql(f"""SELECT count(DISTINCT p.id) FROM users u JOIN role_assignments a ON a.user_id=u.id
            JOIN role_permissions rp ON rp.role_id=a.role_id JOIN permissions p ON p.id=rp.permission_id
            WHERE u.username='{name}' AND p.code='APPOINTMENT_POLICY_MANAGE'""")
    if grants("owner") != "1" or grants("delegate") != "0": raise CheckFailed("Policy authority leaked to shared delegate")
    if sql("SELECT count(*) FROM customer_portal_commands") != "0": raise CheckFailed("Migration invented customer commands")
    if sql("SELECT count(*) FROM appointment_settings WHERE settings->>'customer_booking_enabled'='true'") != "0":
        raise CheckFailed("Migration opened online booking")
    command([sys.executable,"-m","alembic","upgrade","e41b3f52a9c6"],env=old,timeout=180)
    return {"status":"pass","access_foundation":foundation,"retained_accounts_customers_and_visits":True,
        "staff_actor_preserved":True,"owner_policy_permissions":1,"new_delegate_permissions":0,
        "fabricated_commands":0,"booking_enabled_by_migration":False,"upgrade_rerun":"pass"}
