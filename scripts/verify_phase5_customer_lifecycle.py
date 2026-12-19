"""Rehearse Phase 5 only in owned disposable PostgreSQL databases."""
import json
import sys
from verify_phase0_environment import ROOT, command, rehearsal, CheckFailed

def existing_customer_upgrade(docker,name,env):
    db_name="phase5_existing_customers"
    command([docker,"exec",name,"createdb","-U","phase0",db_name])
    legacy={**env,"POSTGRES_DB":db_name}
    command([sys.executable,"-m","alembic","upgrade","6c93f7da214e"],env=legacy,timeout=180)
    def sql(statement):
        return command([docker,"exec",name,"psql","-U","phase0","-d",db_name,"-v","ON_ERROR_STOP=1","-At","-c",statement]).stdout.strip()
    sql("""
        INSERT INTO organizations(id,timezone,currency_code,locale,country_code,client_id,name,slug,code,hostname,status,validity_until)
        VALUES(gen_random_uuid(),'Asia/Kolkata','INR','en-IN','IN','customer-upgrade','Fixture','customer-upgrade','customer-upgrade','customer-upgrade.invalid','ACTIVE',current_date+1);
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),o.id,n,'fixture-no-login','ACTIVE' FROM organizations o
        CROSS JOIN (VALUES ('owner'),('delegate')) names(n) WHERE o.code='customer-upgrade';
        UPDATE organizations o SET administrator_user_id=u.id FROM users u WHERE o.code='customer-upgrade' AND u.organization_id=o.id AND u.username='owner';
        INSERT INTO roles(id,organization_id,code,name,role_type,status)
        SELECT gen_random_uuid(),id,'SHARED','Shared role','CUSTOM','ACTIVE' FROM organizations WHERE code='customer-upgrade';
        INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),r.organization_id,u.id,r.id,'ACTIVE' FROM roles r JOIN users u ON u.organization_id=r.organization_id WHERE r.code='SHARED';
        INSERT INTO customers(id,organization_id,customer_code,first_name,status)
        SELECT gen_random_uuid(),id,'C1','Legacy customer','ACTIVE' FROM organizations WHERE code='customer-upgrade';
        INSERT INTO customer_leads(id,organization_id,lead_code,full_name,status,customer_id)
        SELECT gen_random_uuid(),organization_id,'LINKED','Linked lead','CONVERTED',id FROM customers WHERE customer_code='C1';
        INSERT INTO customer_leads(id,organization_id,lead_code,full_name,status)
        SELECT gen_random_uuid(),id,'ORPHAN','Review required','CONVERTED' FROM organizations WHERE code='customer-upgrade';
        INSERT INTO contact_points(id,organization_id,contact_type,value,normalized_value,status,is_verified)
        SELECT gen_random_uuid(),id,'PHONE','98765-43210','98765-43210','ACTIVE',false FROM organizations WHERE code='customer-upgrade';
        INSERT INTO customer_contact_points(id,organization_id,customer_id,contact_point_id,is_primary)
        SELECT gen_random_uuid(),c.organization_id,c.id,p.id,true FROM customers c JOIN contact_points p ON p.organization_id=c.organization_id WHERE c.customer_code='C1';
    """)
    command([sys.executable,"-m","alembic","upgrade","head"],env=legacy,timeout=180)
    count=sql("""SELECT u.username || ':' || count(*) FROM role_assignments a JOIN users u ON u.id=a.user_id
        JOIN roles r ON r.id=a.role_id JOIN role_permissions rp ON rp.role_id=r.id JOIN permissions p ON p.id=rp.permission_id
        WHERE r.code='PLATFORM_OWNER_CUSTOMER' AND p.code='CUSTOMER_MERGE' GROUP BY u.username""")
    if count!="owner:1": raise CheckFailed("Customer identity authority escaped owner: "+count)
    result=sql("""SELECT (SELECT count(*) FROM role_assignments a JOIN roles r ON r.id=a.role_id WHERE r.code='SHARED'),
        (SELECT count(*) FROM customers WHERE customer_code='C1' AND first_name='Legacy customer' AND merged_into_customer_id IS NULL),
        (SELECT count(*) FROM customer_leads WHERE lead_code='LINKED' AND customer_id IS NOT NULL),
        (SELECT count(*) FROM customer_leads WHERE lead_code='ORPHAN' AND customer_id IS NULL AND status='CONVERTED'),
        (SELECT count(*) FROM contact_points WHERE normalized_value='98765-43210'),
        (SELECT count(*) FROM customer_consent_events)""")
    if result!="2|1|1|1|1|0": raise CheckFailed("Legacy identity was rewritten or consent fabricated: "+result)
    command([sys.executable,"-m","alembic","upgrade","head"],env=legacy,timeout=180)
    return {"status":"pass","owner_only_merge_permission":True,"shared_assignments_preserved":2,
            "legacy_contacts_and_lead_links_preserved":True,"orphan_conversion_retained_for_review":True,"fabricated_consent":0,"upgrade_rerun":"pass"}

def customer_checks(docker,name,env,run_id):
    command([docker,"exec",name,"psql","-U","phase0","-d","phase0_rehearsal","-v","ON_ERROR_STOP=1","-c",
             f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    result=command([sys.executable,"scripts/diagnostics/check_customer_lifecycle.py"],
                   env={**env,"BEAUTY_REHEARSAL_ID":run_id},timeout=240)
    report=json.loads(result.stdout)
    (ROOT/"project-planning/evidence/phase5-api.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    report["existing_data_upgrade"]=existing_customer_upgrade(docker,name,env)
    return report

if __name__=="__main__":
    result=rehearsal(post_migration_check=customer_checks)
    report={"scope":"phase5_customer_lifecycle","live_database_used":False,"rehearsal":result,"status":result["status"]}
    output=json.dumps(report,indent=2)
    (ROOT/"project-planning/evidence/phase5-customer-lifecycle.json").write_text(output+"\n",encoding="utf-8")
    print(output)
    sys.exit(0 if result["status"]=="pass" else 1)
