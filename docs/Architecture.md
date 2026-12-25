# Architecture

## 🎯 Purpose

A private assistant that keeps working while the owner's devices are off, with the guarantee that no agent can raise its own privileges, change production services or approve its own requests.

## 🧭 Principles

1. The agent framework is an interface and never a security authority.
2. Sessions are ephemeral and stateless. State lives outside them.
3. Fetch, reason and act are separate components with separate privileges.
4. A new capability enters at the lowest autonomy level and is promoted only with evidence.

## 🧩 Components

| Component | Responsibility | Notable constraints |
|---|---|---|
| Controller | Job queue, approvals, grants, audit, system of record | No network, one local socket, peer credential check, bounded queue and message sizes, approvals bound to the request digest with an expiry, audit kept apart from job retention, worker woken when a job is queued with a minute timer as backstop |
| Broker | Policy enforcement point between session and model | Pinned provider host and model, session identified by token, tools bounded by the session's profile in both directions, rebuilt tool calls, daily call budget, one process per connection under a CPU cap |
| Action rules | Policy decision point | Root owned file, risk classes R0 to R3 and session profiles, fail closed, one shared loader for every component |
| Session | Agent harness running the framework | Rootless container per session, no network, read only root, capabilities dropped, PID and memory limits |
| Channel adapters | Chat and terminal front ends | Pinned devices, loopback only, size limits |

## 🔁 Request paths

**Chat question.** A pre started session waits for one question file, is claimed by an atomic rename and answers once. If no spare exists, a fresh session starts. Every session answers one question and is replaced.

**Terminal session.** The line editor runs on the user's machine and sends one JSON line per question over SSH. The session on the server keeps the conversation in memory only. The server removes control characters from replies, the client removes them again.

**Session identity.** The launcher writes a record naming the session's profile on the host and mounts it read-only into the container. Every request carries the token from it, and the broker resolves the profile from the host side record. The session cannot name its own profile.

**Action.** The model may request an action through the single offered tool, which lists only the kinds the session's profile may submit. The broker maps it to a name such as `jobs.submit.<kind>`, checks it against the rule file, and forwards it to the controller. A queued job wakes the worker at once; it reads the host's health report and returns only the fields of its kind. Class R2 actions wait in `awaiting_approval` until the owner decides on the host console.

## 🧪 Tolerant inside, strict at the boundary

The agent framework may keep tool calls the model invented. The session proxy removes calls to tools that were not offered, and their results, before forwarding. The broker stays strict and refuses any history that names an unknown tool. The tolerant stage removes the cause of retries. The strict stage keeps the guarantee.

That arrangement had a gap that a test exposed: the model's own answer was not checked, so an invented call reached the agent first and was only removed afterwards, and the request rebuilt from that history was still rejected by the provider, retried by the agent for five minutes. The broker now screens the answer as well and ends such a turn itself, so the agent never holds a call to a tool outside its profile. One predicate decides tool use at all three points. See `src/gate/toolcalls.py`.

## 🧱 Why a rootless container runtime, not a microVM

The strongest isolation for an untrusted workload is a hardware backed virtual machine: a microVM (Firecracker, microsandbox) or a gVisor sandbox running in its own KVM guest. Each session would then get its own kernel, so a kernel exploit in one session would not reach another session or the host. That was the first choice evaluated, not rootless containers.

It was not available here. The VPS that runs the broker and the sessions is itself a KVM guest with no `/dev/kvm`, so it cannot host nested virtual machines: a hypervisor needs hardware virtualisation extensions that a guest does not expose to what runs inside it. Common budget VPS providers, this one included, do not pass that through. The one machine in this setup with real KVM capability is a separate, dedicated server that sessions do not run on.

Rootless containers are the next best isolation available without nested virtualisation, not the first choice on security grounds alone. Moving a session onto hardware with real `/dev/kvm` and a microVM runtime remains open work, costed against running a second machine continuously for it.

Two properties of a container runtime matter for this design: whether the daemon that creates containers runs as root, and whether a process inside a container can reach that daemon.

A conventional setup runs the container daemon as root with a root owned socket. A session that escapes its container, or a bug in the daemon's handling of a malicious image, can then reach a root owned process. A rootless runtime moves the daemon itself into an unprivileged user's namespace, with no root daemon and no root owned socket anywhere in the path from an agent session to the host.

This is a narrowing of the blast radius of a container escape, not a removal of the shared kernel as an attack surface: the kernel itself is still shared between every session and the host, so a kernel vulnerability is not stopped by running rootless. It is why the controller, the broker and the credential never run inside a session: the design assumes a session can be escaped and asks what an attacker gains from that, rather than assuming the container holds.

The open gap is recorded rather than hidden: a session shows no AppArmor profile in effect, because the common distribution profiles assume a root daemon. Stronger isolation (gVisor, a custom seccomp profile, an AppArmor profile written for rootless containers) is evaluated, not deployed.

## 🗺️ Planned extension (designed, not built)

Fetchers with network and no model, a quarantined model that extracts fields from untrusted text, knowledge repositories as the only shared state, and tiered workers for code tasks. The security design is in [Decisions.md](Decisions.md).
