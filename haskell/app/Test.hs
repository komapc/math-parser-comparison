-- | Correctness suite — mirrors cpp/tests/test_parsers.cpp and python/test_parsers.py.
-- Variable environment a=2, b=3, c=4, d=5. Exit 1 on any failure.
module Main (main) where

import Control.Exception (ErrorCall (..), SomeException, evaluate, try)
import System.Exit (exitFailure, exitSuccess)
import Text.Printf (printf)

import MathParser.Strategies

env :: Env
env i = case i of 0 -> 2; 1 -> 3; 2 -> 4; 3 -> 5; _ -> 0

cases :: [(String, Double)]
cases =
  [ ("a + b * c", 14), ("(a + b) * c", 20), ("a * (b + c) - d", 9)
  , ("(a + b) * b / d", 3), ("-(b + c) * a", -14), ("d - a - b", 0)
  , ("d * c / a", 10), ("a ^ a ^ a", 16), ("-a ^ a", -4)
  , ("a ^ -b", 0.125), ("3.5 * a + 1.5", 8.5), ("2e2 + a", 202)
  , ("--a", 2), ("-a * b", -6), ("+d - +a", 3)
  -- IEEE special values — pow/div corners shared across the languages
  , ("0 ^ -1", 1 / 0), ("1 / (0 * -1)", -1 / 0)
  , ("(0 - 1e155) ^ 3", -1 / 0), ("(0 / 0) / 0", 0 / 0)
  , ("(0 - a) ^ 0.5", 0 / 0)
  -- literal overflow/underflow is a value (inf / 0), not a syntax error
  , ("1e400", 1 / 0), ("1e-400 + a", 2)
  -- regression: Haskell's `reads` got ~20-digit exponents wrong
  , ("0e10000000000000000000", 0), ("1e-10000000000000000000 + a", 2)
  , ("1e9223372036854775807", 1 / 0)
  ]

errs :: [String]
errs =
  [ "a +", "(a + b", "a b", "* a", "a + * b", ""
  -- stray ')' and adjacent operand groups, and a digitless number
  -- (regression: the lexer accepted "." as 0.0)
  , "a)", "(a)(b)", "a(3)", "."
  -- regression: the shunting-yard family (ast/direct-sy, bytecode-vm)
  -- accepted "a()" as "a" because ')' never checked whether an operand
  -- was expected
  , "a()", "()"
  -- regression: the shared lexer's digit guard counted exponent digits,
  -- so ".e5" fast-pathed to 0.0 instead of erroring
  , ".e5", ".E-3"
  -- regression: Haskell multipass-reverse looped forever on an unclosed
  -- '(' that is not the first token
  , "((a", "a + (b"
  ]

nearly :: Double -> Double -> Bool
nearly a b
  | isNaN b   = isNaN a
  | a == b    = True            -- covers ±inf
  | isInfinite a || isInfinite b = False
  | otherwise = abs (a - b) <= 1e-9 * max (abs a) (abs b)   -- no absolute floor: a wrong 0 must fail

main :: IO ()
main = do
  results <- mapM checkOne allEvaluators
  let checks   = sum (map fst results)
      failures = sum (map snd results)
  printf "\n%d checks across %d evaluators, %d failure(s)\n"
         checks (length allEvaluators) failures
  if failures == 0 then exitSuccess else exitFailure

checkOne :: Evaluator -> IO (Int, Int)
checkOne ev = do
  vs <- mapM (checkValue ev) cases
  es <- mapM (checkError ev) errs
  -- the bottom-up pair must name an unclosed '(' as such
  us <- if evName ev `elem` ["multipass-reverse", "multipass-reverse-fold"]
          then mapM (checkUnclosed ev) ["((a", "a + (b"]
          else pure []
  let rs = vs ++ es ++ us
  pure (length rs, length (filter not rs))

checkUnclosed :: Evaluator -> String -> IO Bool
checkUnclosed ev expr = do
  r <- try (evaluate (evRun ev env expr)) :: IO (Either ErrorCall Double)
  case r of
    Left (ErrorCall "missing ')'") -> pure True
    _ -> do
      printf "FAIL [%-26s] %s: expected \"missing ')'\"\n" (evName ev) (show expr)
      pure False

-- True if the case passed.
checkValue :: Evaluator -> (String, Double) -> IO Bool
checkValue ev (expr, expected) = do
  r <- try (evaluate (evRun ev env expr)) :: IO (Either SomeException Double)
  case r of
    Right got | nearly got expected -> pure True
              | otherwise -> do
                  printf "FAIL [%-26s] %-16s = %g, expected %g\n" (evName ev) (show expr) got expected
                  pure False
    Left e -> do
      printf "FAIL [%-26s] %-16s threw: %s\n" (evName ev) (show expr) (show e)
      pure False

-- True if the error case correctly raised.
checkError :: Evaluator -> String -> IO Bool
checkError ev expr = do
  r <- try (evaluate (evRun ev env expr)) :: IO (Either SomeException Double)
  case r of
    Left _ -> pure True
    Right got -> do
      printf "FAIL [%-26s] %-16s should have raised (got %g)\n" (evName ev) (show expr) got
      pure False
