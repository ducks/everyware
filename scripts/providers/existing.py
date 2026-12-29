"""Use a dedicated Debian or Ubuntu VPS with systemd."""
from provision_core import Plan, public_ip


def configure(parser):
    parser.add_argument("--host", required=True, help="public IPv4 of a dedicated VPS")
    parser.add_argument("--user", default="operator", help="SSH user with passwordless sudo")


def plan(args):
    host = public_ip(args.host)
    return Plan(f"Install a Freenet systemd service on {args.user}@{host}. "
                "Allow inbound UDP 31337 yourself. SSH and firewall settings stay unchanged.",
                {"host": host, "name": host}, args.user)


def acquire(job):
    return job.record["target"]["host"]


resume = acquire  # Pure address lookup. No server is created.
