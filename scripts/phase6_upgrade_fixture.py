"""Populated inventory upgrade and deliberate drift refusal in disposable databases."""
import sys
from verify_phase0_environment import command, CheckFailed


def existing_inventory_upgrade(docker, name, env):
    db_name = "phase6_existing_inventory"
    command([docker, "exec", name, "createdb", "-U", "phase0", db_name])
    legacy = {**env, "POSTGRES_DB": db_name}
    command([sys.executable, "-m", "alembic", "upgrade", "7da4c8eb325f"], env=legacy, timeout=180)
    def sql(statement):
        return command([docker, "exec", name, "psql", "-U", "phase0", "-d", db_name, "-v", "ON_ERROR_STOP=1", "-At", "-c", statement]).stdout.strip()
    sql("""
        INSERT INTO organizations(id,timezone,currency_code,locale,country_code,client_id,name,slug,code,hostname,status,validity_until)
        VALUES(gen_random_uuid(),'Asia/Kolkata','INR','en-IN','IN','inventory-upgrade','Fixture','inventory-upgrade','inventory-upgrade','inventory-upgrade.invalid','ACTIVE',current_date+1);
        INSERT INTO users(id,organization_id,username,password_hash,status)
        SELECT gen_random_uuid(),id,'owner','fixture-no-login','ACTIVE' FROM organizations WHERE code='inventory-upgrade';
        INSERT INTO branches(id,organization_id,code,name,timezone,currency_code,status,branch_type,country_code)
        SELECT gen_random_uuid(),id,'A','Branch','Asia/Kolkata','INR','ACTIVE','BRANCH','IN' FROM organizations WHERE code='inventory-upgrade';
        INSERT INTO products(id,organization_id,product_code,name,product_type,unit_of_measure,reorder_level,status)
        SELECT gen_random_uuid(),id,'LEGACY','Legacy stock','BACKBAR','EA',0,'ACTIVE' FROM organizations WHERE code='inventory-upgrade';
        INSERT INTO branch_product_balances(id,organization_id,branch_id,product_id,quantity_on_hand)
        SELECT gen_random_uuid(),b.organization_id,b.id,p.id,5 FROM branches b JOIN products p ON p.organization_id=b.organization_id WHERE p.product_code='LEGACY';
    """)
    refused = command([sys.executable, "-m", "alembic", "upgrade", "head"], env=legacy, timeout=180, check=False)
    if refused.returncode == 0 or "Stock ledger/balance mismatch" not in refused.stderr:
        raise CheckFailed("Deliberately inconsistent stock was not rejected: "+refused.stderr[-700:])
    if sql("SELECT version_num FROM alembic_version") != "7da4c8eb325f":
        raise CheckFailed("Failed preflight changed migration head")
    if sql("SELECT quantity_on_hand FROM branch_product_balances") != "5.000":
        raise CheckFailed("Failed preflight rewrote legacy quantity")
    # Fixture construction only: provide the original legacy movement before exercising the valid upgrade.
    sql("""
        INSERT INTO inventory_movements(id,organization_id,branch_id,product_id,movement_type,quantity_delta,quantity_after,reason,idempotency_key,actor_user_id)
        SELECT gen_random_uuid(),b.organization_id,b.id,p.id,'ADJUSTMENT',5,5,'Legacy fixture opening',gen_random_uuid(),u.id
        FROM branches b JOIN products p ON p.organization_id=b.organization_id JOIN users u ON u.organization_id=b.organization_id;
    """)
    original = sql("SELECT id || ':' || quantity_delta || ':' || reason FROM inventory_movements")
    command([sys.executable, "-m", "alembic", "upgrade", "head"], env=legacy, timeout=180)
    if sql("SELECT id || ':' || quantity_delta || ':' || reason FROM inventory_movements") != original:
        raise CheckFailed("Upgrade rewrote legacy stock evidence")
    if sql("SELECT quantity_on_hand || ':' || revision FROM branch_product_balances") != "5.000:0":
        raise CheckFailed("Upgrade changed balance or fabricated revisions")
    if sql("SELECT count(*) FROM inventory_commands") != "0":
        raise CheckFailed("Upgrade fabricated command history")
    command([sys.executable, "-m", "alembic", "upgrade", "head"], env=legacy, timeout=180)
    return {"status":"pass","drift_refused_without_mutation":True,"legacy_movement_and_balance_preserved":True,
            "fabricated_commands":0,"upgrade_rerun":"pass"}
