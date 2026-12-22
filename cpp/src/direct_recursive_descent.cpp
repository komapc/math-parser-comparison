#include "parser/evaluator.hpp"
#include "parser/lexer.hpp"

#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace mp {
namespace {

// In one sentence: recursive descent whose rules return the computed number
// directly, so no AST is ever built.
//
// Direct recursive descent: same grammar as src/recursive_descent.cpp, but each
// rule returns a double computed inline -- no AST is ever built.
class DirectRecursiveDescent final : public IEvaluator {
public:
    const char* name() const override { return "direct-recursive-descent"; }

    double eval(std::string_view src, const double* vars = nullptr) override {
        lx_ = Lexer(src);
        vars_ = vars;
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
    Lexer         lx_;
    const double* vars_ = nullptr;

    struct R {
        double        v;
        TokenType     next;
        std::uint32_t pos;
    };

    R after(double v) {
        const Token n = lx_.next();
        return {v, n.type, n.pos};
    }

    R expr(Token t) {
        R l = term(t);
        while (l.next == TokenType::Plus || l.next == TokenType::Minus) {
            const TokenType op = l.next;
            const R r = term(lx_.next());
            l = {op == TokenType::Plus ? l.v + r.v : l.v - r.v, r.next, r.pos};
        }
        return l;
    }
    R term(Token t) {
        R l = unaryRule(t);
        while (l.next == TokenType::Star || l.next == TokenType::Slash) {
            const TokenType op = l.next;
            const R r = unaryRule(lx_.next());
            l = {op == TokenType::Star ? l.v * r.v : l.v / r.v, r.next, r.pos};
        }
        return l;
    }
    R unaryRule(Token t) {
        if (t.type == TokenType::Plus || t.type == TokenType::Minus) {
            const R r = unaryRule(lx_.next());
            return {t.type == TokenType::Minus ? -r.v : r.v, r.next, r.pos};
        }
        return power(t);
    }
    R power(Token t) {
        const R base = primary(t);
        if (base.next == TokenType::Caret) {
            const R e = unaryRule(lx_.next());
            return {std::pow(base.v, e.v), e.next, e.pos};
        }
        return base;
    }
    R primary(Token t) {
        if (t.type == TokenType::Number) return after(t.value);
        if (t.type == TokenType::Ident) return after(vars_ ? vars_[static_cast<int>(t.value)] : 0.0);
        if (t.type == TokenType::LParen) {
            const R e = expr(lx_.next());
            if (e.next != TokenType::RParen) {
                throw std::runtime_error("expected ')' at position " +
                                         std::to_string(e.pos));
            }
            return after(e.v);
        }
        throw std::runtime_error("expected number or '(' at position " +
                                 std::to_string(t.pos));
    }
};

}  // namespace

std::unique_ptr<IEvaluator> make_direct_recursive_descent() {
    return std::make_unique<DirectRecursiveDescent>();
}

}  // namespace mp
