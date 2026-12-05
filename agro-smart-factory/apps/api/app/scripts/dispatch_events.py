"""Deliver pending integration events (webhooks n8n/ERP, e-mail alerts).

Usage:
    uv run python -m app.scripts.dispatch_events            # one pass (cron every minute)
    uv run python -m app.scripts.dispatch_events --loop 30  # worker: one pass every 30 s
Destinations come from WEBHOOK_URL / WEBHOOK_SIGNING_SECRET and SMTP_* (see .env.example).
"""

import argparse
import json
import time

from app.services.integrations import dispatch_pending


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=200, help="Max events per tenant and pass")
    parser.add_argument("--loop", type=int, default=0, help="Seconds between passes (0 = single pass)")
    args = parser.parse_args(argv)
    while True:
        print(json.dumps(dispatch_pending(limit=args.limit)), flush=True)
        if args.loop <= 0:
            return 0
        time.sleep(args.loop)


if __name__ == "__main__":
    raise SystemExit(main())
