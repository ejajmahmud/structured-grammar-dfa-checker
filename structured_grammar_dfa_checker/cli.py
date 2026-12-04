"""CLI entrypoint for Structured Grammar DFA Checker."""
import argparse
import json
from typing import List, Optional
from .core import GrammarCompileError, GrammarCompiler


_DEFAULT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok", "error"]},
        "count": {"type": "integer"},
    },
    "required": ["status", "count"],
}
_DEFAULT_VOCAB = ['"ok"', '"error"', '"warn"', ',', '}', '42']


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compile JSON-Schema/regex to DFA and mask next tokens.")
    parser.add_argument("--pattern", type=str, default=None, help="Regex pattern instead of schema")
    parser.add_argument("--schema-json", type=str, default=None, help="JSON-Schema string")
    parser.add_argument("--prefix", type=str, default='{"status":', help="Current decoded prefix")
    parser.add_argument("--vocab-json", type=str, default=None, help="JSON list of candidate tokens")
    args = parser.parse_args(argv)

    try:
        if args.pattern is not None:
            dfa = GrammarCompiler.from_regex(args.pattern)
        else:
            schema = json.loads(args.schema_json) if args.schema_json else _DEFAULT_SCHEMA
            dfa = GrammarCompiler.from_json_schema(schema)
        vocab = json.loads(args.vocab_json) if args.vocab_json else _DEFAULT_VOCAB
        res = dfa.allowed_next_tokens(args.prefix, vocab)
        print(json.dumps({
            "ok": True,
            "prefix_valid": res.prefix_valid,
            "eos_allowed": res.eos_allowed,
            "allowed_tokens": res.allowed_tokens,
            "mask": res.mask,
        }, indent=2))
        return 0
    except (GrammarCompileError, json.JSONDecodeError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
