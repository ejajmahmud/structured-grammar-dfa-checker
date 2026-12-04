"""Pure-Python regex & simplified JSON-Schema -> NFA -> interval DFA compiler."""
import re
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple


class GrammarCompileError(ValueError):
    """Raised when regex syntax or JSON-Schema constraint is unsupported or invalid."""


Interval = Tuple[int, int]  # inclusive Unicode codepoint [lo, hi]
MAX_CODEPOINT = 0x10FFFF


# --- Regex AST ---
class _Node:
    pass


@dataclass(frozen=True)
class _Empty(_Node):
    pass


@dataclass(frozen=True)
class _CharClass(_Node):
    intervals: Tuple[Interval, ...]


@dataclass(frozen=True)
class _Concat(_Node):
    parts: Tuple[_Node, ...]


@dataclass(frozen=True)
class _Alt(_Node):
    options: Tuple[_Node, ...]


@dataclass(frozen=True)
class _Repeat(_Node):
    child: _Node
    min_rep: int
    max_rep: Optional[int]


def _normalize_intervals(intervals: Sequence[Interval]) -> Tuple[Interval, ...]:
    if not intervals:
        return ()
    pts = sorted(intervals)
    merged: List[Interval] = [pts[0]]
    for lo, hi in pts[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi + 1:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))
    return tuple(merged)


def _negate_intervals(intervals: Sequence[Interval]) -> Tuple[Interval, ...]:
    norm = _normalize_intervals(intervals)
    out: List[Interval] = []
    cur = 0
    for lo, hi in norm:
        if cur < lo:
            out.append((cur, lo - 1))
        cur = hi + 1
    if cur <= MAX_CODEPOINT:
        out.append((cur, MAX_CODEPOINT))
    return tuple(out)


