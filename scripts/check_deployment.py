"""Read-only deployment preflight for the explicitly configured environment."""
import argparse
import asyncio
import json
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-only',action='store_true',help='Do not connect to any database')
    args=parser.parse_args()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
    try:
        from app.core.deployment_preflight import inspect_deployment
        from app.database import engine
    except Exception as exc:
        print(json.dumps({'status':'blocked','stage':'configuration','error_type':type(exc).__name__}))
        return 2
    async def run():
        try:
            return await inspect_deployment(args.config_only)
        finally:
            await engine.dispose()
    report=asyncio.run(run())
    print(json.dumps(report,indent=2))
    return 0 if report['status'] in ('pass','configuration_only') else 2


if __name__=='__main__':
    raise SystemExit(main())
