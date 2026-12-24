# Threat model: Rattle Kill Switch

## What this project is

A single pure gate function, `step` in `gate/src/lib.rt`, that controls admission of new AI agent work. Either operator can stop the agent at any time. Restart needs a proposal from one operator and confirmation from the other in the same epoch. Each stop and restart advances the epoch, so tickets from earlier epochs are fenced. Within an epoch, ticket numbers must strictly increase. Status 4 is the only permit for a tool call.

The function is proven with native Rattle/AnTT (`gate/proofs/Lib.antt`) and with Z3 over all u64 inputs (`proof/verify.py`), including induction arguments for restart, old work and replay.

## In scope

- `gate/src/lib.rt`: the gate function and its `ensures` clauses.
- `proof/verify.py`, `proof/source.py`, `proof/mir.py`: Z3 obligations and the restricted interpreters. A checker gap that lets a wrong gate pass is in scope.
- `compile.sh`: contract stripping before rustc and MIR comparison.
- `tests/histories.rs`, `tests/mutations.py`.

## Adversarial inputs

Treat `kind`, `actor`, `seen` and `ticket` as attacker-chosen u64 values. The attacker is the worker agent, or one operator acting alone, each authenticated by the host as themselves.

Interesting attacks:

- Dispatch (status 4) while halted, with a stale epoch, a future epoch, a reused or non-increasing ticket, or by a non-worker.
- A single operator restarting the gate alone (propose then confirm by the same ID, or by exploiting a pending value left over from an earlier epoch).
- A stop by an operator that is rejected, or that leaves pending consent or the ticket watermark in place.
- A restart proposal that survives a stop.
- Epoch overflow or saturation at u64::MAX that reopens a halted gate or lets old tickets match again.
- Rejected events that mutate state.
- Misconfigured identities (zero, overlapping) that grant anything other than the documented stop path.

## Out of scope

- The host: authenticating operators and worker, binding tickets to jobs and epochs, deduplicating stop commands, atomic storage, rollback protection, serializing stop and dispatch, and cancelling work that is already running. See README.md "Integration boundary".
- `replay.rs`: offline fixture reader; parse errors are not vulnerabilities.
- Availability impact of an authorized operator replaying stop (documented).
- GitHub Actions, unless a fork pull request can obtain write tokens or secrets.
- The Rattle compiler, AnTT, rustc and Z3 themselves.

## Severity rubric

- **Critical**: status 4 returned while halted, for a ticket from an earlier epoch, or twice for the same (epoch, ticket); a single operator can reopen a halted gate; a stop by a configured operator fails. Or a checker bug that lets such a gate pass CI.
- **High**: a proposal survives a stop; epoch saturation reopens the gate; a rejected event mutates state in a way that later enables a permit or blocks a stop.
- **Medium**: malformed state accepted without reaching a permit; an obligation weaker than the README describes; a surviving mutation.
- **Low**: documentation that could mislead a host integration; non-security CI issues.

## Useful proof-of-concept types

- A concrete `step(...)` call (11 u64 inputs) with the wrong output, using `build/gate.rs`.
- A command sequence for `build/replay op_a op_b worker epoch < poc.txt` whose trace breaks a README rule.
- A wrong `gate/src/lib.rt` that still passes `./check.sh`.
- A Z3 model from a new negated obligation in `proof/verify.py`.
