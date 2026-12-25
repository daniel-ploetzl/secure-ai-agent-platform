# Secure AI Agent Platform

An always available AI assistant platform, built so that **a manipulated agent cannot do harm**. The agent reasons and proposes. Deterministic code outside the agent owns authority, approvals and audit.

This repository holds the architecture, the security design, measurements and a small runnable extract of the policy code.

> **Security principle:** zero trust toward the agent. Nothing that must hold when the agent is manipulated runs inside the agent process. Every other component gets least privilege and least agency, and no network path is trusted by default.

## 📚 Contents

| Topic | Document |
|---|---|
| Components and request paths | [docs/Architecture.md](docs/Architecture.md) |
| Threats, controls and design level limitations | [docs/Security.md](docs/Security.md) |
| Architecture decision records | [docs/Decisions.md](docs/Decisions.md) |
| Latency measurements | [docs/Measurements.md](docs/Measurements.md) |
| Policy decision point, tool call checks and the worker wakeup (code) | [src/gate](src/gate), [rules/actions.example.json](rules/actions.example.json) |

## 🧱 Architecture in one picture

```mermaid
flowchart TD
  CH[Channels: chat, terminal, scripts] --> C[Controller: jobs, approvals, audit]
  SES[Agent session: ephemeral container, no network] -->|one socket| BR[Broker: policy enforcement point]
  BR --> PDP[Action rules: risk classes, root owned]
  BR -->|inference, pinned host and model| M[Model API]
  BR -->|allowed actions become jobs| C
  C -->|approval request| CH
```

Four roles, kept apart on purpose:

| Role | Question it answers | Holds authority |
|---|---|---|
| Agent session | What should be done to answer this? | None |
| Broker | May this request leave the sandbox, in this form, within budget? | Network and credentials |
| Action rules | Is this action allowed now, automatically or only with approval? | Policy |
| Controller | Which jobs exist, in which state, who approved them? | State and audit |

## 🔐 Design decisions

1. **Sessions are disposable.** One rootless container per question or terminal session. No network, read only root, no capabilities, resource limits. State lives outside.
2. **Rootless by choice.** The container runtime runs as an unprivileged user, not as root. A container escape then lands in that user's namespace, not root on the host: no root owned daemon socket to reach, no privileged process to inherit from. The trade off is accepted knowingly: rootless containers still share the host kernel and an AppArmor profile does not apply to them yet (tracked as a limitation below), so this narrows the blast radius of an escape, it does not remove the shared kernel as an attack surface.
3. **One socket out.** The session talks to a broker. The broker pins the model and the provider host, rebuilds every tool call from known fields and enforces a daily budget.
4. **Risk classes, not trust.** Actions are R0 (read), R1 (reversible, pre approved), R2 (needs owner approval per job), R3 (never from a session). An unlisted action is denied.
5. **Fail closed.** A missing, writable or malformed rule file denies every action.
6. **No approval path for the agent.** The approval operation has no network or socket route. It exists only on the host console.
7. **An approval is bound to what was approved.** It carries the request's digest and a fifteen minute expiry, checked again when the job runs. Grants for known work are bounded, console-only and use the same single writer.
8. **Every session is identified.** A launcher-issued token on a read-only mount selects a profile that bounds the session's tools and risk classes.
9. **The host checks the model's answer, not only what it was offered.** A tool call outside the profile ends the turn at the broker, before the agent holds it.
10. **Offered only what it may do.** The tool the model sees is built per session from the rule file, so it is never offered a kind it would be refused. The rule file is the only list of kinds; everything between a session and the controller checks only a kind's shape.
11. **Event driven, not polled.** A queued job wakes the worker through a hint file a path unit watches. The hint authorises nothing; the queue decides and a minute timer is the backstop.
12. **Published guidance.** The structure follows the Agents Rule of Two (never combine untrusted input, sensitive data and external action in one component), information flow control and CaMeL style separation of planning from untrusted data.

## ▶️ Run the tests

```bash
python3 tests/test_gate.py
```

No dependencies beyond the Python standard library. The tests cover the rule file loader (shape, size, symlink and ownership refusal), session profiles, the decision function with and without a profile, the kinds each profile is offered, screening of the model's answer, strict tool call rebuilding, the tolerant history cleaner, and the worker wakeup: draining, both bounds, the lost wakeup race and a failing run.

## 📁 Source code

| File | Purpose |
|---|---|
| `src/gate/policy.py` | Rule file loader, session profiles, decision function and the kinds a profile is offered |
| `src/gate/toolcalls.py` | One tool predicate, screening of the model's answer, strict rebuild and tolerant cleaning of tool calls |
| `src/gate/wake.py` | Draining the job queue on a wakeup hint without losing a wakeup |
| `rules/actions.example.json` | Example rule file with all four risk classes and two session profiles |
| `tests/test_gate.py` | Unit tests |

## 🔗 Related work

[AI Agent Security Lab](https://github.com/daniel-ploetzl/ai-agent-security-lab): a C gateway with tests, built to study the same problem from the systems side.

## ⚠️ Scope

Design level limitations are listed in [docs/Security.md](docs/Security.md). Figures in [docs/Measurements.md](docs/Measurements.md) are from this deployment and not a benchmark.
