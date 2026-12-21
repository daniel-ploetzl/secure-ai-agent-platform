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
| Controller | Job queue, approvals, audit, system of record | No network, one local socket, peer credential check, bounded queue and message sizes |
| Broker | Policy enforcement point between session and model | Pinned provider host and model, single tool offered, rebuilt tool calls, daily call budget, one process per connection under a CPU cap |
| Action rules | Policy decision point | Root owned file, risk classes R0 to R3, fail closed |
| Session | Agent harness running the framework | Container per session, no network, read only root, capabilities dropped, PID and memory limits |
| Channel adapters | Chat and terminal front ends | Pinned devices, loopback only, size limits |

## 🔁 Request paths

**Chat question.** A pre started session waits for one question file, is claimed by an atomic rename and answers once. If no spare exists, a fresh session starts. Every session answers one question and is replaced.

**Terminal session.** The line editor runs on the user's machine and sends one JSON line per question over SSH. The session on the server keeps the conversation in memory only. The server removes control characters from replies, the client removes them again.

**Action.** The model may request an action through the single offered tool. The broker maps it to a name such as `jobs.submit.<kind>`, checks it against the rule file, and forwards it to the controller. Class R2 actions wait in `awaiting_approval` until the owner decides on the host console.

## 🧪 Tolerant inside, strict at the boundary

The agent framework may keep tool calls the model invented. The session proxy removes calls to tools that were not offered, and their results, before forwarding. The broker stays strict and refuses any history that names an unknown tool. The tolerant stage removes the cause of retries. The strict stage keeps the guarantee. See `src/gate/toolcalls.py`.

## 🗺️ Planned extension (designed, not built)

Fetchers with network and no model, a quarantined model that extracts fields from untrusted text, knowledge repositories as the only shared state, and tiered workers for code tasks. The security design is in [Decisions.md](Decisions.md).
