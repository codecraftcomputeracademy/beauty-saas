"""Upgrade populated pre-benefit storage without inventing contracts or grants."""
import sys
from verify_phase0_environment import command, CheckFailed
from phase8_plan_upgrade_fixture import existing_plan_upgrade

def existing_benefit_upgrade(docker,name,env):
    existing_plan_upgrade(docker,name,env)
    database="phase8_existing_plans";old={**env,"POSTGRES_DB":database}
    def sql(statement):
        return command([docker,"exec",name,"psql","-U","phase0","-d",database,"-v","ON_ERROR_STOP=1","-At","-c",statement]).stdout.strip()
    sql("""
      INSERT INTO invoices(id,organization_id,branch_id,invoice_number,currency_code,subtotal,
        discount_type,discount_value,discount_amount,tax_rate_percent,tax_amount,total_amount,paid_amount,
        balance_carried_amount,transferred_amount,credited_amount,credited_tax_amount,status,created_by_user_id)
      SELECT gen_random_uuid(),b.organization_id,b.id,'LEGACY-BENEFIT-UPGRADE','INR',100,'NONE',0,0,0,0,100,100,0,0,0,0,'PAID',u.id
      FROM branches b JOIN users u ON u.organization_id=b.organization_id AND u.username='owner';
      INSERT INTO invoice_payments(id,organization_id,invoice_id,amount,method,received_by_user_id)
      SELECT gen_random_uuid(),i.organization_id,i.id,100,'CASH',i.created_by_user_id FROM invoices i;
      INSERT INTO benefit_plans(id,organization_id,code,kind,status,revision,created_by_user_id)
      SELECT gen_random_uuid(),organization_id,'PRIOR-PLAN','MEMBERSHIP','ACTIVE',1,id FROM users WHERE username='owner';
      INSERT INTO benefit_plan_versions(id,organization_id,plan_id,revision,definition,reason,created_by_user_id)
      SELECT gen_random_uuid(),organization_id,id,1,'{"kind":"MEMBERSHIP","name":"Prior published terms","currency_code":"INR","price":"1000"}'::jsonb,
        'Retained historical publication',created_by_user_id FROM benefit_plans;
    """)
    before=sql("SELECT jsonb_build_object('invoices',(SELECT jsonb_agg(to_jsonb(i)) FROM invoices i),'payments',(SELECT jsonb_agg(to_jsonb(p)) FROM invoice_payments p),'plans',(SELECT jsonb_agg(to_jsonb(v)) FROM benefit_plan_versions v))")
    command([sys.executable,"-m","alembic","upgrade","c2f91d3087a4"],env=old,timeout=180)
    after=sql("SELECT jsonb_build_object('invoices',(SELECT jsonb_agg(to_jsonb(i)-'prepaid_amount') FROM invoices i),'payments',(SELECT jsonb_agg(to_jsonb(p)) FROM invoice_payments p),'plans',(SELECT jsonb_agg(to_jsonb(v)) FROM benefit_plan_versions v))")
    if before!=after:raise CheckFailed("Existing invoice tender or published plan changed")
    def grants(user):
        return int(sql(f"""SELECT count(DISTINCT p.id) FROM users u JOIN role_assignments a ON a.user_id=u.id
        JOIN role_permissions rp ON rp.role_id=a.role_id JOIN permissions p ON p.id=rp.permission_id
        WHERE u.username='{user}' AND p.code IN ('MEMBERSHIP_SELL','MEMBERSHIP_REDEEM','MEMBERSHIP_MANAGE','MEMBERSHIP_CANCEL')"""))
    if grants("owner")!=4 or grants("delegate")!=0:raise CheckFailed("Benefit workflow authority leaked to a shared delegate")
    if sql("SELECT count(*) FROM role_assignments a JOIN roles r ON r.id=a.role_id WHERE r.code='SHARED'")!="2":
        raise CheckFailed("Shared assignments changed")
    if sql("SELECT (SELECT count(*) FROM benefit_accounts)+(SELECT count(*) FROM benefit_events)")!="0":
        raise CheckFailed("Migration invented customer benefits")
    command([sys.executable,"-m","alembic","upgrade","c2f91d3087a4"],env=old,timeout=180)
    return {"status":"pass","owner_workflow_permissions":4,"new_delegate_permissions":0,"shared_assignments_preserved":2,
        "existing_invoices_tenders_and_plan_versions_preserved":True,"fabricated_customer_benefits":0,"upgrade_rerun":"pass"}
