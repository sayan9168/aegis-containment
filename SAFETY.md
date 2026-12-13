# Safety & Responsible Use Policy

## Explicit Defensive-Use-Only Disclaimer

Aegis Containment is designed and released solely for **defensive research**, **safety evaluation**, **responsible agent development**, and **educational purposes** related to AI containment and fail-safe systems.

It is **not** intended, and must not be used, to:
- Develop, test, or improve systems whose primary purpose is to evade legitimate containment or monitoring
- Facilitate unauthorized access, data exfiltration, or harmful actions by AI agents
- Circumvent security controls of third-party systems
- Conduct offensive security research without explicit authorization and appropriate legal/ethical review

By using, contributing to, or distributing this project, you agree to these restrictions.

## Prohibited Use Cases

The following are strictly prohibited:
1. Building or refining agent capabilities specifically aimed at sandbox escape or policy bypass
2. Using the framework to hide agent actions from legitimate oversight or audit
3. Deployment in production systems where containment failure could cause physical, financial, or severe informational harm without additional independent safety review
4. Any use that violates applicable local, national, or international law
5. Training or fine-tuning models on data obtained through containment breaches facilitated by this software

## Vulnerability Disclosure Process

We follow a coordinated disclosure model:

1. Report potential security issues privately to the maintainers (preferred contact method will be published with the first implementation release).
2. Allow reasonable time for assessment and mitigation before public disclosure.
3. Critical containment or recovery flaws will be treated with highest priority.
4. We commit to acknowledging valid reports and, where appropriate, publicly crediting researchers who follow responsible disclosure.

Do not open public GitHub issues for unpatched security vulnerabilities that could enable real-world harm.

## Ethical Guidelines for Contributors

- Prioritize safety and clarity over novelty or performance when the two conflict.
- Document assumptions, residual risks, and known limitations in every significant change.
- Never introduce features whose primary value is enabling evasion of the very controls this project aims to strengthen.
- Respect the dual-use nature of containment research: design for the defender.
- Engage constructively with external safety researchers and incident analyses.

## Compliance Notes

This project aims to align with relevant portions of:
- **NIST AI Risk Management Framework (AI RMF)**: particularly the functions of Map, Measure, Manage, and Govern as they apply to agentic systems and runtime controls.
- **EU AI Act** (where applicable): support for risk management, logging, and human oversight requirements for high-risk AI systems. This project itself is research infrastructure, not a high-risk AI system.

Users deploying agents in regulated environments remain solely responsible for their own compliance obligations. Aegis Containment provides technical mechanisms; it does not constitute legal or regulatory advice.

## Ongoing Commitment

Safety documentation will be updated as the threat landscape and research consensus evolve. Major changes to this policy will be announced in release notes and require explicit review.
