#include "parser/arena_ast.hpp"

#include "parser/lexer.hpp"

#include <cmath>
#include <stdexcept>
#include <string>
#include <utility>

namespace mp {
namespace {

// In one sentence: ordinary recursive descent, but every AST node is appended to
// one contiguous vector and children are referenced by index instead of pointer.
//
// Recursive-descent builder that emits nodes into a flat vector and returns the
// index of each subtree's root. Same grammar as src/recursive_descent.cpp.
class Builder {
public:
    // Emits into the caller's node vector so its capacity survives across
    // parses (see ArenaAst::reparse).
    Builder(std::string_view src, std::vector<ArenaAst::Node>& nodes)
        : lx_(src), nodes_(nodes) {
        cur_ = lx_.next();
        nodes_.clear();
        // A node per token at most; ~one token per two source bytes on the
        // spaced corpora (a dense input may grow the buffer once, after
        // which its capacity persists across reparses).
        nodes_.reserve(src.size() / 2 + 1);
    }

    int build() {
        const int root = expr();
        if (!check(TokenType::End)) {
            throw std::runtime_error("unexpected token at position " +
                                     std::to_string(peek().pos));
        }
        return root;
    }

private:
    // Streaming lexer + one token of lookahead; no token array.
    Lexer lx_;
    Token cur_;
    std::vector<ArenaAst::Node>& nodes_;

    const Token& peek() const { return cur_; }
    void advance() { cur_ = lx_.next(); }  // read cur_ first; no token copy
    bool check(TokenType t) const { return peek().type == t; }

    int emit(ArenaAst::Node n) {
        nodes_.push_back(n);
        return static_cast<int>(nodes_.size()) - 1;
    }

    int expr() {
        int l = term();
        while (check(TokenType::Plus) || check(TokenType::Minus)) {
            const TokenType op = cur_.type;
            advance();
            const int r = term();
            l = emit({op == TokenType::Plus ? ArenaAst::K::Add : ArenaAst::K::Sub, l, r, 0, 0.0});
        }
        return l;
    }
    int term() {
        int l = unaryRule();
        while (check(TokenType::Star) || check(TokenType::Slash)) {
            const TokenType op = cur_.type;
            advance();
            const int r = unaryRule();
            l = emit({op == TokenType::Star ? ArenaAst::K::Mul : ArenaAst::K::Div, l, r, 0, 0.0});
        }
        return l;
    }
    int unaryRule() {
        if (check(TokenType::Plus) || check(TokenType::Minus)) {
            const TokenType op = cur_.type;
            advance();
            const int operand = unaryRule();
            // materialise Pos like every other strategy, so all builders
            // produce structurally identical trees
            return emit({op == TokenType::Plus ? ArenaAst::K::Pos : ArenaAst::K::Neg,
                         operand, -1, 0, 0.0});
        }
        return power();
    }
    int power() {
        const int base = primary();
        if (check(TokenType::Caret)) {
            advance();
            const int exp = unaryRule();
            return emit({ArenaAst::K::Pow, base, exp, 0, 0.0});
        }
        return base;
    }
    int primary() {
        if (check(TokenType::Number)) {
            const double v = cur_.value;
            advance();
            return emit({ArenaAst::K::Num, -1, -1, 0, v});
        }
        if (check(TokenType::Ident)) {
            const int idx = static_cast<int>(cur_.value);
            advance();
            return emit({ArenaAst::K::Var, -1, -1, idx, 0.0});
        }
        if (check(TokenType::LParen)) {
            advance();
            const int e = expr();
            if (!check(TokenType::RParen)) {
                throw std::runtime_error("expected ')' at position " +
                                         std::to_string(peek().pos));
            }
            advance();
            return e;
        }
        throw std::runtime_error("expected number, variable or '(' at position " +
                                 std::to_string(peek().pos));
    }
};

}  // namespace

ArenaAst ArenaAst::parse(std::string_view src) {
    ArenaAst a;
    a.reparse(src);
    return a;
}

void ArenaAst::reparse(std::string_view src) {
    root_ = -1;  // a throwing build must not leave root_ into the cleared buffer
    Builder b(src, nodes_);
    root_ = b.build();
}

double ArenaAst::evalLinear(std::vector<Node>& nodes, int root, const double* vars) {
    Node* const n = nodes.data();
    for (int i = 0; i <= root; ++i) {
        Node& nd = n[i];
        switch (nd.kind) {
            case K::Num: break;
            case K::Var: nd.value = vars ? vars[nd.var] : 0.0; break;
            case K::Pos: nd.value = +n[nd.a].value; break;
            case K::Neg: nd.value = -n[nd.a].value; break;
            case K::Add: nd.value = n[nd.a].value + n[nd.b].value; break;
            case K::Sub: nd.value = n[nd.a].value - n[nd.b].value; break;
            case K::Mul: nd.value = n[nd.a].value * n[nd.b].value; break;
            case K::Div: nd.value = n[nd.a].value / n[nd.b].value; break;
            case K::Pow: nd.value = std::pow(n[nd.a].value, n[nd.b].value); break;
        }
    }
    return n[root].value;
}

}  // namespace mp
