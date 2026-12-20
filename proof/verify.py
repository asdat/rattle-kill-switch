"""Refute counterexamples to the gate protocol on checked MIR paths."""
from pathlib import Path
import z3 as z
from mir import MAX, interpret
from source import evaluate

args = z.Ints('op_a op_b worker halted epoch pending last kind actor seen ticket')
op_a, op_b, worker, halted, epoch, pending, last, kind, actor, seen, ticket = args
domain = z.And(*[z.And(0 <= v, v <= MAX) for v in args])
policy = z.Distinct(0, op_a, op_b, worker)
operator = z.Or(actor == op_a, actor == op_b)
# The stop path deliberately has fewer dependencies than the other rows.
stop = z.And(kind == 1, actor != 0, operator)
current = z.And(policy, epoch >= 1, seen == epoch)
control = z.And(current, halted == 1, last == 0, ticket == 0, epoch + 1 <= MAX)
propose = z.And(control, kind == 2, operator, pending == 0)
pair = z.Or(z.And(pending == op_a, actor == op_b), z.And(pending == op_b, actor == op_a))
resume = z.And(control, kind == 3, pair)
dispatch = z.And(current, kind == 4, actor == worker, halted == 0, pending == 0, ticket >= last+1)
accepted = z.Or(stop, propose, resume, dispatch)
unchanged = (halted, epoch, pending, last, 0)
bumped = z.If(epoch == MAX, MAX, epoch + 1)


def same(xs, ys):
    return z.And(*[x == y for x, y in zip(xs, ys, strict=True)])


# Ghost witnesses for any past stop and any previously admitted ticket.
old, issued, serial = z.Ints('old issued serial')


def retired(state):
    mode, generation, _, _ = state
    return z.And(old <= generation, z.Or(mode == 1, old < generation))


def spent(state):
    mode, generation, _, high = state
    return z.And(issued <= generation, z.Or(issued < generation, mode == 1, high >= serial))


# phase is 0 for running, 1 for stopped, 2 after A proposed and 3 after B.
# It is derived from the accepted event history independently of stored fields.
phase = z.Int('phase')


def matches(state, p):
    mode, generation, signer, high = state
    return z.And(generation > 0, z.Or(
        z.And(p == 0, mode == 0, signer == 0),
        z.And(mode == 1, high == 0, z.Or(
            z.And(p == 1, signer == 0),
            z.And(p == 2, generation < MAX, signer == op_a),
            z.And(p == 3, generation < MAX, signer == op_b)))))


def properties(out):
    mode, generation, signer, high, status = out
    yes, run = status != 0, status == 4
    before, after = args[3:7], out[:4]
    next_phase = z.If(status == 1, 1, z.If(status == 2, z.If(actor == op_a, 2, 3),
                                         z.If(status == 3, 0, phase)))
    history = z.And(policy, matches(before, phase))
    return {
        'admission': yes == accepted,
        'stop_always': z.Implies(stop, same(out, (1, bumped, 0, 0, 1))),
        'proposal': z.Implies(propose, same(out, (1, epoch, actor, 0, 2))),
        'restart': z.Implies(resume, same(out, (0, epoch+1, 0, 0, 3))),
        'dispatch': z.Implies(dispatch, same(out, (0, epoch, 0, ticket, 4))),
        'rejection': z.Implies(z.Not(accepted), same(out, unchanged)),
        'blocked': z.Implies(halted != 0, z.Not(run)),
        'worker_only': z.Implies(run, z.And(policy, actor == worker, kind == 4)),
        'current_epoch': z.Implies(status >= 2, z.And(epoch > 0, seen == epoch)),
        'ticket_order': z.Implies(run, z.And(ticket > last, high == ticket)),
        'two_operators': z.Implies(status == 3, z.And(policy, pair, actor != pending)),
        'restart_only': z.Implies(z.And(halted == 1, mode == 0), resume),
        'epoch_monotone': generation >= epoch,
        'exhaustion': z.Implies(z.And(halted == 1, epoch == MAX), z.And(mode == 1, status <= 1)),
        'ranges': z.And(*[z.And(0 <= v, v <= MAX) for v in out], status <= 4),
        'history_step': z.Implies(history, matches(after, next_phase)),
        'history_dispatch': z.Implies(z.And(history, run), phase == 0),
        'history_restart': z.Implies(z.And(history, status == 3),
                            z.Or(z.And(phase == 2, actor == op_b), z.And(phase == 3, actor == op_a))),
        'stop_base': z.Implies(z.And(stop, old == epoch), retired(after)),
        'stop_induction': z.Implies(retired(before), z.And(retired(after), z.Implies(run, seen > old))),
        'ticket_base': z.Implies(z.And(run, issued == seen, serial == ticket), spent(after)),
        'ticket_induction': z.Implies(spent(before), z.And(spent(after),
                                 z.Implies(run, z.Or(seen != issued, ticket != serial)))),
    }


def obligations():
    direct, unsafe = evaluate(Path('gate/src/lib.rt').read_text(), args, 5)
    paths, risk = interpret('gate', args, 5)
    cases = {'source_contracts': [unsafe], 'missing_return_or_overflow': [risk],
             'history_base': [z.Not(matches((1, 1, 0, 0), 1))]}
    groups = {}
    for path, output in paths:
        groups.setdefault(output, []).append(path)
    for output, conditions in groups.items():
        path = z.Or(*conditions)
        claims = properties(output)
        claims['source_equals_mir'] = same(output, direct)
        for key, claim in claims.items():
            cases.setdefault(key, []).append(z.And(path, z.Not(claim)))
    return {key: z.And(domain, z.Or(*bad)) for key, bad in cases.items()}


if __name__ == '__main__':
    for name, formula in obligations().items():
        solver = z.Solver()
        solver.add(formula)
        Path('build', name + '.smt2').write_text(solver.to_smt2())
        answer = solver.check()
        if answer != z.unsat:
            raise SystemExit(f'{name}: {solver.model() if answer == z.sat else solver.reason_unknown()}')
        print(name, 'UNSAT')
