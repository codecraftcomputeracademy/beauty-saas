"""Preserve existing data and avoid granting membership controls to shared delegates."""
import sys
from verify_phase0_environment import command, CheckFailed

def existing_membership_policy_upgrade(docker,name,env):
    database="phase8_existing_policies"
    command([docker,"exec",name,"createdb","-U","phase0",database])
    old={**env,"POSTGRES_DB":database}
    command([sys.executable,"-m","alembic","upgrade","9fc6ea0d5471"],env=old,timeout=180)
    def sql(statement):
        return command([docker,"exec",name,"psql","-U","phase0","-d",database,"-v","ON_ERROR_STOP=1","-At","-c",statement]).stdout.strip()
    sql("""
        INSERT INTO organizations(id,timezone,currency_code,locale,country_code,client_id,name,slug,code,hostname,status,validity_until)
        VALUES(gen_random_uuid(),'UTC','INR','en-IN','IN','policy-upgrade','Fixture','policy-upgrade','policy-upgrade','policy-upgrade.invalid','ACTIVE',current_date+1);
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),id,'owner','fixture-no-login','ACTIVE' FROM organizations WHERE code='policy-upgrade';
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),id,'delegate','fixture-no-login','ACTIVE' FROM organizations WHERE code='policy-upgrade';
        UPDATE organizations SET administrator_user_id=(SELECT id FROM users WHERE username='owner') WHERE code='policy-upgrade';
        INSERT INTO roles(id,organization_id,code,name,role_type,status)
        SELECT gen_random_uuid(),id,'SHARED','Shared legacy role','CUSTOM','ACTIVE' FROM organizations WHERE code='policy-upgrade';
        INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),u.organization_id,u.id,r.id,'ACTIVE' FROM users u JOIN roles r ON r.organization_id=u.organization_id WHERE r.code='SHARED';
        INSERT INTO branches(id,organization_id,code,name,timezone,currency_code,status,branch_type,country_code)
        SELECT gen_random_uuid(),id,'A','Branch','UTC','INR','ACTIVE','BRANCH','IN' FROM organizations WHERE code='policy-upgrade';
    """)
    before=sql("SELECT id || ':' || organization_id || ':' || code || ':' || currency_code FROM branches ORDER BY id")
    command([sys.executable,"-m","alembic","upgrade","a0d7fb1e6582"],env=old,timeout=180)
    if sql("SELECT id || ':' || organization_id || ':' || code || ':' || currency_code FROM branches ORDER BY id")!=before:
        raise CheckFailed("Existing branch data changed")
    def grants(name):
        return int(sql(f"""SELECT count(DISTINCT p.id) FROM users u JOIN role_assignments a ON a.user_id=u.id
            JOIN role_permissions rp ON rp.role_id=a.role_id JOIN permissions p ON p.id=rp.permission_id
            WHERE u.username='{name}' AND p.code IN ('MEMBERSHIP_POLICY_VIEW','MEMBERSHIP_POLICY_MANAGE')"""))
    if grants("owner")!=2 or grants("delegate")!=0:raise CheckFailed("Policy authority leaked to a shared delegate")
    if sql("SELECT count(*) FROM role_assignments a JOIN roles r ON r.id=a.role_id WHERE r.code='SHARED'")!="2":
        raise CheckFailed("Shared assignments changed")
    if sql("SELECT count(*) FROM membership_policy_versions")!="0":
        raise CheckFailed("Migration invented an approved policy")
    command([sys.executable,"-m","alembic","upgrade","a0d7fb1e6582"],env=old,timeout=180)
    return {"status":"pass","owner_policy_permissions":2,"new_delegate_permissions":0,"shared_assignments_preserved":2,
            "branch_data_preserved":True,"fabricated_policy_versions":0,"upgrade_rerun":"pass"}
