"""Complete Phase 9 API, concurrency, migration and restore acceptance. No live data."""
import json
import sys
from verify_phase0_environment import ROOT, command, rehearsal
from phase9_self_service_upgrade_fixture import existing_self_service_upgrade


def checks(docker, name, env, run_id):
    command([docker,"exec",name,"psql","-U","phase0","-d","phase0_rehearsal","-v","ON_ERROR_STOP=1","-c",
        f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    test_env = {**env,"BEAUTY_REHEARSAL_ID":run_id,"CUSTOMER_PORTAL_ENABLED":"true",
        "LOGIN_PEER_LIMIT":"5000","LOGIN_ACCOUNT_LIMIT":"500"}
    results = {}
    for label, script in (("customer_access","check_customer_access.py"),("staff_booking_regression","check_front_desk.py"),
        ("benefit_regression","check_benefit_workflows.py"),("customer_workflows","check_portal_workflows.py")):
        result = command([sys.executable,"scripts/diagnostics/"+script],env=test_env,timeout=480)
        results[label] = json.loads(result.stdout)
    report = {"status":"pass","cases_passed":sum(result["cases_passed"] for result in results.values()),
        "suites":results,"existing_data_upgrade":existing_self_service_upgrade(docker,name,env)}
    (ROOT/"project-planning/evidence/phase9-self-service-api.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    return report


if __name__ == "__main__":
    result = rehearsal(post_migration_check=checks)
    report = {"scope":"phase9_customer_self_service","live_database_used":False,"rehearsal":result,"status":result["status"]}
    output = json.dumps(report,indent=2)
    (ROOT/"project-planning/evidence/phase9-self-service.json").write_text(output+"\n",encoding="utf-8")
    print(output)
    sys.exit(0 if result["status"] == "pass" else 1)
