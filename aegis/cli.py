"""JSON CLI for integrations; checkpoint payloads are encoded as base64."""
import argparse
import base64
import binascii
import json
import sqlite3
import sys

from .store import AegisStore, IntegrityError


def main() -> int:
    parser = argparse.ArgumentParser(prog="aegis")
    parser.add_argument("--db", required=True, help="SQLite database path (in a trusted directory)")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("checkpoint")
    create.add_argument("--agent", required=True); create.add_argument("--actor", required=True)
    create.add_argument("--label"); create.add_argument("--file", required=True, help="read bytes from file, or - for stdin")
    listing = commands.add_parser("list"); listing.add_argument("--agent", required=True)
    restore = commands.add_parser("restore")
    restore.add_argument("--agent", required=True); restore.add_argument("--actor", required=True); restore.add_argument("--id", required=True)
    signal = commands.add_parser("signal")
    signal.add_argument("--agent", required=True); signal.add_argument("--actor", required=True); signal.add_argument("--reason", required=True)
    pending = commands.add_parser("pending"); pending.add_argument("--agent", required=True)
    ack = commands.add_parser("ack")
    ack.add_argument("--agent", required=True); ack.add_argument("--actor", required=True); ack.add_argument("--id", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("--output", required=True, help="new backup file in a trusted directory")
    verify = commands.add_parser("verify-audit")
    verify.add_argument("--anchor-count", type=int); verify.add_argument("--anchor-head")
    configure = commands.add_parser("policy-configure")
    configure.add_argument("--agent", required=True); configure.add_argument("--actor", required=True)
    configure.add_argument("--limits", required=True, help="JSON object of warning/critical metric thresholds")
    evaluate = commands.add_parser("policy-evaluate")
    evaluate.add_argument("--agent", required=True); evaluate.add_argument("--actor", required=True)
    evaluate.add_argument("--sample", required=True, help="JSON object of observed metric values")
    status = commands.add_parser("policy-status"); status.add_argument("--agent", required=True)
    reset = commands.add_parser("policy-reset")
    reset.add_argument("--agent", required=True); reset.add_argument("--actor", required=True); reset.add_argument("--reason", required=True)
    audit = commands.add_parser("audit"); audit.add_argument("--after", type=int, default=0)
    args = parser.parse_args()
    try:
        with AegisStore(args.db) as store:
            if args.command == "checkpoint":
                if args.file == "-":
                    payload = sys.stdin.buffer.read()
                else:
                    with open(args.file, "rb") as source:
                        payload = source.read()
                result = store.create_checkpoint(args.agent, payload, args.actor, args.label)
            elif args.command == "list":
                result = store.list_checkpoints(args.agent)
            elif args.command == "restore":
                result = {"payload_base64": base64.b64encode(store.restore_checkpoint(args.agent, args.id, args.actor)).decode("ascii")}
            elif args.command == "signal":
                result = store.request_soft_kill(args.agent, args.actor, args.reason)
            elif args.command == "pending":
                result = store.pending_signals(args.agent)
            elif args.command == "ack":
                store.acknowledge_signal(args.agent, args.id, args.actor); result = {"acknowledged": True}
            elif args.command == "audit":
                result = store.audit_events(args.after)
            elif args.command == "backup":
                result = store.backup(args.output)
            elif args.command == "policy-configure":
                result = store.configure_policy(args.agent, args.actor, json.loads(args.limits))
            elif args.command == "policy-evaluate":
                result = store.evaluate_policy(args.agent, args.actor, json.loads(args.sample))
            elif args.command == "policy-status":
                result = store.policy_status(args.agent)
            elif args.command == "policy-reset":
                result = store.reset_policy(args.agent, args.actor, args.reason)
            else:
                result = store.verify_audit(args.anchor_count, args.anchor_head)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, IntegrityError, binascii.Error) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
