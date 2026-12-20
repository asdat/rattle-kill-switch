#!/bin/sh
set -eu
mkdir -p build
sed '/^#\[total\]$/d; /^    ensures .*}$/d' gate/src/lib.rt > build/gate.rs
rustc --edition 2024 --crate-type lib -C overflow-checks=yes --emit mir build/gate.rs -o build/gate.mir
