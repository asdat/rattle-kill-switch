#!/bin/sh
set -eu
cd "$(dirname "$0")"
./compile.sh
rustc --edition 2024 -C overflow-checks=yes tests/histories.rs -o build/histories
build/histories
"${PYTHON:-python3}" proof/verify.py
rustc --edition 2024 -C overflow-checks=yes replay.rs -o build/replay
build/replay 10 20 30 1 < tests/team.txt > build/team.out
build/replay 10 20 30 18446744073709551614 < tests/limits.txt > build/limits.out
for name in team limits; do
    diff -u "tests/$name.expected" "build/$name.out"
    echo "$name replay passed"
done
"${PYTHON:-python3}" tests/mutations.py
