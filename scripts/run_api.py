"""Portable API launch; no migrations, no reload, no raw access URLs in logs."""
import argparse
import ipaddress
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def trusted_proxy(value):
    try:
        ipaddress.ip_network(value, strict=False)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('Use an explicit trusted proxy IP or CIDR; wildcard trust is not allowed') from exc
    return value


def parser():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--host', default='127.0.0.1')
    args.add_argument('--port', type=int, default=8000)
    args.add_argument('--workers', type=int, default=1)
    args.add_argument('--limit-concurrency', type=int, default=100)
    args.add_argument('--proxy-ip', action='append', type=trusted_proxy, default=[])
    return args


def main():
    args_parser = parser()
    args = args_parser.parse_args()
    if not 1 <= args.port <= 65535 or not 1 <= args.workers <= 16 or args.limit_concurrency < 1:
        args_parser.error('Port, workers and concurrency must be within the supported positive bounds')
    sys.path.insert(0, str(ROOT/'backend'))
    import uvicorn
    from app.core.config import settings
    from app.core.operational_logging import logging_config
    # Validate before spawning workers; database/file readiness is checked separately.
    _ = settings.database_url
    uvicorn.run('main:app', host=args.host, port=args.port, workers=args.workers,
                access_log=False, log_config=logging_config(),
                proxy_headers=bool(args.proxy_ip), forwarded_allow_ips=','.join(args.proxy_ip),
                limit_concurrency=args.limit_concurrency, timeout_graceful_shutdown=30,
                server_header=False)


if __name__ == '__main__':
    main()
