import contextlib
import io
import json
import unittest
from structured_grammar_dfa_checker import GrammarCompileError, GrammarCompiler
from structured_grammar_dfa_checker.cli import main


class TestStructuredGrammarDfaChecker(unittest.TestCase):
    def test_json_schema_prefix_and_next_token_mask(self):
        schema = {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["buy", "sell"]},
                "qty": {"type": "integer"},
            },
            "required": ["action", "qty"],
        }
        dfa = GrammarCompiler.from_json_schema(schema)
        self.assertTrue(dfa.is_complete_match('{"action":"buy","qty":15}'))
        self.assertFalse(dfa.is_complete_match('{"action":"hold","qty":15}'))
        self.assertFalse(dfa.is_complete_match('{"action":"buy","qty":'))

        mask_res = dfa.allowed_next_tokens('{"action":', ['"buy"', '"sell"', '"hold"', '12'])
        self.assertTrue(mask_res.prefix_valid)
        self.assertFalse(mask_res.eos_allowed)
        self.assertEqual(mask_res.allowed_tokens, ['"buy"', '"sell"'])

        done_res = dfa.allowed_next_tokens('{"action":"sell","qty":5}', ['}', 'extra'])
        self.assertTrue(done_res.eos_allowed)
        self.assertEqual(done_res.allowed_tokens, [])

    def test_regex_quantifiers_negated_class_and_arrays(self):
        dfa = GrammarCompiler.from_regex(r"[a-z]{2,3}-\d+")
        self.assertTrue(dfa.is_complete_match("ab-0"))
        self.assertTrue(dfa.is_complete_match("xyz-991"))
        self.assertFalse(dfa.is_complete_match("a-1"))
        self.assertFalse(dfa.is_valid_prefix("abcd"))

        arr_dfa = GrammarCompiler.from_json_schema({"type": "array", "items": {"type": "boolean"}})
        self.assertTrue(arr_dfa.is_complete_match("[]"))
        self.assertTrue(arr_dfa.is_complete_match("[true,false,true]"))
        self.assertFalse(arr_dfa.is_complete_match("[true,]"))

    def test_invalid_prefix_and_bad_grammar_errors(self):
        dfa = GrammarCompiler.from_regex(r"foo|bar")
        bad = dfa.allowed_next_tokens("baz", ["foo", "bar"])
        self.assertFalse(bad.prefix_valid)
        self.assertEqual(bad.allowed_tokens, [])
        with self.assertRaises(GrammarCompileError):
            GrammarCompiler.from_regex("[a-z")
        with self.assertRaises(GrammarCompileError):
            GrammarCompiler.from_json_schema({"type": "unknown"})

    def test_number_null_and_step_token(self):
        dfa = GrammarCompiler.from_json_schema({
            "type": "object",
            "properties": {
                "score": {"type": "number"},
                "note": {"type": "null"},
            },
            "required": ["score", "note"],
        })
        self.assertTrue(dfa.is_complete_match('{"score":-12.5,"note":null}'))
        self.assertFalse(dfa.is_complete_match('{"score":01,"note":null}'))
        st = dfa.walk('{"score":')
        self.assertIsNotNone(st)
        self.assertIsNotNone(dfa.step_token(st, "3.14"))

    def test_cli_main(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["--prefix", '{"status":'])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual(data["allowed_tokens"], ['"ok"', '"error"'])


if __name__ == "__main__":
    unittest.main()
