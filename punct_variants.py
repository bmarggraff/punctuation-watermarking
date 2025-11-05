import re
from dataclasses import dataclass
from typing import List, Tuple, Dict

try:
    import spacy
    _NLP = spacy.load("en_core_web_sm")
except Exception:
    _NLP = None

@dataclass
class Toggle:
    start: int
    end: int
    original: str
    alternatives: List[str]
    rule: str

def _sent_spans(text: str) -> List[Tuple[int, int]]:
    if _NLP is None:
        spans = []
        start = 0
        for m in re.finditer(r'([.!?])(\s+|$)', text):
            end = m.end()
            spans.append((start, end))
            start = end
        if start < len(text):
            spans.append((start, len(text)))
        return spans
    doc = _NLP(text)
    return [(s.start_char, s.end_char) for s in doc.sents]

def _is_listy_before_cc(sentence: str, cc_idx: int) -> bool:
    left = sentence[:cc_idx]
    return left.count(",") >= 1

def _oxford_commas(text: str, span: Tuple[int, int]) -> List[Toggle]:
    s0, s1 = span
    s = text[s0:s1]
    toggles = []
    for m in re.finditer(r',\s+(and|or)\s', s):
        if _is_listy_before_cc(s, m.start()):
            start = s0 + m.start()
            end = s0 + m.end()
            orig = text[start:end]
            alt = re.sub(r'^,\s+(and|or)\s$', r' \1 ', orig)
            toggles.append(Toggle(start, end, orig, [alt], "oxford_comma"))
    for m in re.finditer(r'\s(and|or)\s', s):
        left = s[:m.start()]
        if left.count(",") >= 2:
            start = s0 + m.start()
            end = s0 + m.end()
            orig = text[start:end]
            alt = re.sub(r'^\s(and|or)\s$', r', \1 ', orig)
            toggles.append(Toggle(start, end, orig, [alt], "oxford_comma_add"))
    return toggles

def _intro_phrase_commas(text: str, span: Tuple[int, int]) -> List[Toggle]:
    s0, s1 = span
    s = text[s0:s1]
    toggles = []
    m = re.match(r'\s*([A-Za-z0-9\'"-]+(?:\s+[A-Za-z0-9\'"-]+){0,4})(,)?\s+', s)
    if not m:
        return toggles
    phrase = m.group(1)
    has = m.group(2) is not None
    if len(phrase.split()) >= 2:
        if has:
            start = s0 + m.start(2)
            end = start + 1
            toggles.append(Toggle(start, end, ",", [""], "intro_phrase_comma_optional"))
        else:
            insert_pos = s0 + len(m.group(0)) - len(re.search(r'\s+$', m.group(0)).group(0))
            toggles.append(Toggle(insert_pos, insert_pos, "", [","], "intro_phrase_comma_optional"))
    return toggles

_CONJ_ADV = r'(however|therefore|moreover|meanwhile|instead|nonetheless|nevertheless|consequently|otherwise|thus|hence|also|then|still|accordingly|besides|furthermore|indeed|rather)'

def _conj_adv_semicolon_period(text: str, span: Tuple[int, int]) -> List[Toggle]:
    s0, s1 = span
    s = text[s0:s1]
    toggles = []
    for m in re.finditer(r';\s+' + _CONJ_ADV + r',\s', s, flags=re.IGNORECASE):
        start = s0 + m.start()
        toggles.append(Toggle(start, start+1, ";", ["."], "semicolon_or_period_with_conj_adv"))
    for m in re.finditer(r'\.\s+' + _CONJ_ADV + r',\s', s, flags=re.IGNORECASE):
        dot = s0 + m.start()
        toggles.append(Toggle(dot, dot+1, ".", [";"], "period_or_semicolon_with_conj_adv"))
    return toggles

def _colon_dash(text: str, span: Tuple[int, int]) -> List[Toggle]:
    s0, s1 = span
    s = text[s0:s1]
    toggles = []
    for m in re.finditer(r':\s+(such as|including|namely|the|a|an|this|that|these|those|i|we|he|she|they|it)\b', s, flags=re.IGNORECASE):
        start = s0 + m.start()
        toggles.append(Toggle(start, start+1, ":", ["—"], "colon_or_em_dash_intro"))
    return toggles

