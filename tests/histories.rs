// Exhaust every length-six history over a fixed alphabet of gate events.
// An independent enum model derives epoch from accepted stops and restarts.
include!("../build/gate.rs");

#[derive(Clone, Copy)]
enum Mode {
    Halted,
    Proposed(u64),
    Running(u64),
}
use Mode::*;

fn visit(state: [u64; 4], mode: Mode, changes: u64, remaining: usize) -> usize {
    if remaining == 0 {
        return 1;
    }
    let mut total = 0;
    let current = 1 + changes;
    let [halted, epoch, pending, last] = state;
    for (kind, actor, seen, ticket) in [
        (1, 10, 0, 0),
        (1, 20, current, 0),
        (1, 30, current, 0),
        (2, 10, current, 0),
        (2, 20, current, 0),
        (3, 10, current, 0),
        (3, 20, current, 0),
        (3, 20, current - 1, 0),
        (4, 30, current, 1),
        (4, 30, current, 2),
        (4, 30, current - 1, 3),
    ] {
        let (next, status) = match (mode, kind, actor, seen == current) {
            (_, 1, 10 | 20, _) => (Halted, 1),
            (Halted, 2, _, true) => (Proposed(actor), 2),
            (Proposed(first), 3, _, true) if actor != first => (Running(0), 3),
            (Running(high), 4, _, true) if ticket > high => (Running(ticket), 4),
            _ => (mode, 0),
        };
        let next_changes = changes + u64::from(status == 1 || status == 3);
        let (h, p, l) = match next {
            Halted => (1, 0, 0),
            Proposed(who) => (1, who, 0),
            Running(high) => (0, 0, high),
        };
        let out = step(
            10, 20, 30, halted, epoch, pending, last, kind, actor, seen, ticket,
        );
        assert_eq!(
            out,
            (h, 1 + next_changes, p, l, status),
            "state={state:?} event={kind},{actor},{seen},{ticket}"
        );
        total += visit(
            [out.0, out.1, out.2, out.3],
            next,
            next_changes,
            remaining - 1,
        );
    }
    total
}

fn main() {
    let count = visit([1, 1, 0, 0], Halted, 0, 6);
    assert_eq!(count, 11usize.pow(6));
    println!("{count} six-event histories matched the independent model");
}
