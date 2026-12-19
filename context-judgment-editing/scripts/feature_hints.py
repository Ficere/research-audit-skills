#!/usr/bin/env python3
"""Deterministic surface-feature hints for flagged expressions.

IMPORTANT: hints describe FORM only. They never decide whether a candidate is an
editing problem. The verdict is always contextual and is made by the Skill agent
(see reference/decision_rubric.md).
"""
from __future__ import annotations

import re

PATTERNS = [
    ("ORDINAL_START", "段首/句首序数", r"(?:^|[。！？；\n])\s*(?:第[一二三四五六七八九十]|其[一二三四五六七八九十]|首先|其次|再次|再次|最后|一是|二是|三是|1[.、)）]|（[一二三四五六七八九十]）)"),
    ("ORDINAL_INLINE", "段内序数枚举", r"(?:其[一二三四五六七八九十]|第[一二三四五六七八九十][，,、]?|首先|其次|最后|一是|二是|三是)"),
    ("EMPHASIS", "强调/提示语", r"(?:值得注意的是|需要指出的是|需要强调的是|必须强调的是|需要说明的是|不容忽视的是|尤其值得|至关重要|意义重大|重要(?:的)?(?:意义|价值|作用)|尤为关键|核心(?:在于|是)|关键在于|不可否认|显而易见|众所周知|毫无疑问|毋庸置疑|极大地|高度(?:重视|关注))"),
    ("CONNECTIVE", "连接/过渡语", r"(?:此外|同时|另外|进一步(?:地)?|不仅如此|与此同时|然而|但是|因此|因而|从而|进而|由此可见|总的来说|综上所述|总之|综上|换言之|换句话说)"),
    ("SUMMARY", "总结/收束语", r"(?:综上所述|总的来说|总而言之|由此可见|综上|总之)"),
    ("COMPARATIVE", "比较/程度排序", r"(?:(?:显著|明显|大幅|远|更|更加|进一步)(?:高于|低于|优于|强于|快于|慢于|大于|小于|好于|提升|提高|改善|增加|减少|降低|延长|缩短|差异)|显著(?:性|差异|改善|提高|增加|降低|减少)|明显(?:优于|高于|低于|改善|提高|增加))"),
    ("PARALLEL_TEMPLATE", "对举/排比模板", r"(?:不是.{0,24}?而是|不仅.{0,24}?而且|不仅.{0,24}?还|既.{0,24}?又|一方面.{0,30}?另一方面|不论.{0,20}?都)"),
    ("HEDGE", "限定/缓和语", r"(?:可能|或许|也许|在一定程度上|相对(?:而言)?|倾向于|似乎|提示|表明|暗示|有待|尚需|仍需)"),
    ("CLAIM_VERB", "结论/断言动词", r"(?:证明|表明|显示|揭示|说明|证实|意味着|奠定|提供.{0,8}?(?:依据|支撑|参考|基础)|为.{0,10}?提供)"),
    ("SCOPE_CONDITION", "条件/适用范围", r"(?:在.{0,24}?(?:患者|人群|样本|条件|情况下|范围内|背景下|方面)|仅(?:限|适用|针对|在)|限于|对于.{0,16}?(?:而言|来说)|当.{0,16}?时)"),
    ("CAUSAL", "因果/归因", r"(?:由于|因为|导致|使得|因而|从而|进而|归因于|与.{0,16}?相关|随.{0,12}?增加|随.{0,12}?减少)"),
    ("VALUE", "价值/评价性表述", r"(?:具有.{0,12}?(?:重要|显著|深远|广阔).{0,6}?(?:意义|价值|前景)|提供.{0,8}?参考|奠定.{0,8}?基础|填补.{0,8}?空白|推动.{0,8}?发展)"),
]

COMPILED = [(code, label, re.compile(pat)) for code, label, pat in PATTERNS]


def hints(text: str) -> list[dict]:
    """Return [{code, label, match}] for surface patterns present in text."""
    text = text or ""
    out = []
    seen = set()
    for code, label, rx in COMPILED:
        m = rx.search(text)
        if m and code not in seen:
            seen.add(code)
            out.append({"code": code, "label": label, "match": m.group(0)[:40]})
    return out


def hint_codes(text: str) -> list[str]:
    return [h["code"] for h in hints(text)]


if __name__ == "__main__":
    import sys

    for s in sys.argv[1:]:
        print(s, "->", hint_codes(s))