def _parentheticals(text: str, span: Tuple[int, int]) -> List[Toggle]:
    s0, s1 = span
    s = text[s0:s1]
    toggles = []
    for m in re.finditer(r'\(([^()]{1,200}?)\)', s):
        l = s0 + m.start(); r = s0 + m.end(); inner = m.group(1)
        toggles.append(Toggle(l, r, text[l:r], ["—"+inner+"—", ", "+inner+","], "parenthetical_style"))
    for m in re.finditer(r'—([^—]{1,200}?)—', s):
        l = s0 + m.start(); r = s0 + m.end(); inner = m.group(1)
        toggles.append(Toggle(l, r, text[l:r], ["("+inner+")", ", "+inner+","], "parenthetical_style"))
    for m in re.finditer(r',\s*([^,]{1,200}?)\s*,', s):
        inner = m.group(1).strip()
        if "(" in inner or ")" in inner or len(inner.split()) < 2:
            continue
        l = s0 + m.start(); r = s0 + m.end()
        toggles.append(Toggle(l, r, text[l:r], ["—"+inner+"—", "("+inner+")"], "parenthetical_style"))
    return toggles

def _too_optional(text: str, span: Tuple[int, int]) -> List[Toggle]:
    s0, s1 = span
    s = text[s0:s1]
    toggles = []
    m = re.search(r',\s+too(\s*[.!?])\s*$', s)
    if m:
        start = s0 + m.start()
        toggles.append(Toggle(start, start+1, ",", [""], "optional_comma_before_too"))
    return toggles

def _collect_toggles(text: str) -> List[Toggle]:
    toggles: List[Toggle] = []
    for span in _sent_spans(text):
        toggles.extend(_oxford_commas(text, span))
        toggles.extend(_intro_phrase_commas(text, span))
        toggles.extend(_conj_adv_semicolon_period(text, span))
        toggles.extend(_colon_dash(text, span))
        toggles.extend(_parentheticals(text, span))
        toggles.extend(_too_optional(text, span))
    merged = []
    seen = set()
    for t in toggles:
        key = (t.start, t.end, t.original, tuple(t.alternatives), t.rule)
        if key not in seen:
            seen.add(key); merged.append(t)
    return merged

def _non_overlapping_indices(toggles: List[Toggle]) -> List[int]:
    idxs = list(range(len(toggles)))
    idxs.sort(key=lambda i: (toggles[i].start, toggles[i].end))
    return idxs

def _next_non_overlapping(toggles: List[Toggle], order: List[int]) -> List[int]:
    starts = [toggles[i].start for i in order]
    ends = [toggles[i].end for i in order]
    nxt = [len(order)] * len(order)
    for a in range(len(order)):
        e = ends[a]; lo, hi = a + 1, len(order)
        while lo < hi:
            mid = (lo + hi) // 2
            if starts[mid] >= e: hi = mid
            else: lo = mid + 1
        nxt[a] = lo
    return nxt

def _count_combinations_no_overlap(toggles: List[Toggle]) -> int:
    if not toggles: return 1
    order = _non_overlapping_indices(toggles)
    nxt = _next_non_overlapping(toggles, order)
    dp = [0] * (len(order) + 1); dp[len(order)] = 1
    for i in range(len(order) - 1, -1, -1):
        t = toggles[order[i]]
        dp[i] = dp[i + 1] + len(t.alternatives) * dp[nxt[i]]
    return dp[0]

def _resolve_overlaps_greedily(toggles: List[Toggle]) -> List[Toggle]:
    idxs = _non_overlapping_indices(toggles)
    chosen = []; last_end = -1
    for i in idxs:
        t = toggles[i]
        if t.start >= last_end:
            chosen.append(t); last_end = t.end
    return chosen

def evaluate_punctuation_interchangeability(text: str) -> Dict:
    all_toggles = _collect_toggles(text)
    chosen = _resolve_overlaps_greedily(all_toggles)
    total_versions = _count_combinations_no_overlap(chosen)
    report = []
    for t in chosen:
        report.append({
            "span": [t.start, t.end],
            "original": t.original,
            "alternatives": t.alternatives,
            "rule": t.rule
        })
    return {
        "total_versions": total_versions,
        "toggles": report,
        "explanations": {
            "oxford_comma": "Serial list before and/or can omit comma.",
            "oxford_comma_add": "Serial list lacking Oxford comma can add it.",
            "intro_phrase_comma_optional": "Short initial adverbial/prepositional phrase can take or omit a comma.",
            "semicolon_or_period_with_conj_adv": "Independent clauses + conjunctive adverb: semicolon or period.",
            "period_or_semicolon_with_conj_adv": "Independent clauses split by period + conj. adverb can use semicolon.",
            "colon_or_em_dash_intro": "Colon introducing list/explanation can interchange with an em dash.",
            "parenthetical_style": "Parenthetical aside can use commas, parentheses, or em dashes.",
            "optional_comma_before_too": "Comma before ‘too’ at sentence end is optional."
        }
    }

if __name__ == "__main__":
    import sys, json
    text = sys.stdin.read()
    out = evaluate_punctuation_interchangeability(text)
    print(json.dumps(out, ensure_ascii=False, indent=2))
