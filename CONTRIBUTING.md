# Contributing to Aegis Containment

Thank you for your interest in improving AI containment research infrastructure.

## Security-Sensitive Review Process

Any change that touches:
- Checkpoint creation, storage, or restoration
- Sandbox monitoring logic or thresholds
- Degradation or recovery decision paths
- Audit logging integrity
- Interface contracts used by adapters

must undergo **security-sensitive review** in addition to ordinary code review.

Reviewers will specifically examine:
- Whether the change preserves fail-closed behavior
- Whether new residual risks are introduced or existing ones expanded
- Completeness of audit trail for the new path
- Clarity of documentation of assumptions and limitations

Trivial documentation or non-security test fixes may proceed under normal review.

## Documentation-First Contribution Policy

Because this project begins as a planning and architecture effort:

1. Significant design changes must be proposed and discussed in documentation (ARCHITECTURE.md, THREAT_MODEL.md, or a design note) **before** implementation begins.
2. Pull requests that introduce new modules or alter core contracts without corresponding documentation updates will be returned for revision.
3. The goal is that a competent outsider can understand the intended safety properties from the documentation alone.

## Testing Requirements

Before a phase or major feature is considered complete:

- **Property-based testing** of core invariants (checkpoint consistency, atomicity of restore, monotonicity of audit events, etc.).
- **Chaos / failure-injection testing** for recovery paths (process termination mid-checkpoint, partial writes, concurrent access, resource pressure).
- Unit and integration tests for all public interfaces.
- Explicit tests that demonstrate graceful degradation activates before hard failure under controlled overload.

Test coverage expectations will be refined as the implementation matures. High-risk paths require higher scrutiny.

## Code of Conduct

We follow a standard open-source Code of Conduct focused on respectful, constructive collaboration. Harassment, personal attacks, or bad-faith contributions will not be tolerated. A formal CODE_OF_CONDUCT.md will be added with the first implementation release; until then, the spirit of the Contributor Covenant applies.

## How to Propose Changes

1. Open an issue describing the problem or improvement and the proposed approach.
2. For design-level work, submit a short design note or update to the relevant Markdown file first.
3. Once design agreement is reached, implement and open a pull request against `main`.
4. Ensure the PR description references the relevant issue and any security or safety considerations.

## Questions

Safety-related questions or concerns about dual-use risk may be raised privately with the maintainers. Ordinary technical questions are welcome in public issues and discussions.

We value careful, safety-conscious contributions over volume.
