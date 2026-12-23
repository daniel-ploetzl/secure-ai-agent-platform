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

## ADR-008 Move a contested precondition, do not wait for it (accepted, revised)

**Context.** A session reaches the broker through a bind-mounted socket. The socket file sat in the login session's temporary filesystem, which the service manager mounts about two seconds after the socket unit binds at boot. The mount lands on top of the file, which then does not exist for the rest of that boot. Three ways of ordering around this were tried and each was disproved by a test rather than by reasoning: a mount requirement the service manager computes before the mount exists, a hard dependency on a unit that does not exist yet at that point in boot, and a bounded wait in the client.

**Decision.** The socket moved to a persistent filesystem, where there is no mount to race and nothing to order, wait for or repair. Plain `/run` was not an option: the rootless container daemon runs with `--copy-up=/run` and cannot use a file created there afterwards as a bind source. The client's bounded wait stays, with its purpose corrected: it is a diagnostic that names the missing path in one line, not a fix.

**Cost.** A socket file that outlives a crash rather than vanishing with the temporary filesystem, so stale-file handling is now something to verify rather than assume.

**Why this is recorded as a revision.** The earlier version of this record decided the opposite, that the client should wait for the precondition, and called it confirmed. The confirmation was wrong: it read "active" from units that were sitting inside their own wait loop, where a waiting process looks healthy, and the restart counter was never checked. Both pre-started services had been crash-looping for fourteen hours behind that healthy status. The waiting could not have worked, because a buried file never appears. Two lessons are kept deliberately: a precondition owned by something outside your own configuration is moved out of its reach rather than waited for, and evidence that a service recovered names its restart counter at two points in time, because a unit that is waiting reports itself as running.

## ADR-009 One place where permissions are set (accepted)

**Context.** The same policy was stated in three places: the root-owned rule file that the architecture names as the decision point, an allowlist inside the enforcement component, and a third copy inside the controller, which also carried its own hardcoded condition deciding which action needed approval. A class changed in the rule file would therefore not have changed what the controller did, and the only thing that would have noticed was a test whose purpose was to assert that the duplicate statements still agreed. The duplication was being enforced rather than removed, and adding one action cost edits in three files plus a test.

**Decision.** One shared module, installed root-owned, holds the rule file's location, its validation and the mapping from risk class to behaviour. Both the enforcement component and the controller import it. The controller derives its allowed actions from the file and the starting state from the class alone. The enforcement component keeps only a shape check, bounded in length and character set, so a request value cannot widen the action name it is interpolated into; the file decides whether the action exists. A missing or defective rule file denies everything in both components.

**Cost.** One more installed file, which both components depend on: a component deployed without it denies every action, so the deploy phases install it and the verification step checks it is present, correctly owned and identical to the source. In exchange, adding or reclassifying an action is one entry in one file, and the test that asserted the copies agreed becomes a test that one file drives both components, written against an action that appears in no source file at all.
