// Adversarial (structured, non-random) inputs that separate the multipass
// family asymptotically. Three flat chains, no parentheses, plus one nested
// shape:
//
//   powchain   3^2 * 2^2 / 2^2 * 3^3 / 3^3 ...   alternating-precedence (^ vs */)
//   towerchain 1^1^...^1 * 1 * 1 * ...           long ^ run, then a * run
//   sumchain   1 + 2 - 3 + 4 ...                 single-precedence
//   nestchain  (((...(1 + 1) + 1)...) + 1)       deep parenthesis nesting
//
// On powchain the top-down splitters degenerate: the candidate list mixes
// prec 2 and prec 4, so the flat-chain fold never applies and the linear
// right-to-left split scan has no prec-1 early exit — every split rescans its
// whole range: Theta(n^2) (multipass, multipass-arena, direct-mp). The sparse-
// table RMQ (multipass-bfs) answers splits in O(1).
//
// towerchain attacks the OTHER linear scan: the flat-chain *check*. Every
// right-end * split leaves the long same-precedence ^ prefix in the left
// sub-range, and the "is this range flat?" scan rereads it before every split
// — quadratic even when finding the split is O(1), so this one also catches
// multipass-bfs. Bottom-up multipass-reverse reduces each level in one pass
// regardless: Theta(n).
//
// sumchain is the control: one precedence level, the flat-chain fold applies,
// and the whole family is linear — showing the blow-ups are about mixed
// precedence, not chain length.
//
// NOTE: the shipped top-down variants include the O(n log n) bounded-scan +
// bucket fix, so the quadratic behaviour above is pre-fix; nestchain is the
// shape adversarial to BOTTOM-UP (its only recursion is per paren group).
// Full pre/post-fix expectations: docs/multipass-reverse.md.
//
// Usage: ./build/adversarial_bench
#include "parser/evaluator.hpp"

#include <algorithm>
#include <chrono>
#include <limits>
#include <print>
#include <string>
#include <vector>

using namespace mp;
using Clock = std::chrono::steady_clock;

namespace {
volatile double g_sink = 0;

// m factors b^e; ops alternate * and /; adjacent factor pairs are identical,
// so the value stays exactly 9.0 and the cross-check is an equality test.
std::string powChain(int m) {
    std::string s = "3 ^ 2";
    for (int i = 1; i < m; ++i) {
        const int k = (i - 1) / 2;
        s += (i % 2) ? " * " : " / ";
        s += std::to_string(2 + k % 8) + " ^ " + std::to_string(2 + k % 3);
    }
    return s;
}

// m/2 ^ operators in one run, then m-m/2 * factors, all operands 1 — the
// value stays exactly 1.0. m+1 leaves.
std::string towerChain(int m) {
    std::string s = "1";
    for (int i = 0; i < m / 2; ++i) s += " ^ 1";
    for (int i = m / 2; i < m; ++i) s += " * 1";
    return s;
}

// m terms; ops alternate + and -; value stays small.
std::string sumChain(int m) {
    std::string s = "1";
    for (int i = 1; i < m; ++i) {
        s += (i % 2) ? " + " : " - ";
        s += std::to_string(1 + i % 9);
    }
    return s;
}

// m nested paren groups: (((...(1 + 1) + 1)...) + 1) — value m+1, m+1 leaves.
std::string nestChain(int m) {
    std::string s(m, '(');
    s += "1";
    for (int i = 0; i < m; ++i) s += " + 1)";
    return s;
}

double timeNs(IEvaluator& ev, const std::string& expr) {
    const auto t0 = Clock::now();
    g_sink = ev.eval(expr);
    return std::chrono::duration<double, std::nano>(Clock::now() - t0).count();
}

// Returns true iff a correctness mismatch was found (caller uses this to set
// a nonzero exit code — a mismatch must fail CI, not just print a line).
bool runShape(const char* title, const std::vector<int>& ms,
              std::string (*gen)(int), long (*leaves)(int)) {
    std::println("-- {} --", title);
    std::print("{:<26}", "strategy");
    for (int m : ms) std::print("{:>12}", "m=" + std::to_string(m));
    std::println("   (ns/leaf; flat = linear, ~4x/col = quadratic)");

    std::vector<std::string> exprs;
    for (int m : ms) exprs.push_back(gen(m));

    // Cross-check on the largest input, with evaluators of its own: the
    // top-down family clears one buffer per depth it has ever seen on every
    // eval, so checking nestchain m=8192 on the timed instances made their
    // smaller m read up to ~2.5x too slow (until 2026-12).
    bool mismatch = false;
    {
        const auto checkers = all_evaluators();
        const double ref = checkers.front()->eval(exprs.back());
        for (const auto& ev : checkers)
            if (const double got = ev->eval(exprs.back()); got != ref) {
                std::println("MISMATCH [{}]: {} != {}", ev->name(), got, ref);
                mismatch = true;
            }
    }

    // Sizes run in ascending order below, for the same reason.
    const auto evs = all_evaluators();

    // Interleaved round-robin, best of 5 per cell — see corpus_bench.cpp.
    const double inf = std::numeric_limits<double>::infinity();
    std::vector<std::vector<double>> best(
        evs.size(), std::vector<double>(ms.size(), inf));
    for (std::size_t i = 0; i < ms.size(); ++i)
        for (int r = 0; r < 5; ++r)
            for (std::size_t k = 0; k < evs.size(); ++k)
                best[k][i] = std::min(best[k][i], timeNs(*evs[k], exprs[i]));

    for (std::size_t k = 0; k < evs.size(); ++k) {
        std::print("{:<26}", evs[k]->name());
        for (std::size_t i = 0; i < ms.size(); ++i)
            std::print("{:>12.1f}", best[k][i] / (double)leaves(ms[i]));
        std::println("");
    }
    std::println("");
    return mismatch;
}
}  // namespace

int main() {
    std::println("== C++: adversarial chains (structured inputs) ==\n");
    bool anyMismatch = false;
    anyMismatch |= runShape("powchain: b^e * b^e / ... (mixed precedence)",
             {512, 2048, 8192}, powChain, [](int m) { return 2L * m; });
    anyMismatch |= runShape("towerchain: 1^1^...^1 * 1 * ... (flat-check attack)",
             {512, 2048, 8192}, towerChain, [](int m) { return m + 1L; });
    anyMismatch |= runShape("sumchain: 1 + 2 - 3 + ... (single precedence — control)",
             {512, 2048, 8192}, sumChain, [](int m) { return (long)m; });
    anyMismatch |= runShape("nestchain: (((...(1 + 1)...) + 1) (deep nesting — bottom-up's turn)",
             {512, 2048, 8192}, nestChain, [](int m) { return m + 1L; });
    if (anyMismatch) {
        std::println("FAIL: one or more evaluators disagreed on an adversarial input.");
        return 1;
    }
    return 0;
}
