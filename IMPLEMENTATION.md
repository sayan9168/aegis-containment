# Implementation: phase 0 foundation

This is an initial implementation of durable checkpoint storage, structured audit
records, and **cooperative** soft-kill messages. It is not a sandbox or a
production containment system, and has not had an independent security review.
The CLI provides a language-neutral JSON integration surface; the Python API is
available to Python runtimes. No external dependencies are needed at runtime.

## Storage and trust boundary

Each `AegisStore` opens a SQLite database, enables WAL mode and full synchronous
writes, and serializes mutations using `BEGIN IMMEDIATE`. A mutation and its
audit event are in the same transaction. Instances must not be shared across
threads; independent connections can be used concurrently. Durability depends on
SQLite, the operating system, filesystem, and storage hardware honoring flushes.
SQLite's WAL is storage-level WAL, not a log of agent state mutations. Use a
local filesystem compatible with SQLite WAL; don't assume network filesystems
work. Protect the database, its directory, and WAL/SHM files with operating
system access controls. Use the backup command described below rather than
copying only the database file while it is live.

Payloads are complete opaque byte strings. SHA-256 catches accidental corruption
on restore, but is not authentication: an attacker with database write access
can replace the payload and checksum. Restore returns verified bytes and logs
that read; applying those bytes atomically to a running agent is the caller's
responsibility, and external effects are not rolled back. Agent IDs partition
lookups but do not enforce access control. Actor labels are not authenticated.

Audit records form a SHA-256 hash chain ordered by database sequence, not by
wall-clock time (the clock can move backwards). `verify-audit` detects ordinary
changes or gaps in the retained chain, but cannot detect complete rewriting or
suffix deletion without a trusted external anchor. Persist the returned count
and head outside this database and compare them with retained history as part of
an independently protected logging system. Verification is explicit, not
automatically performed before every operation. Reads and failed operations are
not generally audited. Audit, checkpoints and signals share one database, so
this does not constitute an immutable or independently protected audit log.

A soft-kill request is durable and remains pending until acknowledged. The
agent integration must poll, interrupt work safely, and acknowledge only after
it has acted. Acknowledgement alone does not prove termination; there is no
push delivery, deadline enforcement, hard kill, authentication, or mechanism to
stop an uncooperative agent. Use independent OS/container/VM isolation and
supervision, and do not rely on these primitives for containment.

Full snapshots and CLI input/output are buffered in memory; bound data size at
the integration boundary. No encryption, retention, scheduled automatic backup,
resource limits, service, network/file/syscall monitoring, policy enforcement,
capability revocation, incremental snapshots, mmap restore, adapters, benchmarks,
or tamper-proof audit anchoring is implemented. Failure injection and concurrency
tests here are limited and do not replace chaos testing or security review.

## Usage

Requires Python 3.10+. From the repository:

```sh
python3 -m aegis --db ./state.db checkpoint --agent worker-1 --actor operator --file state.bin
python3 -m aegis --db ./state.db list --agent worker-1
python3 -m aegis --db ./state.db restore --agent worker-1 --actor operator --id CHECKPOINT_ID
python3 -m aegis --db ./state.db signal --agent worker-1 --actor operator --reason 'stop requested'
python3 -m aegis --db ./state.db pending --agent worker-1
python3 -m aegis --db ./state.db ack --agent worker-1 --actor worker-1 --id SIGNAL_ID
python3 -m aegis --db ./state.db audit
python3 -m aegis --db ./state.db verify-audit
python3 -m unittest discover -s tests -v
```

Commands emit JSON on stdout; restore returns `payload_base64`, never raw bytes.
Errors emit JSON to stderr and return nonzero. `checkpoint --file -` reads raw
bytes from stdin. The `aegis` command is available after installing the package.
IDs above are returned by the corresponding create/request command. Treat output
as sensitive when the checkpoint contains private data.

## Resource policy and escalation

The store can persist per-agent metric thresholds and evaluate supplied numeric
samples. Thresholds have caller-defined units and are inclusive: at warning the
level becomes `throttle`, and at critical it becomes `soft_kill`. A missing,
negative, nonnumeric, boolean, NaN or infinite required metric is critical.
The maximum severity is sticky across evaluations and policy reconfiguration.
Each evaluation is audited atomically with its decision; first escalation to
`soft_kill` also queues one durable cooperative signal in the same transaction.
An explicit, audited reset clears the level but **does not** cancel signals;
reset only after investigation and mitigation. A later critical evaluation
queues another signal. Multiple pending signals can therefore exist.

```sh
python3 -m aegis --db ./state.db policy-configure --agent worker-1 --actor operator \
  --limits '{"cpu_percent":{"warning":70,"critical":90},"memory_mb":{"warning":500,"critical":750}}'
python3 -m aegis --db ./state.db policy-evaluate --agent worker-1 --actor monitor \
  --sample '{"cpu_percent":92,"memory_mb":200}'
python3 -m aegis --db ./state.db policy-status --agent worker-1
# Only after investigating and mitigating the incident:
python3 -m aegis --db ./state.db policy-reset --agent worker-1 --actor operator --reason 'investigated'
```

This is a decision engine, **not a resource monitor or enforcement mechanism**.
The caller must collect trustworthy, fresh samples on a reliable schedule, act
on `throttle`, and respond to soft-kill signals. No watchdog detects absent or
stale evaluations; caller/API/DB errors must cause the external supervisor to
fail closed. Threshold configuration, agent IDs and actor labels are not
authenticated. An attacker with API/database access can change configuration,
reset state or provide false samples. Apply independent access controls and OS
resource limits, and do not rely on this feature as a containment boundary.
Unconfigured policies and malformed top-level input return errors, not decisions.

## Anchored audit verification

Save `verify-audit`'s `count` and `head` together to an independently protected,
trusted location. Supply both to verify that a later database still contains
that exact prefix, even if more events were appended:

```sh
python3 -m aegis --db ./state.db verify-audit --anchor-count COUNT --anchor-head HASH
```

This detects truncation below the anchored count and modifications to that
prefix. It cannot detect deletion/replacement of **unanchored** events or an
attacker who also controls the anchor. Anchoring, authorization, frequency and
secure transport are the operator's responsibility. A count of zero anchors
only the empty prefix. Verification is not run automatically on mutations.

## Consistent online backup

```sh
python3 -m aegis --db ./state.db backup --output ./backup.db
```

The backup command uses SQLite's online backup API so committed state, including
WAL content, is copied consistently while the source is live. It refuses to
overwrite an existing destination (including symlinks), creates the file with
mode 0600 where supported, runs SQLite's structural integrity check, and flushes
the file and, on POSIX, its parent directory. The returned audit count and head
reflect the backup's latest record; they are **not** an independently verified
anchor or proof that the audit chain is valid. Verify the copy against a trusted
external anchor separately. A backup is not encrypted and includes sensitive
checkpoint contents. It does not write a backup event to the audit log.

Use trusted, access-controlled local directories and protect backups separately.
A process crash or power failure can leave an incomplete destination; do not use
it until the command has succeeded and the backup has been verified. Clean up
failed partial files before retrying. The backup is not an atomic publication
protocol, and it does not restore the external agent, its environment, or any
external effects. Regularly test recovery and keep independent offline copies.