class _RegexParser:
    def __init__(self, pattern: str) -> None:
        self.pattern = pattern
        self.pos = 0
        self.n = len(pattern)

    def parse(self) -> _Node:
        node = self._parse_alt()
        if self.pos != self.n:
            raise GrammarCompileError(f"Unexpected token at position {self.pos}")
        return node

    def _parse_alt(self) -> _Node:
        opts = [self._parse_concat()]
        while self.pos < self.n and self.pattern[self.pos] == "|":
            self.pos += 1
            opts.append(self._parse_concat())
        return opts[0] if len(opts) == 1 else _Alt(tuple(opts))

    def _parse_concat(self) -> _Node:
        parts: List[_Node] = []
        while self.pos < self.n and self.pattern[self.pos] not in "|)":
            parts.append(self._parse_repeat())
        if not parts:
            return _Empty()
        return parts[0] if len(parts) == 1 else _Concat(tuple(parts))

    def _parse_repeat(self) -> _Node:
        atom = self._parse_atom()
        while self.pos < self.n and self.pattern[self.pos] in "*+?{":
            ch = self.pattern[self.pos]
            if ch == "*":
                self.pos += 1
                atom = _Repeat(atom, 0, None)
            elif ch == "+":
                self.pos += 1
                atom = _Repeat(atom, 1, None)
            elif ch == "?":
                self.pos += 1
                atom = _Repeat(atom, 0, 1)
            elif ch == "{":
                m = re.match(r"\{(\d+)(?:,(\d*))?\}", self.pattern[self.pos :])
                if not m:
                    raise GrammarCompileError(f"Invalid quantifier at position {self.pos}")
                self.pos += len(m.group(0))
                min_r = int(m.group(1))
                max_r: Optional[int]
                if m.group(2) is None:
                    max_r = min_r
                elif m.group(2) == "":
                    max_r = None
                else:
                    max_r = int(m.group(2))
                    if max_r < min_r:
                        raise GrammarCompileError("Quantifier max < min")
                atom = _Repeat(atom, min_r, max_r)
        return atom

    def _parse_escape(self) -> Tuple[Interval, ...]:
        if self.pos >= self.n:
            raise GrammarCompileError("Trailing backslash")
        ch = self.pattern[self.pos]
        self.pos += 1
        if ch == "d":
            return ((ord("0"), ord("9")),)
        if ch == "w":
            return _normalize_intervals([
                (ord("0"), ord("9")),
                (ord("A"), ord("Z")),
                (ord("_"), ord("_")),
                (ord("a"), ord("z")),
            ])
        if ch == "s":
            return _normalize_intervals([
                (ord(" "), ord(" ")),
                (ord("\t"), ord("\t")),
                (ord("\n"), ord("\n")),
                (ord("\r"), ord("\r")),
            ])
        return ((ord(ch), ord(ch)),)

    def _parse_atom(self) -> _Node:
        ch = self.pattern[self.pos]
        if ch in "*+?{":
            raise GrammarCompileError(f"Nothing to repeat at position {self.pos}")
        if ch == "(":
            self.pos += 1
            if self.pattern[self.pos : self.pos + 2] == "?:":
                self.pos += 2
            inner = self._parse_alt()
            if self.pos >= self.n or self.pattern[self.pos] != ")":
                raise GrammarCompileError("Unclosed group '('")
            self.pos += 1
            return inner
        if ch == "[":
            return self._parse_char_class()
        if ch == ".":
            self.pos += 1
            return _CharClass(_negate_intervals([(ord("\n"), ord("\n"))]))
        if ch == "\\":
            self.pos += 1
            return _CharClass(self._parse_escape())
        self.pos += 1
        return _CharClass(((ord(ch), ord(ch)),))

    def _parse_char_class(self) -> _Node:
        self.pos += 1  # skip '['
        negate = False
        if self.pos < self.n and self.pattern[self.pos] == "^":
            negate = True
            self.pos += 1
        intervals: List[Interval] = []
        first = True
        while self.pos < self.n:
            ch = self.pattern[self.pos]
            if ch == "]" and not first:
                self.pos += 1
                norm = _normalize_intervals(intervals)
                return _CharClass(_negate_intervals(norm) if negate else norm)
            first = False
            if ch == "\\":
                self.pos += 1
                esc = self._parse_escape()
                intervals.extend(esc)
                continue
            start_cp = ord(ch)
            self.pos += 1
            if self.pos + 1 < self.n and self.pattern[self.pos] == "-" and self.pattern[self.pos + 1] != "]":
                self.pos += 1
                end_ch = self.pattern[self.pos]
                self.pos += 1
                end_cp = ord(end_ch)
                if end_cp < start_cp:
                    raise GrammarCompileError("Invalid character range in [...]")
                intervals.append((start_cp, end_cp))
            else:
                intervals.append((start_cp, start_cp))
        raise GrammarCompileError("Unclosed character class '['")


# --- Thompson NFA ---
class _NFA:
    def __init__(self) -> None:
        self.eps: Dict[int, List[int]] = {}
        self.trans: Dict[int, List[Tuple[Tuple[Interval, ...], int]]] = {}
        self.next_id = 0

    def new_state(self) -> int:
        sid = self.next_id
        self.next_id += 1
        self.eps[sid] = []
        self.trans[sid] = []
        return sid

    def compile_node(self, node: _Node) -> Tuple[int, int]:
        if isinstance(node, _Empty):
            s = self.new_state()
            e = self.new_state()
            self.eps[s].append(e)
            return s, e
        if isinstance(node, _CharClass):
            s = self.new_state()
            e = self.new_state()
            self.trans[s].append((node.intervals, e))
            return s, e
        if isinstance(node, _Concat):
            if not node.parts:
                return self.compile_node(_Empty())
            s, prev_end = self.compile_node(node.parts[0])
            for p in node.parts[1:]:
                ps, pe = self.compile_node(p)
                self.eps[prev_end].append(ps)
                prev_end = pe
            return s, prev_end
        if isinstance(node, _Alt):
            s = self.new_state()
            e = self.new_state()
            for opt in node.options:
                os_, oe = self.compile_node(opt)
                self.eps[s].append(os_)
                self.eps[oe].append(e)
            return s, e
        if isinstance(node, _Repeat):
            parts: List[Tuple[int, int]] = []
            for _ in range(node.min_rep):
                parts.append(self.compile_node(node.child))
            if node.max_rep is None:
                loop_s = self.new_state()
                loop_e = self.new_state()
                cs, ce = self.compile_node(node.child)
                self.eps[loop_s].extend([cs, loop_e])
                self.eps[ce].extend([cs, loop_e])
                parts.append((loop_s, loop_e))
            else:
                for _ in range(node.max_rep - node.min_rep):
                    opt_s = self.new_state()
                    opt_e = self.new_state()
                    cs, ce = self.compile_node(node.child)
                    self.eps[opt_s].extend([cs, opt_e])
                    self.eps[ce].append(opt_e)
                    parts.append((opt_s, opt_e))
            if not parts:
                return self.compile_node(_Empty())
            s, prev_end = parts[0]
            for ps, pe in parts[1:]:
                self.eps[prev_end].append(ps)
                prev_end = pe
            return s, prev_end
        raise GrammarCompileError("Unsupported regex AST node")


