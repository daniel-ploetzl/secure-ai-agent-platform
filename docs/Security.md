# Security design

## 🎯 Assets and threats

| Threat | Path | Main defences |
|---|---|---|
| Prompt injection | Documents, feeds, repository files, chat text | Sessions have no network and one tool. The broker allows one tool name. Only the controller approves |
| Stolen device or token | Phone, laptop, shell history | Network ACL, bearer token, rate limit, audit log |
| Container escape | Agent session, worker | Rootless container runtime, no capabilities, no network, resource limits. A shared kernel remains, see the rootless rationale in Architecture |
| Credential leak | Repository, logs, prompts | Credentials injected by the service manager, readable by the broker only. Secret scanning in CI |
| Malicious inter agent message | One agent's output feeding another | All agent output is untrusted input |
| Provider exposure | Prompt content sent to the model API | Pinned EU endpoint. Sensitive material to a local model (planned) |

## 🛡️ Implemented controls

| Control | Mechanism |
|---|---|
| Approval has no remote path | The controller accepts submit, status and list only. The approval operation is unreachable from every network and socket entry point |
| Peer authentication | Controller socket compares the peer user id |
| No network for the controller | Service manager denies all address families except Unix sockets |
| Strict validation | Exact key sets, types and size limits on every message |
| Pinned model and host | Broker rejects any other value |
| Rebuilt tool calls | Calls rebuilt from id, name and JSON object arguments. Everything else dropped |
| Action rules | Root owned file, unlisted and R3 denied, defective file denies all |
| Egress control | Firewall allows the agent user to reach the provider addresses on one port only |
| Credential handling | Encrypted service credential, deploy script verifies ownership and mode |
| Session isolation | Pinned image digest, no network, read only root, capabilities dropped, PID, CPU and memory limits |
| Terminal output hygiene | Control characters removed on both sides, timing figures validated, anything else ends the session |
| Orphan cleanup | A cancel file ends a spare session within half a second |

## 🧭 Evidence discipline

A control is only called working when a committed evidence directory shows it, with a checksum file. Each control is tagged as visible in source, covered by a test, shown in a log, or claimed without evidence. This register is what a reviewer should read first.

## ⚠️ Known limitations (design level)

1. Sessions share a kernel with the host, rootless or not. A hardware backed microVM would isolate each session's kernel, and was the first choice evaluated. It is not available on this VPS, which is itself a KVM guest with no `/dev/kvm`.
2. No AppArmor profile applies to a rootless session today. The common distribution profiles assume a root daemon.
3. The egress allowlist is address based. Hostname aware filtering is planned.
4. Root on the host can read the provider credential.
5. One shared user identity runs several services. Separation is planned.
6. Time boxed grants for R2 actions are designed and not built.
7. A session's own startup ordering, where it depends on the service manager, had been assumed rather than verified. ADR-008 removes one such case by moving the precondition out of the service manager's reach. It also records why the first attempt at that, having the session wait, was reported as working when it was not: a waiting unit reports itself as running, so a claim that a service recovered now has to name its restart counter at two points in time.
