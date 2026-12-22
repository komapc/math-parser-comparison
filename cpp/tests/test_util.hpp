// Shared helpers for the test binaries (value comparison + variable env).
#pragma once

#include "parser/evaluator.hpp"  // kNumVars

#include <algorithm>
#include <array>
#include <cmath>

namespace mp::test {

// Against a hand-written expected value: NaN matches NaN, exact equality
// covers ±inf and 0, otherwise a relative tolerance. No absolute floor: with
// one, a wrong 0 passed for any |value| < 1e-9.
inline bool nearly(double a, double b) {
    if (std::isnan(b)) return std::isnan(a);
    if (a == b) return true;
    if (std::isinf(a) || std::isinf(b)) return false;  // else inf <= tol*inf passes
    return std::fabs(a - b) <= 1e-9 * std::max(std::fabs(a), std::fabs(b));
}

// Strategy against strategy: the same tree over the same leaves performs the
// same operations, so the results must be equal, not merely close.
inline bool same(double a, double b) {
    return a == b || (std::isnan(a) && std::isnan(b));
}

// Canonical test environment: a=2, b=3, c=4, d=5.
inline std::array<double, kNumVars> testEnv() {
    std::array<double, kNumVars> env{};
    env[0] = 2; env[1] = 3; env[2] = 4; env[3] = 5;
    return env;
}

}  // namespace mp::test
