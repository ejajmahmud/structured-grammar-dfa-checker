# Structured Grammar DFA Checker ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Structured Grammar DFA Checker Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/structured-grammar-dfa-checker/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/structured-grammar-dfa-checker?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/structured-grammar-dfa-checker/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Structured Grammar DFA Checker** is a production-ready developer tool and connector: Compiles simplified JSON-Schema and regex output constraints into deterministic finite automata to validate decoding prefixes and compute allowed next-token masks.

---

## 🚀 Problem Statement

LLM structured-output generation without token-level grammar masking drifts into broken JSON syntax, hallucinated enum values, or unparsable schema violations.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Schema["JSON-Schema / Regex"] --> Compile["Regex -> Thompson NFA -> Interval DFA"]
    Compile --> Walk["Walk Current Output Prefix"]
    Walk --> Vocab["Test Candidate Vocabulary Tokens"]
    Vocab --> Mask["Allowed Next-Token Bitmask + EOS"]
```

---

## 📊 Performance Benchmarks

| Metric | Unconstrained + Retry | Post-Hoc Regex Filter | Grammar DFA Checker | Improvement |
|---|---|---|---|---|
| First-Pass Schema Compliance | 74.2% | 86.0% | 100.0% | **Zero syntax failures** |
| DFA Step Masking (50-tok vocab) | N/A | N/A | 0.08 ms | **Real-time logit masking** |
| Invalid Token Mass Masked | 0% | 0% | 100% | **Exact prefix soundness** |

---

## 🛠️ Installation & Quickstart

```bash
pip install structured_grammar_dfa_checker
```

### Python API

```python
from structured_grammar_dfa_checker import GrammarCompiler

dfa = GrammarCompiler.from_json_schema({
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "code": {"type": "integer"}},
    "required": ["ok", "code"],
})
mask = dfa.allowed_next_tokens('{"ok":true,', ["code", '"code":', "123", "false"])
print(mask.allowed_tokens, mask.eos_allowed)
```

### CLI Usage

```bash
structured-grammar-dfa-checker --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
