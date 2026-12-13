# Roadmap

This document defines the phased development plan for Aegis Containment. All phases prioritize safety, auditability, and language-agnostic design.

## Phase 0: Foundation (v0.1.0)

**Goal**: Establish basic checkpointing primitives and soft-kill signaling.

**Deliverables**
- Minimal checkpoint-engine interface (snapshot creation, listing, basic restore)
- Soft-kill signal protocol (graceful interruption of agent steps)
- Initial audit-logger skeleton (structured event emission)
- Core design documents finalized and reviewed
- Language-agnostic interface definitions (no language-specific code required yet)

**Success Criteria**
- Checkpoint creation and restore can be demonstrated in a reference harness
- Soft-kill signals are reliably delivered and acknowledged
- All events appear in the audit log with timestamps and actor identity
- Documentation is complete and consistent across modules

**Estimated Timeline**: 6–8 weeks from project kickoff

---

## Phase 1: Containment (v0.2.0)

**Goal**: Introduce continuous sandbox monitoring and resource-aware throttling.

**Deliverables**
- Sandbox-monitor module with resource (CPU, memory, I/O, network) observation
- Policy engine for capability boundaries and anomaly thresholds
- Integration of soft-kill and progressive throttle signals from the monitor
- Graceful-degradation module (capability drop, rate limiting)
- Expanded audit events for monitor decisions

**Success Criteria**
- Monitor detects synthetic resource exhaustion and policy violations within defined latency
- Throttling and capability reduction activate before hard failure in controlled tests
- No false-positive hard kills under normal research workloads
- Threat-model coverage for resource exhaustion and basic sandbox escape attempts is documented

**Estimated Timeline**: 8–10 weeks after Phase 0

---

## Phase 2: Recovery (v0.3.0)

**Goal**: Achieve reliable atomic rollback and efficient state restoration.

**Deliverables**
- Write-ahead logging (WAL) for checkpoint consistency
- Atomic transition protocol (commit / abort semantics)
- Memory-mapped restoration path where platform support exists
- Integrity verification of restored state (checksums / hashes)
- Recovery playbooks and failure-injection test suite

**Success Criteria**
- Successful rollback to any prior consistent checkpoint under injected failures
- Recovery latency meets published overhead targets
- State integrity checks pass after every successful restore
- Chaos-engineering scenarios (process kill, partial write, concurrent access) are covered

**Estimated Timeline**: 8–12 weeks after Phase 1

---

## Phase 3: Integration (v1.0.0)

**Goal**: Production-ready integration surface, including Sayanox adapter and benchmarks.

**Deliverables**
- Official Sayanox language adapter
- Reference adapters for at least two additional runtimes (to be selected)
- Production performance and overhead benchmarks
- Full threat-model validation against 2026 incident patterns
- Security review and public disclosure of residual risks
- Stable API surface and versioning policy

**Success Criteria**
- End-to-end containment + recovery demonstrated with Sayanox and at least one other runtime
- Overhead targets met under realistic agent workloads
- Independent review of SAFETY.md and THREAT_MODEL.md completed
- Project is ready for broader research and defensive adoption

**Estimated Timeline**: 10–14 weeks after Phase 2

---

## Cross-Cutting Principles

- Documentation and design reviews precede implementation in every phase.
- Property-based and chaos testing are required before phase completion.
- All changes that touch containment or recovery paths undergo security-sensitive review.
- Residual risks are documented publicly rather than hidden.

Future phases beyond v1.0.0 will be defined after community feedback and real-world evaluation results.