@dataclass(frozen=True)
class TokenMaskResult:
    prefix_valid: bool
    current_state: Optional[int]
    eos_allowed: bool
    allowed_tokens: List[str]
    mask: List[bool]


class CompiledDFA:
    """Deterministic finite automaton with interval transitions for token-masking."""

    def __init__(
        self,
        start_state: int,
        accept_states: FrozenSet[int],
        transitions: Dict[int, List[Tuple[int, int, int]]],
    ) -> None:
        self.start_state = start_state
        self.accept_states = accept_states
        # transitions[state] = sorted list of (lo_cp, hi_cp, target_state)
        self.transitions = transitions

    def step_char(self, state: int, ch: str) -> Optional[int]:
        cp = ord(ch)
        for lo, hi, target in self.transitions.get(state, ()):
            if lo <= cp <= hi:
                return target
            if lo > cp:
                break
        return None

    def step_token(self, state: int, token: str) -> Optional[int]:
        cur: Optional[int] = state
        for ch in token:
            if cur is None:
                return None
            cur = self.step_char(cur, ch)
        return cur

    def walk(self, text: str) -> Optional[int]:
        return self.step_token(self.start_state, text)

    def is_valid_prefix(self, text: str) -> bool:
        return self.walk(text) is not None

    def is_complete_match(self, text: str) -> bool:
        st = self.walk(text)
        return st is not None and st in self.accept_states

    def allowed_next_tokens(self, prefix: str, vocabulary: Sequence[str]) -> TokenMaskResult:
        state = self.walk(prefix)
        if state is None:
            return TokenMaskResult(
                prefix_valid=False,
                current_state=None,
                eos_allowed=False,
                allowed_tokens=[],
                mask=[False] * len(vocabulary),
            )
        mask: List[bool] = []
        allowed: List[str] = []
        for tok in vocabulary:
            ok = self.step_token(state, tok) is not None
            mask.append(ok)
            if ok:
                allowed.append(tok)
        return TokenMaskResult(
            prefix_valid=True,
            current_state=state,
            eos_allowed=(state in self.accept_states),
            allowed_tokens=allowed,
            mask=mask,
        )


def _escape_regex_literal(text: str) -> str:
    return re.escape(text)


