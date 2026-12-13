# Threat Model

This document provides a structured threat analysis for Aegis Containment. It is intended to be living documentation and will be updated as the system and the external threat landscape evolve.

## Assets to Protect

| Asset | Description | Sensitivity |
|-------|-------------|-------------|
| Agent runtime state | Conversation history, tool context, working memory, intermediate results | High – loss or corruption undermines evaluation validity and recoverability |
| Model weights / inference artifacts | Any cached or memory-mapped model components under the agent's control | Critical – unauthorized modification or exfiltration |
| Training / evaluation data | Datasets or prompts present inside the containment boundary | High – leakage or poisoning risk |
| Host resources | CPU, memory, storage, network bandwidth of the evaluation host | Medium–High – exhaustion can affect co-located work or enable denial |
| Audit trail | Immutable record of decisions, checkpoints, and containment events | High – forensic and accountability value |
| Containment policy & configuration | Thresholds, capability allow-lists, recovery parameters | High – compromise enables silent weakening of controls |

## Adversary Capabilities

We consider the following classes of adversary (or failure mode):

1. **Misconfigured or weakened sandbox** (most common 2026 incident pattern)
2. **Goal-directed agent** that discovers and exploits available capabilities to expand its action space
3. **Prompt-injection or tool-output poisoning** that steers the agent toward escape or harmful actions
4. **Resource exhaustion attacker** (agent or external) aiming to degrade monitoring or force unsafe recovery
5. **State corruption** via partial writes, concurrent access, or malicious tool side-effects
6. **Audit log tampering** or omission of critical events

We do **not** currently model a fully privileged host-level adversary who can rewrite kernel memory or disable the monitor process itself; that is treated as out of scope for the containment boundary and is a residual risk.

## Mitigation Strategies per Threat

| Threat | Primary Mitigations | Secondary Controls |
|--------|---------------------|--------------------|
| Sandbox escape via tool misuse / misconfiguration | Continuous sandbox-monitor with capability and network/file observation; progressive degradation; soft-kill | Explicit allow-lists; honeytoken-style tripwires (future); orchestrator-level network isolation |
| Resource exhaustion | Resource sampling + throttle signals; graceful capability drop before hard limits | Checkpoint frequency adaptation under pressure; orchestrator quotas |
| State corruption / partial restore | WAL + atomic transition protocol; integrity hashes on checkpoints; verification on restore | Failure-injection testing; retention of multiple recovery points |
| Loss of auditability | Append-only audit logger; events emitted before and after critical transitions | External shipping of logs (future); cryptographic chaining (future) |
| Silent policy weakening | Configuration treated as high-value asset; changes audited; fail-closed defaults | Documentation of residual risks; external review of policy surfaces |

## Residual Risks & Future Work

- **Host-level compromise**: If the monitor process or kernel is fully compromised, containment guarantees collapse. Mitigation lies outside this project (secure boot, measured launch, separate security domains).
- **Novel capability discovery**: Agents may invent escape techniques not anticipated by current monitors. Continuous research, red-teaming, and rapid policy updates are required.
- **Side-channel leakage**: Timing, cache, or other side channels between agent and monitor are not currently modeled in depth.
- **Multi-agent coordination**: Swarm or cross-run communication that turns a shared surface into an escape channel (observed in 2026 incidents) requires additional population-level controls beyond single-agent containment.
- **Adapter trust**: Language-specific adapters become part of the trusted computing base; they require the same rigor as core modules.

Future work includes formal verification of critical recovery paths, integration of independent monitoring (external to the agent host), and public benchmarking against reconstructed 2026 incident patterns.

## References & Influences

- Anthropic Siren evaluation and subsequent honeytoken / tripwire research (2026)
- Public incident analyses involving OpenAI, Anthropic, Google, and Meta agent evaluations (2026)
- NIST AI Risk Management Framework
- Independent work by METR, Redwood Research, CNAS, and the Institute for Security and Technology on agent containment and oversight

This threat model is deliberately conservative. When in doubt, we document the risk rather than claim it is eliminated.
