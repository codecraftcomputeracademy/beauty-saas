"""Build a portable production bundle without inheriting a local development API URL."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]


def api_origin(value):
    url=urlsplit(value)
    if url.scheme!='https' or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise argparse.ArgumentTypeError('Use an HTTPS origin without a path, credentials, query or fragment')
    return value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-origin',type=api_origin,default=None,help='Explicit tenant API origin; default is the serving origin')
    args=parser.parse_args()
    npm=shutil.which('npm.cmd' if sys.platform=='win32' else 'npm')
    if not npm:
        parser.error('Node/npm is required')
    env={**os.environ,'VITE_API_BASE_URL':args.api_origin or ''}
    return subprocess.run([npm,'run','build'],cwd=ROOT/'frontend',env=env,timeout=300).returncode


if __name__=='__main__':
    raise SystemExit(main())
