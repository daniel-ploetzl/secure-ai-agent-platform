# Architecture decisions

Each record states context, decision and the cost accepted.

## ADR-001 Controller owns authority

**Context.** An agent can be manipulated by any text it reads.

**Decision.** Jobs, approvals and audit live in a deterministic controller with no network. The agent can only propose.

**Cost.** Every capability needs a controller operation and a rule. Slower to extend.

## ADR-002 Broker as the only exit

**Context.** Sessions need a model. Giving them network access gives them everything reachable.

**Decision.** Sessions have no network. One socket leads to a broker that pins the provider and model, rebuilds tool calls and meters usage.

**Cost.** One more process per connection and a CPU cap to keep it from starving the host.

## ADR-003 Execution tiers and sensitivity routing (proposed)

**Context.** Two data classes: sensitive and non-sensitive.

**Status.** On hold (tbd).

## ADR-004 Fetch, reason and act separation (proposed)

**Context.** Fetchers have network and no model. Reasoning sessions have a model and no network. Actors hold scoped write rights and act only after an approval bound to a job ID.

**Status.** On hold (tbd).

## ADR-005 Prompt injection hardening (accepted)

**Context.** Planned features read untrusted text: feeds, documents, repositories.

**Decision.**
1. Session profiles with the minimum tools.
2. Risk classes R0 to R3 in a root owned rule file, enforced by the broker.
3. Taint tracking: data from untrusted sources cannot trigger R2 or higher actions without approval.
4. Egress proxy with a domain allowlist and logging.
5. A quarantined model that only extracts fields from untrusted text, never calls tools.

**Cost.** Several components before the first network capable feature. Accepted because the order of work is security first.

## ADR-006 Persistent memory (accepted)

**Context.** Sessions are stateless, but the assistant needs memory.

**Decision.** Memory is a Git repository of Markdown on an encrypted volume. Sessions read it, and writes go through a reviewable diff.

**Cost.** Memory quality depends on review effort.

## ADR-007 Worker orchestration (proposed)

**Context.** Coding agents on a separate machine need isolation from the control plane.

**Decision.** Tiered workers on a dedicated virtual machine, scoped repository credentials, branch only rights, owner merges.

**Cost.** A second machine to operate. Not accepted until the first worker is assessed with the catalogue in the private repository.

## ADR-008 Boundary retry over orchestration ordering (accepted)

**Context.** A session reaches the broker through a bind-mounted socket. The host path is only guaranteed to exist once the service manager has finished its own startup sequence, which is not always as deterministic as its configuration implies: an ordering or dependency declaration between two units can fail to compose the way it reads, especially across an unplanned restart.

**Decision.** The session itself waits, bounded, for the socket to exist before using it, instead of asking the orchestrator to guarantee the ordering. This is independent of *why* the precondition was briefly unmet, so it holds regardless of which startup-ordering assumption turns out to be wrong on a given boot.

**Cost.** A short bounded wait on session start, and a clear, logged failure if that bound is exceeded, in exchange for not depending on orchestration guarantees that can silently fail to hold.
