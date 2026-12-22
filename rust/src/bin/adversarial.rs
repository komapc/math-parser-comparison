//! Adversarial (structured, non-random) inputs — the same four shapes and
//! sizes as cpp/bench/adversarial_bench.cpp, which documents why each shape
//! exists. ns/leaf; flat across a row = linear, ~4x per column = quadratic.
//!
//! Usage: cargo run --release --bin adversarial

use mathparser::{all_evaluators, with_big_stack, Evaluator};
use std::time::Instant;

/// m factors b^e; ops alternate * and /; adjacent factor pairs are identical,
/// so the value stays exactly 9.0 and the cross-check is an equality test.
fn pow_chain(m: usize) -> String {
    let mut s = String::from("3 ^ 2");
    for i in 1..m {
        let k = (i - 1) / 2;
        s.push_str(if i % 2 == 1 { " * " } else { " / " });
        s.push_str(&format!("{} ^ {}", 2 + k % 8, 2 + k % 3));
    }
    s
}

/// m/2 ^ operators in one run, then m-m/2 * factors, all operands 1. m+1 leaves.
fn tower_chain(m: usize) -> String {
    let mut s = String::from("1");
    for _ in 0..m / 2 { s.push_str(" ^ 1"); }
    for _ in m / 2..m { s.push_str(" * 1"); }
    s
}

/// m terms; ops alternate + and -; value stays small.
fn sum_chain(m: usize) -> String {
    let mut s = String::from("1");
    for i in 1..m {
        s.push_str(if i % 2 == 1 { " + " } else { " - " });
        s.push_str(&(1 + i % 9).to_string());
    }
    s
}

/// m nested paren groups: (((...(1 + 1) + 1)...) + 1) — value m+1, m+1 leaves.
fn nest_chain(m: usize) -> String {
    let mut s = "(".repeat(m);
    s.push('1');
    for _ in 0..m { s.push_str(" + 1)"); }
    s
}

fn time_ns(ev: &mut dyn Evaluator, expr: &str) -> f64 {
    let t0 = Instant::now();
    let v = ev.eval(expr, None).unwrap_or(f64::NAN);
    let ns = t0.elapsed().as_nanos() as f64;
    std::hint::black_box(v);
    ns
}

/// Returns true iff a strategy disagreed; `main` then exits nonzero, so CI fails.
fn run_shape(title: &str, ms: &[usize], gen: fn(usize) -> String, leaves: fn(usize) -> usize) -> bool {
    println!("-- {} --", title);
    print!("{:<26}", "strategy");
    for &m in ms { print!("{:>12}", format!("m={}", m)); }
    println!("   (ns/leaf; flat = linear, ~4x/col = quadratic)");

    let exprs: Vec<String> = ms.iter().map(|&m| gen(m)).collect();
    // Cross-check on the largest input, on evaluators of its own: the family
    // keeps per-depth buffers, so a deep input would slow the timed smaller
    // sizes (see cpp/bench/adversarial_bench.cpp).
    let mut mismatch = false;
    let mut checkers = all_evaluators();
    let last = exprs.last().unwrap();
    let reference = checkers[0].eval(last, None).unwrap_or(f64::NAN);
    for ev in checkers.iter_mut() {
        let got = ev.eval(last, None).unwrap_or(f64::NAN);
        if got != reference {
            println!("MISMATCH [{}]: {} != {}", ev.name(), got, reference);
            mismatch = true;
        }
    }
    drop(checkers);
    let mut evs = all_evaluators();
    // Interleaved round-robin, best of 5 per cell — see bench.rs.
    let mut best = vec![vec![f64::INFINITY; ms.len()]; evs.len()];
    for i in 0..ms.len() {
        for _ in 0..5 {
            for (k, ev) in evs.iter_mut().enumerate() {
                best[k][i] = best[k][i].min(time_ns(ev.as_mut(), &exprs[i]));
            }
        }
    }
    for (k, ev) in evs.iter().enumerate() {
        print!("{:<26}", ev.name());
        for (i, &m) in ms.iter().enumerate() {
            print!("{:>12.1}", best[k][i] / leaves(m) as f64);
        }
        println!();
    }
    println!();
    mismatch
}

fn main() {
    let mismatch = with_big_stack(|| {
        println!("== Rust: adversarial chains (structured inputs) ==\n");
        let ms = [512, 2048, 8192];
        let mut bad = false;
        bad |= run_shape("powchain: b^e * b^e / ... (mixed precedence)", &ms, pow_chain, |m| 2 * m);
        bad |= run_shape("towerchain: 1^1^...^1 * 1 * ... (flat-check attack)", &ms, tower_chain, |m| m + 1);
        bad |= run_shape("sumchain: 1 + 2 - 3 + ... (single precedence — control)", &ms, sum_chain, |m| m);
        bad |= run_shape("nestchain: (((...(1 + 1)...) + 1) (deep nesting — bottom-up's turn)", &ms, nest_chain, |m| m + 1);
        bad
    });
    if mismatch {
        println!("FAIL: one or more evaluators disagreed on an adversarial input.");
        std::process::exit(1);
    }
}
