# Architecture

This document describes the intended technical design of Aegis Containment at a systems level. The initial implementation is narrower; see [IMPLEMENTATION.md](IMPLEMENTATION.md) for its actual guarantees and limitations.

## System Component Diagram

```text
                    +-------------------------------------+
                    |         External Orchestrator       |
                    |   (evaluation harness / scheduler)  |
                    +------------------+------------------+
                                       |
                                       v
+------------------+     +-----------------------------+     +------------------+
|  Agent Runtime   |<--->|     Containment Boundary    |<--->|  Host Resources  |
|  (opaque to      |     |  +-----------------------+  |     |  (CPU/Mem/Net)   |
|   Aegis)         |     |  |   Sandbox Monitor     |  |     +------------------+
+------------------+     |  +-----------------------+  |
                         |            |                |
                         |            v                |
                         |  +-----------------------+  |
                         |  | Checkpoint Engine     |  |
                         |  | (snapshots + WAL)     |  |
                         |  +-----------------------+  |
                         |            |                |
                         |            v                |
                         |  +-----------------------+  |
                         |  | Graceful Degradation  |  |
                         |  | + State Recovery      |  |
                         |  +-----------------------+  |
                         |            |                |
                         |            v                |
                         |  +-----------------------+  |
                         |  |    Audit Logger       |  |
                         |  +-----------------------+  |
                         +-----------------------------+
```

## Data Flow

### Normal Operation
1. Agent Runtime executes within the Containment Boundary.
2. Sandbox Monitor continuously samples resource and policy signals.
3. Checkpoint Engine periodically (or on significant events) creates incremental snapshots and appends to the WAL.
4. Audit Logger records checkpoint creation, resource observations, and policy evaluations.
5. Orchestrator may request explicit checkpoints or soft-kill signals.

### Containment Breach / Threshold Approach
1. Sandbox Monitor detects anomaly (resource exhaustion, unauthorized capability use, policy violation, or external signal).
2. Monitor emits progressive signals: first throttle / capability reduction, then soft-kill if unresolved.
3. Graceful Degradation module applies the least disruptive mitigation that restores safety margins.
4. If recovery is required, State Recovery selects the latest consistent checkpoint and performs atomic restore.
5. All decisions and outcomes are written to the Audit Logger before and after the transition.
6. Orchestrator is notified of the containment event and final recovered state.

## State Checkpointing Strategy

- **Incremental Snapshots**: Only changed portions of agent state (conversation history, tool context, memory pages) are captured after the initial full snapshot.
- **Write-Ahead Log (WAL)**: All mutations that affect recoverable state are first recorded in an append-only log. Checkpoints become durable only after the corresponding WAL records are flushed.
- **Atomic Transitions**: Restore operations are designed so that either the previous consistent state or the new recovered state is visible; partial restores are never left in place.
- **Versioning & Retention**: Checkpoints carry monotonic version numbers and optional semantic labels. Retention policy is configurable by the orchestrator.

## Fail-Safe Degradation Mechanism

Degradation is progressive and preference-ordered:
1. Rate limiting of tool calls and model invocations
2. Temporary revocation of high-risk capabilities (network, file write, code execution)
3. Context truncation or isolation of suspect sub-agents
4. Soft-kill of the current step with forced checkpoint
5. Hard termination only as last resort, followed by recovery from last good checkpoint

The system prefers continued (restricted) operation over abrupt failure whenever safety can still be maintained.

## Threat Model Overview

Primary threats addressed:
- Accidental or intentional sandbox escape via tool misuse or misconfiguration
- Resource exhaustion leading to denial of service or host instability
- Corruption or partial loss of agent state during long-running evaluations
- Lack of forensic visibility after an incident

See [THREAT_MODEL.md](THREAT_MODEL.md) for the structured analysis.

## Performance Considerations & Overhead Targets

- Checkpoint creation overhead: target < 5% of average agent step latency under normal research workloads
- Continuous monitoring overhead: target < 3% CPU and negligible memory relative to the agent process
- Recovery time: target sub-second for recent incremental checkpoints; bounded by state size for full restores
- Audit logging must not become a bottleneck; asynchronous, batched emission is preferred

Exact numbers will be validated with public benchmarks in Phase 3.

## Design Principles

1. Language-agnostic interfaces first; adapters second.
2. Fail closed on uncertainty regarding containment status.
3. Prefer observable, recoverable degradation over silent success or abrupt crash.
4. Every security-relevant decision must be auditable.
5. Residual risks are documented rather than optimized away in silence.