def schema_to_regex(schema: Dict[str, Any]) -> str:
    """Converts a simplified JSON-Schema dict into a compact strict JSON regex."""
    if not isinstance(schema, dict):
        raise GrammarCompileError("JSON Schema must be a dict")

    if "enum" in schema:
        vals = schema["enum"]
        if not vals:
            raise GrammarCompileError("enum must be non-empty")
        opts: List[str] = []
        for v in vals:
            if isinstance(v, bool):
                opts.append("true" if v else "false")
            elif v is None:
                opts.append("null")
            elif isinstance(v, (int, float)):
                opts.append(_escape_regex_literal(str(v)))
            elif isinstance(v, str):
                opts.append('"' + _escape_regex_literal(v) + '"')
            else:
                raise GrammarCompileError("Unsupported enum value type")
        return "(?:" + "|".join(opts) + ")"

    stype = schema.get("type")
    if stype == "string":
        pat = schema.get("pattern")
        if pat is not None:
            return '"' + f"(?:{pat})" + '"'
        return r'"[^"\\]*"'
    if stype == "integer":
        return r"-?(?:0|[1-9][0-9]*)"
    if stype == "number":
        return r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?"
    if stype == "boolean":
        return "(?:true|false)"
    if stype == "null":
        return "null"
    if stype == "array":
        items = schema.get("items")
        if not isinstance(items, dict):
            raise GrammarCompileError("array schema requires an 'items' dict")
        item_rx = schema_to_regex(items)
        return r"\[" + f"(?:{item_rx}(?:,{item_rx})*)?" + r"\]"
    if stype == "object":
        props = schema.get("properties", {})
        if not isinstance(props, dict) or not props:
            return r"\{\}"
        required = set(schema.get("required", list(props.keys())))
        missing = required - set(props.keys())
        if missing:
            raise GrammarCompileError(f"Required properties missing from schema: {sorted(missing)}")
        ordered_keys = list(props.keys())
        if not all(k in required for k in ordered_keys):
            raise GrammarCompileError("Simplified DFA compiler requires all listed object properties to be required")
        fields: List[str] = []
        for k in ordered_keys:
            val_rx = schema_to_regex(props[k])
            fields.append('"' + _escape_regex_literal(k) + '":' + val_rx)
        return r"\{" + ",".join(fields) + r"\}"

    raise GrammarCompileError(f"Unsupported JSON-Schema type: {stype}")


class GrammarCompiler:
    """Compiles regex or simplified JSON-Schema constraints into a CompiledDFA."""

    @staticmethod
    def from_regex(pattern: str) -> CompiledDFA:
        if pattern == "":
            ast: _Node = _Empty()
        else:
            ast = _RegexParser(pattern).parse()

        nfa = _NFA()
        start_nfa, accept_nfa = nfa.compile_node(ast)

        def eps_closure(states: Set[int]) -> FrozenSet[int]:
            stack = list(states)
            closure = set(states)
            while stack:
                s = stack.pop()
                for nxt in nfa.eps[s]:
                    if nxt not in closure:
                        closure.add(nxt)
                        stack.append(nxt)
            return frozenset(closure)

        # Subset construction with disjoint interval splitting
        start_set = eps_closure({start_nfa})
        state_ids: Dict[FrozenSet[int], int] = {start_set: 0}
        queue: List[FrozenSet[int]] = [start_set]
        accept_dfa: Set[int] = set()
        dfa_trans: Dict[int, List[Tuple[int, int, int]]] = {}

        while queue:
            cur_set = queue.pop(0)
            cur_id = state_ids[cur_set]
            if accept_nfa in cur_set:
                accept_dfa.add(cur_id)

            raw_edges: List[Tuple[int, int, int]] = []
            boundaries: Set[int] = set()
            for ns in cur_set:
                for ivs, target in nfa.trans[ns]:
                    for lo, hi in ivs:
                        raw_edges.append((lo, hi, target))
                        boundaries.add(lo)
                        boundaries.add(hi + 1)

            if not raw_edges:
                dfa_trans[cur_id] = []
                continue

            pts = sorted(boundaries)
            merged_trans: List[Tuple[int, int, int]] = []
            for i in range(len(pts) - 1):
                seg_lo = pts[i]
                seg_hi = pts[i + 1] - 1
                if seg_lo > seg_hi:
                    continue
                targets = {t for (lo, hi, t) in raw_edges if lo <= seg_lo and seg_hi <= hi}
                if not targets:
                    continue
                nxt_set = eps_closure(targets)
                if nxt_set not in state_ids:
                    state_ids[nxt_set] = len(state_ids)
                    queue.append(nxt_set)
                nxt_id = state_ids[nxt_set]
                if merged_trans and merged_trans[-1][2] == nxt_id and merged_trans[-1][1] + 1 == seg_lo:
                    prev_lo, _, _ = merged_trans[-1]
                    merged_trans[-1] = (prev_lo, seg_hi, nxt_id)
                else:
                    merged_trans.append((seg_lo, seg_hi, nxt_id))
            dfa_trans[cur_id] = merged_trans

        return CompiledDFA(start_state=0, accept_states=frozenset(accept_dfa), transitions=dfa_trans)

    @classmethod
    def from_json_schema(cls, schema: Dict[str, Any]) -> CompiledDFA:
        return cls.from_regex(schema_to_regex(schema))
