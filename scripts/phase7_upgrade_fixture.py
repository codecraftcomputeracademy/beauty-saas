"""Non-destructive populated workforce upgrade and owner-only grants."""
import sys
from verify_phase0_environment import command, CheckFailed


def existing_workforce_upgrade(docker,name,env):
    db_name="phase7_existing_workforce"
    command([docker,"exec",name,"createdb","-U","phase0",db_name])
    legacy={**env,"POSTGRES_DB":db_name}
    command([sys.executable,"-m","alembic","upgrade","8eb5d9fc4360"],env=legacy,timeout=180)
    def sql(statement):
        return command([docker,"exec",name,"psql","-U","phase0","-d",db_name,"-v","ON_ERROR_STOP=1","-At","-c",statement]).stdout.strip()
    sql("""
        INSERT INTO organizations(id,timezone,currency_code,locale,country_code,client_id,name,slug,code,hostname,status,validity_until)
        VALUES(gen_random_uuid(),'UTC','INR','en-IN','IN','workforce-upgrade','Fixture','workforce-upgrade','workforce-upgrade','workforce-upgrade.invalid','ACTIVE',current_date+1);
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),id,'owner','fixture-no-login','ACTIVE' FROM organizations WHERE code='workforce-upgrade';
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),id,'delegate','fixture-no-login','ACTIVE' FROM organizations WHERE code='workforce-upgrade';
        UPDATE organizations SET administrator_user_id=(SELECT id FROM users WHERE username='owner') WHERE code='workforce-upgrade';
        INSERT INTO roles(id,organization_id,code,name,role_type,status)
        SELECT gen_random_uuid(),id,'SHARED','Shared legacy role','CUSTOM','ACTIVE' FROM organizations WHERE code='workforce-upgrade';
        INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),u.organization_id,u.id,r.id,'ACTIVE' FROM users u JOIN roles r ON r.organization_id=u.organization_id WHERE r.code='SHARED';
        INSERT INTO branches(id,organization_id,code,name,timezone,currency_code,status,branch_type,country_code)
        SELECT gen_random_uuid(),id,'A','Branch','UTC','INR','ACTIVE','BRANCH','IN' FROM organizations WHERE code='workforce-upgrade';
        INSERT INTO employees(id,organization_id,employee_code,first_name,status,country_code)
        SELECT gen_random_uuid(),id,'LEGACY','Existing employee','ACTIVE','IN' FROM organizations WHERE code='workforce-upgrade';
        INSERT INTO employee_employments(id,organization_id,employee_id,started_on,status)
        SELECT gen_random_uuid(),organization_id,id,current_date-30,'ACTIVE' FROM employees WHERE employee_code='LEGACY';
        INSERT INTO employee_branch_assignments(id,organization_id,employee_id,branch_id,from_date,status)
        SELECT gen_random_uuid(),e.organization_id,e.id,b.id,current_date-30,'ACTIVE' FROM employees e JOIN branches b ON b.organization_id=e.organization_id;
        INSERT INTO employee_branch_assignments(id,organization_id,employee_id,branch_id,from_date,status)
        SELECT gen_random_uuid(),e.organization_id,e.id,b.id,current_date-29,'ACTIVE' FROM employees e JOIN branches b ON b.organization_id=e.organization_id;
    """)
    refused=command([sys.executable,"-m","alembic","upgrade","head"],env=legacy,timeout=180,check=False)
    if refused.returncode==0 or "duplicate active employee branch assignments" not in refused.stderr:
        raise CheckFailed("Expected duplicate assignment preflight: "+refused.stderr[-700:])
    if sql("SELECT version_num FROM alembic_version")!="8eb5d9fc4360" or sql("SELECT count(*) FROM employee_branch_assignments")!="2":
        raise CheckFailed("Failed workforce preflight mutated history")
    # Correct only the deliberately malformed synthetic fixture, never salon data.
    sql("DELETE FROM employee_branch_assignments WHERE from_date=current_date-29")
    snapshot=sql("SELECT id || ':' || employee_id || ':' || started_on || ':' || status FROM employee_employments")
    branches=sql("SELECT id || ':' || employee_id || ':' || branch_id || ':' || from_date FROM employee_branch_assignments")
    command([sys.executable,"-m","alembic","upgrade","head"],env=legacy,timeout=180)
    if sql("SELECT id || ':' || employee_id || ':' || started_on || ':' || status FROM employee_employments")!=snapshot:
        raise CheckFailed("Employment history was rewritten")
    if sql("SELECT id || ':' || employee_id || ':' || branch_id || ':' || from_date FROM employee_branch_assignments")!=branches:
        raise CheckFailed("Branch history was rewritten")
    def grant_count(username):
        return int(sql(f"""
            SELECT count(DISTINCT p.id) FROM users u JOIN role_assignments a ON a.user_id=u.id
            JOIN role_permissions rp ON rp.role_id=a.role_id JOIN permissions p ON p.id=rp.permission_id
            WHERE u.username='{username}' AND p.code IN ('EMPLOYEE_DOCUMENT_VIEW','EMPLOYEE_DOCUMENT_MANAGE')
        """))
    if grant_count("owner")!=2 or grant_count("delegate")!=0:
        raise CheckFailed("Document authority leaked to shared delegate")
    if sql("SELECT count(*) FROM role_assignments a JOIN roles r ON r.id=a.role_id WHERE r.code='SHARED'")!="2":
        raise CheckFailed("Shared assignments changed")
    command([sys.executable,"-m","alembic","upgrade","head"],env=legacy,timeout=180)
    return {"status":"pass","duplicate_assignments_refused_without_mutation":True,
            "employment_and_branch_history_preserved":True,"owner_document_permissions":2,
            "new_delegate_permissions":0,"shared_assignments_preserved":2,"upgrade_rerun":"pass"}
