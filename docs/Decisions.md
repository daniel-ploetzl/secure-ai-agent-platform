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

## ADR-010 An approval is bound to what was approved, and expires (accepted)

**Context.** An approval was a state change on a job row. Nothing recorded what had been approved, so a row edited after approval would still run, and an approval given today stayed valid forever.

**Decision.** Every job records the canonical text of its request and that text's digest at submission. An approval binds the digest and an expiry of fifteen minutes. At execution the worker checks the class from the rule file, that the stored request still matches its digest, and for an approval-class job that a matching, unexpired approval exists. The integrity check applies to every class, not only to approval-class jobs: an edit that changed an approval-class job into an automatic one would otherwise have removed the approval requirement altogether.

**Cost.** Requests submitted before this change carry no digest and cannot be approved, only denied and resubmitted. A denial therefore has to stay possible on such a row, which it does.

## ADR-011 The audit outlives the rows it describes (accepted)

**Context.** Retention deletes finished jobs to keep the queue bounded. Approvals, denials and refusals were visible only on those rows, so the record of who decided what disappeared with them, and the approving actor was not recorded at all.

**Decision.** A separate, bounded audit table records every decision, every refused decision and every job the worker would not run, with the acting user and, when the console was reached through `sudo`, the invoking user as well. Retention never touches it. A refused decision is recorded too, because who tried matters as much as who approved.

**Cost.** One more table with its own bound. An audit write that fails is reported but does not undo the decision it describes.

## ADR-012 A grant is an automatic approver, not a bypass (accepted)

**Context.** Every approval-class action needed the owner at a prompt, one job at a time. During a known piece of work that is friction without a safety gain.

**Decision.** The owner can create a grant on the console: one action, a number of uses and a lifetime, all bounded. A job admitted by a grant receives an approval through the same single writer as a manual one, so the worker needs no special case and the approval's expiry never outlives the grant. Automatic classes and the console-only class cannot be granted, and no socket operation creates, lists or revokes a grant.

**Cost.** Two paths now lead to an approval, manual and granted. They were first built as two writers of the same fields with a test asserting that they agreed; that was a design flaw and was collapsed into one function that is the only code writing those fields, with a test that fails if a second one appears.

## ADR-013 A session is identified by a token it is handed, and bounded by a profile (accepted)

**Context.** A session had no identity. Every session had the same permissions, compiled into the enforcement component, so changing what a session may do meant changing code. Three things the injection hardening record asks for are per session and had nowhere to live: a taint label, a call budget and a token budget.

**Decision.** Profiles live in the same rule file as the actions and name the tools a session may be offered and the classes it may trigger. The launcher names the profile and writes a record on the host; the session is handed an opaque token on a read-only mount and presents nothing else, so it cannot widen its own permissions by what it sends. A request without a valid token is refused, and a launcher that cannot record an identity does not start a session. The record directory was added to the launchers' writable paths rather than relaxing the enforcement component's view of the filesystem, which is the least trusted of the components involved.

**Cost.** The token was optional for one deploy, because the enforcement component rejected unexpected keys and neither side could go live first; that transition was closed once both were. The client checks its own session with one cheap call before the agent starts, because the agent framework retries any endpoint failure as transient, and an unusable session would otherwise cost minutes of retries instead of one error.

## ADR-014 The host enforces the tool allowlist on what the model emits (accepted)

**Context.** Tool names were checked on what is offered to the model and on calls in the history, not on the model's answer. In an adversarial test a model offered one tool called a shell tool. Nothing ran, because the agent framework had no such tool registered, but that registry was the only control and it sits inside the least trusted component. In an earlier run the same kind of invented call, removed from the history by the tolerant stage, still ended in five minutes of retries.

**Decision.** One predicate decides tool use wherever a tool name appears: offered, in the history, and in the model's answer. An answer naming a tool outside the session's profile is replaced by a finished assistant turn from the broker that says what was asked for and that nothing was run, and the event is logged. A finished turn rather than an error, because an error would be retried. A turn that mixes an allowed and a disallowed call is refused whole.

**Two tools were assessed first,** so as not to build a control where an existing one would do: an agent monitoring service that grades trajectories with a model, and a harness configuration bundle with a static configuration scanner. The first needs an integration for this agent framework and a grading backend with network access, and answers probabilistically a question a set membership test answers exactly; the second scans a different harness's configuration formats. Neither enforces an allowlist on this agent's answers.

**Cost.** A turn in which the model reaches for a wrong tool ends with the refusal instead of recovering on a later iteration.


## ADR-015 One list of job kinds, and each session is offered its own (accepted)

**Context.** The rule file was already the one place where permissions are set, but five more copies of the list of job kinds remained: the tool schema offered to the model, the bridge the broker relays through, the mobile endpoint, the chat adapter and the worker's output selection, which returned one kind's data for any kind it did not name. None was a security boundary, because the controller decides every submission from the rule file. They were a drift hazard, and it showed on the first live run of two new read kinds: the broker offered and accepted them, and the bridge refused them in every session. The unit tests passed because they replaced the bridge with a stub.

**Decision.** The rule file is the only list of which kinds exist and what class each has. The broker builds the tool offered to the model per request from the kinds the session's profile may submit, so a read only session is offered only the read kinds and a console-only kind is never offered at all. Every component between a session or the phone and the controller checks only the shape of a kind. The worker's output for each kind is defined in one table; a kind with no entry fails instead of returning another kind's data, and a test keeps the table and the rule file in step. A second test sends every offered kind through the real bridge, the seam the stubbed tests missed. See `submit_kinds()` and `valid_kind()` in `src/gate/policy.py`.

**Cost.** A new kind is three pieces deployed in order: a field in the collector's report, its output entry, its rule file line. The shape check passes a well formed kind the rule file does not list; the controller refuses it, as it did before.

## ADR-016 The worker is woken by a hint, and the queue decides (accepted)

**Context.** The worker ran once a minute, took one job per run, and its timer coalesced by up to a minute. A session asked to run two jobs made 7 model requests in 19 seconds polling the job status, reached its limit of 6 tool rounds and never answered; the jobs finished one to three minutes later. Raising the limit alone would have cost up to about 70 requests per question against a daily cap of 200. A timer every 10 seconds would still have left each job waiting, and holding a status call open until a job finished would have been custom waiting code.

**Decision.** A path unit of the service manager starts the worker when a hint file exists. The controller sets the hint after committing a job into the queued state, from one function. The hint carries nothing and authorises nothing: the queue stays the record, every job is checked as before, and the minute timer remains as a backstop, so a lost hint delays a job and never runs one. The worker clears the hint before anything that can fail and before every check for the next job, drains at most eight jobs within ten seconds, and sets the hint again only when it stopped at a bound. See `src/gate/wake.py`.

**Cost.** The service manager's default start limit was found the hard way: ten submissions in three seconds started the worker once per job, the sixth start hit the limit of five in ten seconds, and the path unit failed and stayed failed until reset. No job was lost. Because a failing run now clears the hint first and cannot loop, the limit was raised to sixty in ten seconds. Freshness is unchanged: the worker reads a report refreshed every five minutes, and each result carries its collection time.
