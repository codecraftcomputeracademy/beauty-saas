"""Rehearse Phase 3 financial commands in owned disposable databases only."""
import json
import sys
from verify_phase0_environment import ROOT, command, rehearsal, CheckFailed

def financial_checks(docker, name, env, run_id):
    command([docker,"exec",name,"psql","-U","phase0","-d","phase0_rehearsal","-v","ON_ERROR_STOP=1","-c",
             f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    result=command([sys.executable,"scripts/diagnostics/check_financial_integrity.py"],
        env={**env,"BEAUTY_REHEARSAL_ID":run_id},timeout=240)
    report = json.loads(result.stdout)
    report["existing_data_upgrade"] = existing_finance_upgrade(docker,name,env)
    return report

def existing_finance_upgrade(docker,name,env):
    """Existing shared grants and legacy balances must survive the additive migration."""
    db_name="phase3_existing_finance"
    command([docker,"exec",name,"createdb","-U","phase0",db_name])
    legacy={**env,"POSTGRES_DB":db_name}
    command([sys.executable,"-m","alembic","upgrade","3a71d4be920c"],env=legacy,timeout=180)
    def sql(statement):
        return command([docker,"exec",name,"psql","-U","phase0","-d",db_name,"-v","ON_ERROR_STOP=1","-At","-c",statement]).stdout.strip()
    sql("""
        INSERT INTO organizations(id,timezone,currency_code,locale,country_code,client_id,name,slug,code,hostname,status,validity_until)
        VALUES(gen_random_uuid(),'Asia/Kolkata','INR','en-IN','IN','finance-upgrade','Fixture','finance-upgrade','finance-upgrade','finance-upgrade.invalid','ACTIVE',current_date+1);
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),o.id,n,'fixture-no-login','ACTIVE' FROM organizations o
        CROSS JOIN (VALUES ('owner'),('delegate')) names(n) WHERE o.code='finance-upgrade';
        UPDATE organizations o SET administrator_user_id=u.id FROM users u
        WHERE o.code='finance-upgrade' AND u.organization_id=o.id AND u.username='owner';
        INSERT INTO roles(id,organization_id,code,name,role_type,status)
        SELECT gen_random_uuid(),id,'SHARED','Shared role','CUSTOM','ACTIVE' FROM organizations WHERE code='finance-upgrade';
        INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p WHERE r.code='SHARED' AND p.code='BILLING_CREATE';
        INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),r.organization_id,u.id,r.id,'ACTIVE' FROM roles r JOIN users u ON u.organization_id=r.organization_id WHERE r.code='SHARED';
        INSERT INTO branches(id,organization_id,code,name,status,timezone,currency_code,country_code,branch_type)
        SELECT gen_random_uuid(),id,'A','A','ACTIVE','Asia/Kolkata','INR','IN','BRANCH' FROM organizations WHERE code='finance-upgrade';
        INSERT INTO customers(id,organization_id,customer_code,first_name,status)
        SELECT gen_random_uuid(),id,'C1','Legacy','ACTIVE' FROM organizations WHERE code='finance-upgrade';
        INSERT INTO invoices(id,organization_id,branch_id,customer_id,created_by_user_id,invoice_number,currency_code,
                             subtotal,discount_type,discount_value,discount_amount,tax_rate_percent,tax_amount,
                             balance_carried_amount,transferred_amount,total_amount,paid_amount,status)
        SELECT gen_random_uuid(),b.organization_id,b.id,c.id,u.id,'LEGACY','INR',1000,'NONE',0,0,0,0,0,0,1000,0,'UNPAID'
        FROM branches b JOIN customers c ON c.organization_id=b.organization_id
        JOIN users u ON u.organization_id=b.organization_id AND u.username='owner';
        INSERT INTO customer_deposit_transactions(id,organization_id,branch_id,customer_id,transaction_type,amount,reason,created_by_user_id)
        SELECT gen_random_uuid(),b.organization_id,b.id,c.id,'ADJUSTMENT',100,'Legacy fixture',u.id
        FROM branches b JOIN customers c ON c.organization_id=b.organization_id JOIN users u ON u.organization_id=b.organization_id AND u.username='owner';
    """)
    command([sys.executable,"-m","alembic","upgrade","head"],env=legacy,timeout=180)
    counts=sql("""
        SELECT u.username || ':' || count(*) FROM role_assignments a JOIN users u ON u.id=a.user_id
        JOIN roles r ON r.id=a.role_id JOIN role_permissions rp ON rp.role_id=r.id JOIN permissions p ON p.id=rp.permission_id
        WHERE r.code='PLATFORM_OWNER_FINANCE' GROUP BY u.username;
    """)
    if counts != "owner:7":
        raise CheckFailed("Finance authority escaped the designated owner: "+counts)
    preserved=sql("""
        SELECT (SELECT count(*) FROM role_assignments a JOIN roles r ON r.id=a.role_id WHERE r.code='SHARED'),
               (SELECT count(*) FROM invoices WHERE invoice_number='LEGACY' AND total_amount=1000 AND customer_name_snapshot IS NULL),
               (SELECT count(*) FROM customer_deposit_transactions WHERE amount=100 AND method IS NULL AND currency_code IS NULL),
               (SELECT count(*) FROM financial_commands);
    """)
    if preserved != "2|1|1|0":
        raise CheckFailed("Existing financial records or assignments changed: "+preserved)
    sql("""
        DO $$ BEGIN
            BEGIN
                UPDATE branches SET currency_code='USD' WHERE code='A';
                RAISE EXCEPTION 'Currency update should have been rejected';
            EXCEPTION WHEN check_violation THEN NULL;
            END;
        END $$;
    """)
    sql("""
        DO $$ BEGIN
            BEGIN
                UPDATE branches SET timezone='UTC' WHERE code='A';
                RAISE EXCEPTION 'Timezone update should have been rejected';
            EXCEPTION WHEN check_violation THEN NULL;
            END;
        END $$;
    """)
    return {"status":"pass","owner_finance_permissions":7,"shared_assignments_preserved":2,
            "legacy_invoice_and_deposit_preserved":True,"fabricated_receipts":0,"currency_change_rejected":True}


if __name__=="__main__":
    result=rehearsal(post_migration_check=financial_checks)
    report={"scope":"phase3_financial_integrity","live_database_used":False,"rehearsal":result,"status":result["status"]}
    output=json.dumps(report,indent=2)
    (ROOT/"project-planning/evidence/phase3-financial.json").write_text(output+"\n",encoding="utf-8")
    print(output)
    sys.exit(0 if result["status"]=="pass" else 1)
