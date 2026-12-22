#pragma once

#include <cstdint>
#include <string_view>
#include <vector>

namespace mp {

// Arena-allocated AST: every node lives in one contiguous vector and references
// its children by index (not pointer). Building is ~one allocation (the vector,
// reserved from the token count) instead of one per node; eval() is
// allocation-free: one linear pass over contiguous memory.
class ArenaAst {
public:
    enum class K : std::uint8_t { Num, Var, Pos, Neg, Add, Sub, Mul, Div, Pow };

    struct Node {
        K      kind;
        int    a = -1;       // child index (unary operand / binary lhs)
        int    b = -1;       // child index (binary rhs)
        int    var = 0;      // Var: variable index
        double value = 0.0;  // Num: literal value
    };

    ArenaAst() = default;

    // Build via recursive descent. Throws std::runtime_error on a syntax error.
    static ArenaAst parse(std::string_view src);

    // Re-build in place, reusing this arena's node buffer capacity — the
    // steady-state entry point, so repeated evals are allocation-comparable
    // with the multipass family's reused member buffers.
    void reparse(std::string_view src);

    // Evaluate with the variable environment (nullptr = every variable is 0).
    // Not const: values are computed in place (evalLinear).
    double eval(const double* vars) { return evalLinear(nodes_, root_, vars); }

    // Unused outside this header today; kept as a cheap inspection hook
    // (e.g. for a future structural node-count comparison across strategies).
    std::size_t nodeCount() const { return nodes_.size(); }

    // Every builder emits children before their parent, so the vector is already
    // in evaluation order: one forward pass, no recursion. Num and Var keep what
    // they need to be evaluated again (literal / variable index).
    // vars == nullptr reads every variable as 0.
    static double evalLinear(std::vector<Node>& nodes, int root, const double* vars);

private:
    std::vector<Node> nodes_;
    int root_ = -1;
};

}  // namespace mp
