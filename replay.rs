// Offline fixture reader. A host must authenticate every identity and ticket.
include!("build/gate.rs");
use std::io::{self, BufRead};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = std::env::args()
        .skip(1)
        .map(|w| w.parse::<u64>())
        .collect::<Result<Vec<_>, _>>()?;
    let &[op_a, op_b, worker, start] = args.as_slice() else {
        return Err("expected operator-a operator-b worker initial-epoch".into());
    };
    let (mut halted, mut epoch, mut pending, mut last) = (1, start, 0, 0);
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut words = line.split('#').next().unwrap().split_whitespace();
        let Some(cmd) = words.next() else { continue };
        let values = words
            .map(str::parse::<u64>)
            .collect::<Result<Vec<_>, _>>()?;
        let &[actor, seen, ticket] = values.as_slice() else {
            return Err("expected actor epoch ticket".into());
        };
        let kind = match cmd {
            "stop" => 1,
            "propose" => 2,
            "resume" => 3,
            "dispatch" => 4,
            _ => return Err("unknown command".into()),
        };
        let status;
        (halted, epoch, pending, last, status) = step(
            op_a, op_b, worker, halted, epoch, pending, last, kind, actor, seen, ticket,
        );
        let decision = match status {
            0 => "DENY",
            1 => "STOPPED",
            2 => "PROPOSED",
            3 => "RESUMED",
            4 => "PERMIT",
            _ => unreachable!(),
        };
        println!(
            "{cmd} actor={actor} seen={seen} ticket={ticket} {decision} halted={halted} epoch={epoch} pending={pending} last={last}"
        );
    }
    Ok(())
}
