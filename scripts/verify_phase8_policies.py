"""Phase 8A policy rehearsal. No salon database access."""
import json
import sys
from verify_phase0_environment import ROOT, command, rehearsal
from phase8_upgrade_fixture import existing_membership_policy_upgrade

def policy_checks(docker, name, env, run_id):
    command([docker,"exec",name,"psql","-U","phase0","-d","phase0_rehearsal","-v","ON_ERROR_STOP=1","-c",
        f"ALTER DATABASE phase0_rehearsal SET beauty.rehearsal_id = '{run_id}'"])
    result=command([sys.executable,"scripts/diagnostics/check_membership_policies.py"],
        env={**env,"BEAUTY_REHEARSAL_ID":run_id},timeout=240)
    report=json.loads(result.stdout)
    (ROOT/"project-planning/evidence/phase8-policy-api.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    report["existing_data_upgrade"]=existing_membership_policy_upgrade(docker,name,env)
    return report

if __name__=="__main__":
    result=rehearsal(post_migration_check=policy_checks)
    report={"scope":"phase8A_membership_policy_governance","live_database_used":False,"rehearsal":result,"status":result["status"]}
    output=json.dumps(report,indent=2)
    (ROOT/"project-planning/evidence/phase8-policies.json").write_text(output+"\n",encoding="utf-8")
    print(output)
    sys.exit(0 if result["status"]=="pass" else 1)
