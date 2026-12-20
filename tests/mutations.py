"""Require a concrete witness for each deliberate bug in a temporary copy."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import z3

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'proof'))
from verify import obligations

source = (root / 'gate/src/lib.rt').read_text()
header, body = source.split('\n{\n')
bugs = [
    ('stop_always', 'actor > 0', 'actor > 1'),
    ('stop_always', 'kind == 1', 'kind == 1 && seen == epoch'),
    ('rejection', ' || actor == op_b', ' || actor == worker'),
    ('stop_always', '(1, epoch + 1, 0, 0, 1)', '(1, epoch + 1, pending, 0, 1)'),
    ('missing_return_or_overflow', 'epoch < u64::MAX', 'epoch <= u64::MAX'),
    ('exhaustion', 'epoch == u64::MAX || ', ''),
    ('worker_only', ' || worker == op_b', ''),
    ('worker_only', 'actor == worker', 'actor > 0'),
    ('current_epoch', 'epoch == 0 || ', ''),
    ('stop_induction', 'seen != epoch', 'seen > epoch'),
    ('blocked', 'halted == 0 && ', ''),
    ('ticket_induction', 'ticket > last', 'ticket >= last'),
    ('ticket_base', '(0, epoch, 0, ticket, 4)', '(0, epoch, 0, last, 4)'),
    ('admission', 'ticket != 0 || ', ''),
    ('admission', ' || last != 0', ''),
    ('history_step', '(1, epoch, actor, 0, 2)', '(1, epoch, worker, 0, 2)'),
    ('two_operators', 'actor != pending && ', ''),
    ('two_operators', '(pending == op_a || pending == op_b)', 'pending > 0'),
    ('restart', '(0, epoch + 1, 0, 0, 3)', '(0, epoch, 0, 0, 3)'),
    ('rejection', 'pending, last, 0', 'pending, 0, 0'),
]
with tempfile.TemporaryDirectory() as work:
    os.chdir(work)
    Path('gate/src').mkdir(parents=True)
    for prop, old, new in bugs:
        if body.count(old) != 1:
            raise RuntimeError(old)
        Path('gate/src/lib.rt').write_text(header + "\n{\n" + body.replace(old, new, 1))
        subprocess.run([root / 'compile.sh'], check=True)
        s = z3.Solver()
        s.add(obligations()[prop])
        if s.check() != z3.sat:
            raise RuntimeError(f'No counterexample for {prop} after changing {old}')
        print('Detected', prop, old.strip(), '=>', new.strip() or '[removed]')
    os.chdir(root)
