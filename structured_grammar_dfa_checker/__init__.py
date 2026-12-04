"""Structured Grammar DFA Checker: JSON-Schema/regex to DFA constrained decoding masks."""
from .core import (
    CompiledDFA,
    GrammarCompileError,
    GrammarCompiler,
    TokenMaskResult,
    schema_to_regex,
)
__version__ = "0.1.0"
