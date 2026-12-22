#include "parser/arena_ast.hpp"

#include "parser/lexer.hpp"

#include <cmath>
#include <cstdint>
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
        nodes_.clear();
        // A node per token at most; ~one token per two source bytes on the
        // spaced corpora (a dense input may grow the buffer once, after
        // which its capacity persists across reparses).
        nodes_.reserve(src.size() / 2 + 1);
    }

    int build() {
        const R r = expr(lx_.next());
        if (r.next != TokenType::End) {
            throw std::runtime_error("unexpected token at position " +
                                     std::to_string(r.pos));
        }
        return r.v;
    }

private:
    // Streaming lexer, no token array and no lookahead slot: each rule takes
    // its first token by value and returns its result together with the kind
    // and position of the token that follows, so both travel in registers.
    // That token is never an operand in valid input, so its value is not kept.
    Lexer lx_;
    std::vector<ArenaAst::Node>& nodes_;

    int emit(ArenaAst::Node n) {
        nodes_.push_back(n);
        return static_cast<int>(nodes_.size()) - 1;
    }

    struct R {
        int           v;
        TokenType     next;
        std::uint32_t pos;
    };

    R after(int v) {
        const Token n = lx_.next();
        return {v, n.type, n.pos};
    }

    R expr(Token t) {
        R l = term(t);
        while (l.next == TokenType::Plus || l.next == TokenType::Minus) {
            const TokenType op = l.next;
            const R r = term(lx_.next());
            l = {emit({op == TokenType::Plus ? ArenaAst::K::Add : ArenaAst::K::Sub, l.v, r.v, 0, 0.0}), r.next, r.pos};
        }
        return l;
    }
    R term(Token t) {
        R l = unaryRule(t);
        while (l.next == TokenType::Star || l.next == TokenType::Slash) {
            const TokenType op = l.next;
            const R r = unaryRule(lx_.next());
            l = {emit({op == TokenType::Star ? ArenaAst::K::Mul : ArenaAst::K::Div, l.v, r.v, 0, 0.0}), r.next, r.pos};
        }
        return l;
    }
    R unaryRule(Token t) {
        if (t.type == TokenType::Plus || t.type == TokenType::Minus) {
            const R r = unaryRule(lx_.next());
            return {emit({t.type == TokenType::Plus ? ArenaAst::K::Pos : ArenaAst::K::Neg,
                          r.v, -1, 0, 0.0}), r.next, r.pos};
        }
        return power(t);
    }
    R power(Token t) {
        const R base = primary(t);
        if (base.next == TokenType::Caret) {
            const R e = unaryRule(lx_.next());
            return {emit({ArenaAst::K::Pow, base.v, e.v, 0, 0.0}), e.next, e.pos};
        }
        return base;
    }
    R primary(Token t) {
        if (t.type == TokenType::Number) return after(emit({ArenaAst::K::Num, -1, -1, 0, t.value}));
        if (t.type == TokenType::Ident) return after(emit({ArenaAst::K::Var, -1, -1, static_cast<int>(t.value), 0.0}));
        if (t.type == TokenType::LParen) {
            const R e = expr(lx_.next());
            if (e.next != TokenType::RParen) {
                throw std::runtime_error("expected ')' at position " +
                                         std::to_string(e.pos));
            }
            return after(e.v);
        }
        throw std::runtime_error("expected number, variable or '(' at position " +
                                 std::to_string(t.pos));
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
