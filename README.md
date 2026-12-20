# Rattle Kill Switch

[![Native Rattle](https://github.com/asdat/rattle-kill-switch/actions/workflows/native.yml/badge.svg)](https://github.com/asdat/rattle-kill-switch/actions/workflows/native.yml)
[![Symbolic checks](https://github.com/asdat/rattle-kill-switch/actions/workflows/check.yml/badge.svg)](https://github.com/asdat/rattle-kill-switch/actions/workflows/check.yml)

A worker queues a tool call. An operator stops the agent. Two operators later restart it. Should the old call run?

[Rattle Kill Switch](gate/src/lib.rt) denies it. Each job carries the generation (epoch) in which it was authorized. Both stopping and restarting advance the epoch, so work queued before or during a shutdown cannot pass a fresh check with its original ticket.

**The gate controls admission of new work.** It cannot cancel a tool that is already running or recall an authorization the host has already acted on.

## Replay an incident

Use Rust 1.92.0 and a POSIX shell. The arguments identify operators 10 and 20, worker 30 and initial epoch 1. The demo starts halted. It prints decisions without executing tools.

```sh
./compile.sh
rustc --edition 2024 -C overflow-checks=yes replay.rs -o build/replay
build/replay 10 20 30 1 < tests/team.txt
```

[The fixture](tests/team.txt) supplies command, actor ID, observed epoch and ticket number. The [full trace](tests/team.expected) includes an unauthorized stop and a duplicate dispatch.

| Event | Decision | State after commit |
| --- | --- | --- |
| 10 proposes and 20 confirms | Resume | Running at epoch 2 |
| 10 stops with a stale view | Stop | Halted at epoch 3 |
| 10 proposes again, then 20 stops | Clear pending proposal | Halted at epoch 4 |
| 20 tries to confirm the previous proposal | Deny | Halted at epoch 4 |
| 20 proposes and 10 confirms | Resume | Running at epoch 5 |
| Worker presents tickets from epochs 2 or 4 | Deny | Running at epoch 5 |
| Worker presents ticket 1 for epoch 5 | Permit | Last ticket 1 |

## Protocol

Keep the three identities fixed and distinct. Initialize the state to (1, 1, 0, 0). Commit all four returned state fields together before processing the next command. All fields are u64.

```text
step(op_a, op_b, worker, halted, epoch, pending, last, kind, actor, seen, ticket)
 -> (next_halted, next_epoch, next_pending, next_last, status)
```

| Command | Accepted status | Rule |
| --- | --- | --- |
| stop | 1 | Either nonzero operator can stop immediately. Ignore seen and ticket. Clear pending and last, even if already halted. |
| propose | 2 | While halted, one operator records a proposal for the current epoch. |
| resume | 3 | The other operator confirms that proposal in the same epoch. Clear the proposal and start a fresh ticket sequence. |
| dispatch | 4 | Only the worker can use a current ticket strictly greater than last while running. |

Only **status 4** permits a tool call. Status 0 rejects the event and keeps the original state. Propose and resume require ticket zero. A new stop invalidates any proposal. The stop path deliberately works even with an invalid worker configuration. Other commands reject missing or overlapping identities.

At the maximum epoch a stop still works and the counter saturates. A halted gate there stays halted. The [boundary fixture](tests/limits.txt) exercises this case. Retire that identity namespace permanently before provisioning a replacement.

## Proofs and tests

[Native Rattle and AnTT](.github/workflows/native.yml) check the total function and 14 postconditions. These include unconditional stop for either authenticated operator, monotonic epochs, blocking while halted and separation of restart roles. On Linux with Bazelisk available as bazel, run `RATTLE_HOME=/path/to/bootstrapped/rattle ./native.sh`.

[Z3](proof/verify.py) checks 26 negated properties across the full u64 domain. A separate transition table specifies exactly when each command must succeed. The checker compares a restricted source interpreter with symbolic execution of checked Rust MIR after stripping contracts.

Three induction arguments cover arbitrary serialized histories.

- **Restart.** The history starts halted. The proof tracks four phases independently of the stored proposer ID. Only a proposal followed by confirmation from the other operator can reopen the gate. Every stop clears the proposal.
- **Old work.** Pick any stop and remember the epoch just before it. Every subsequent state is halted or has a strictly newer epoch. Every later permit must present a newer epoch.
- **Replay.** Pick any accepted epoch and ticket pair. The gate advances beyond that epoch, stays halted or retains a ticket watermark at least as high. The same pair can never receive a second permit.

[GitHub Actions](.github/workflows/check.yml) also runs two replay fixtures, compares all 1,771,561 length-six histories over [11 selected events](tests/histories.rs) with an independent model, and requires counterexamples for [20 deliberate defects](tests/mutations.py). The workflow publishes MIR and SMT-LIB artifacts and compares output with [the expected transcript](VERIFICATION.txt).

Reproduce with Python 3.12 and Rust 1.92.0.

```sh
python3 -m venv build/venv
. build/venv/bin/activate
python3 -m pip install z3-solver==4.15.4.0
./check.sh > build/results.txt
diff -u VERIFICATION.txt build/results.txt
```

## Integration boundary

Authenticate the operators and worker. Bind each ticket to the gate, exact job and issuance epoch. Never restamp stale work or issue tickets for a future epoch. Strictly increasing tickets intentionally reject out-of-order delivery. Authenticate and deduplicate stop commands at ingress because replaying an authorized stop can interrupt availability.

Use one authoritative state store with atomic updates and rollback protection. Serialize stop and dispatch at the final execution boundary. A cached permit can outlive a stop if the host separates checking from execution. Use downstream epoch checks where needed. Restarting the process must restore the committed state, including the epoch.

The proof covers the gate function and ordered transitions. Authentication, storage, concurrency, the replay CLI, external execution and cancellation of in-flight work are outside it. Symbolic results rely on the restricted interpreters, compiler and solver.

[More Rattle projects](https://github.com/asdat/awesome-rattle) · [Apache License 2.0](LICENSE)
