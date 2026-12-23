"""Tolerant parsers that turn pasted kit / weapon / set description text
(KQM-style talent tables, weapon passives, set bonuses) into structured data.

Two entry points:
  parse_kit_text(text)    -> {label: multiplier_fraction}
  parse_effect_text(text) -> [ {stat, value, note}, ... ]
"""
from __future__ import annotations

import re

# "1-Hit DMG 53.1%", "Skill DMG: 192.3%", "Blood Blossom DMG 135.6% x1"
_KIT_LINE = re.compile(
    r"^\s*(?P<label>[A-Za-z0-9][A-Za-z0-9 \-'()/]*?)\s*[:\-]?\s*"
    r"(?P<mult>\d+(?:\.\d+)?)\s*%\s*(?:[x×]\s*(?P<count>\d+))?\s*$"
)
# skip pure table headers / level rows
_SKIP = re.compile(r"^(lv|level|talent|no\.?|#|\s)*$", re.I)

_ELEMENT_WORDS = {
    "pyro": "pyro", "hydro": "hydro", "anemo": "anemo", "electro": "electro",
    "cryo": "cryo", "geo": "geo", "dendro": "dendro", "physical": "physical",
}
_STAT_WORDS = {
    "max hp": "hp%", "hp": "hp%", "max atk": "atk%", "atk": "atk%",
    "attack": "atk%", "def": "def%", "defense": "def%",
    "elemental mastery": "em", "energy recharge": "er",
    "crit rate": "cr", "crit dmg": "cd", "crit dmg bonus": "cd",
    "healing bonus": "healing%", "shield strength": "shield%",
}
_REACTION_WORDS = {
    "vaporize": "vaporize", "vape": "vaporize", "melt": "melt",
    "overload": "overload", "overloaded": "overload",
    "electro-charged": "electrocharged",
    "electro charged": "electrocharged", "superconduct": "superconduct",
    "swirl": "swirl", "shattered": "shattered", "bloom": "bloom",
    "hyperbloom": "hyperbloom", "burgeon": "burgeon", "burning": "burning",
    "aggravate": "aggravate", "spread": "spread",
}
_TYPE_WORDS = {
    "normal attack": "na_dmg%", "charged attack": "ca_dmg%",
    "plunge": "plunge_dmg%", "plunge attack": "plunge_dmg%",
    "elemental skill": "skill_dmg%", "skill": "skill_dmg%",
    "elemental burst": "burst_dmg%", "burst": "burst_dmg%",
}


def parse_kit_text(text: str) -> dict:
    """Parse pasted talent-description lines into {label: multiplier fraction}.

    Handles lines like:
        1-Hit DMG 53.1%
        Charged Attack DMG: 135.6%
        Blood Blossom DMG 135.6% x1
    Lines that do not end in a percentage are ignored.
    """
    out: dict[str, float] = {}
    for line in text.splitlines():
        if _SKIP.match(line):
            continue
        m = _KIT_LINE.match(line)
        if not m:
            continue
        label = m.group("label").strip(" :-")
        low = label.lower()
        if not label or ("dmg" not in low and "charged attack" not in low):
            # keep damage lines only; other lines are ignored
            continue
        mult = float(m.group("mult")) / 100.0
        count = int(m.group("count") or 1)
        out[label] = out.get(label, 0.0) + mult * count
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


_STAT_WORDS_ALL = {
    "max hp": "hp%", "hp": "hp%", "max atk": "atk%", "atk": "atk%",
    "attack": "atk%", "def": "def%", "defense": "def%",
    "elemental mastery": "em", "energy recharge": "er",
    "crit rate": "cr", "crit dmg": "cd", "crit dmg bonus": "cd",
    "healing bonus": "healing%", "shield strength": "shield%",
}
_STAT_WORDS_RE = r"(max\s+hp|max\s+atk|hp|atk|attack|defense|def|elemental\s+mastery|energy\s+recharge|crit\s+rate|crit\s+dmg(?:\s+bonus)?|healing\s+bonus|shield\s+strength)"
_ELEM_RE = r"(pyro|hydro|anemo|electro|cryo|geo|dendro|physical|all)"


def parse_effect_text(text: str) -> list[dict]:
    """Extract simple stat effects from passive / set-bonus description text.

    Recognised patterns (case-insensitive), both "X +20%" and "+20% X" orders:
        HP / ATK / DEF / ER / CR / CD / EM / Healing / Shield buffs
        <Element> DMG Bonus (e.g. Pyro DMG Bonus) and All DMG
        reaction DMG (Overloaded, Vaporize, Swirl, ...)
        Normal/Charged Attack, Elemental Skill/Burst DMG
        "Elemental Burst DMG by X% of Energy Recharge" -> burst_dmg_from_er
        "ATK Bonus based on/increased by X% of Max HP" -> atk_from_hp
        "ATK increased by X% of Energy Recharge"        -> atk_from_er
    Conditional effects are only picked up when unconditional; anything else
    is skipped (use the structured `effects:` field for those).
    """
    out: list[dict] = []
    t = text

    def add_stat(word: str, raw: float, has_pct: bool, note: str) -> None:
        stat = _STAT_WORDS_ALL.get(_norm(word))
        if stat is None:
            return
        if stat == "em" or not has_pct:
            out.append({"stat": "em" if stat == "em" else stat.replace("%", ""),
                        "value": raw, "note": note})
        else:
            out.append({"stat": stat, "value": raw / 100.0, "note": note})

    # --- special derived passives ---
    for m in re.finditer(r"elemental\s+burst\s+dmg\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s*energy\s+recharge", t, re.I):
        out.append({"stat": "burst_dmg_from_er", "value": float(m.group(1)) / 100.0,
                    "note": "text: burst DMG from ER"})
    for m in re.finditer(r"atk(?:\s+bonus)?\s+(?:is\s+)?(?:increased\s+by|based\s+on)\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+wielder'?s\s+)?max\s*hp", t, re.I):
        out.append({"stat": "atk_from_hp", "value": float(m.group(1)) / 100.0,
                    "note": "text: ATK from Max HP"})
    for m in re.finditer(r"atk\s+(?:is\s+)?increased\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s*(?:energy\s+recharge|er)\b", t, re.I):
        out.append({"stat": "atk_from_er", "value": float(m.group(1)) / 100.0,
                    "note": "text: ATK from ER"})

    # --- enemy RES shred: "Decreases opponent's Pyro RES by 40%" / "...Elemental RES ... by 40%" ---
    for m in re.finditer(
        r"decreas\w*[^.]*?(?:(pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\s+)?res[^.]*?by\s+(\d+(?:\.\d+)?)\s*%",
        t, re.I,
    ):
        elem = (m.group(1) or "").lower()
        stat = f"enemy_res_shred:{elem}" if elem else "enemy_res_shred"
        out.append({"stat": stat, "value": float(m.group(2)) / 100.0,
                    "scope": "enemy", "note": "text: RES shred"})
    # reversed order: "...Dendro RES will be decreased by 30%"
    for m in re.finditer(
        r"(?:(pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\s+)?res[^.]*?(?:decreas\w*|reduc\w*)\s+by\s+(\d+(?:\.\d+)?)\s*%",
        t, re.I,
    ):
        elem = (m.group(1) or "").lower()
        stat = f"enemy_res_shred:{elem}" if elem else "enemy_res_shred"
        out.append({"stat": stat, "value": float(m.group(2)) / 100.0,
                    "scope": "enemy", "note": "text: RES shred"})

    # --- elemental DMG bonuses ---
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%\s*" + _ELEM_RE + r"\s+dmg(?:\s+bonus)?\b", t, re.I):
        out.append({"stat": f"{m.group(2).lower()}_dmg%",
                    "value": float(m.group(1)) / 100.0, "note": "text: DMG bonus"})
    for m in re.finditer(_ELEM_RE + r"\s+dmg(?:\s+bonus)?\s+(?:is\s+)?(?:increas\w*\s+)?by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):
        out.append({"stat": f"{m.group(1).lower()}_dmg%",
                    "value": float(m.group(2)) / 100.0, "note": "text: DMG bonus"})
    # "All DMG" / "DMG increased by X%" without element -> all_dmg%
    for m in re.finditer(r"(?:\+(\d+(?:\.\d+)?)\s*%\s*((?:crit)\s+)?dmg(?:\s+bonus)?\b|((?:crit)\s+)?dmg(?:\s+bonus)?\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%)", t, re.I):
        if m.group(2) or m.group(3):
            continue  # CRIT DMG is handled by the stat-buff patterns, not all_dmg%
        raw = float(m.group(1) or m.group(4))
        out.append({"stat": "all_dmg%", "value": raw / 100.0, "note": "text: DMG bonus"})

    # --- reaction & typed DMG: "increases Overloaded, Burning and Burgeon DMG by 40%" ---
    for m in re.finditer(
        r"increas\w*\s+([A-Za-z][^.]*?)\s+dmg\s+by\s+(\d+(?:\.\d+)?)\s*%",
        t, re.I,
    ):
        names = re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+|\s*/\s*", m.group(1).lower())
        val = float(m.group(2)) / 100.0
        for n in names:
            n = _norm(n)
            if n in _REACTION_WORDS:
                out.append({"stat": f"{_REACTION_WORDS[n]}_dmg%", "value": val,
                            "note": "text: reaction DMG"})
            elif n in _TYPE_WORDS:
                out.append({"stat": _TYPE_WORDS[n], "value": val,
                            "note": "text: typed DMG"})

    # --- plain stat buffs, word-first: "HP increased by 20%", "Elemental Mastery +165", "CRIT Rate +3.9%" ---
    for m in re.finditer(_STAT_WORDS_RE + r"\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):
        add_stat(m.group(1), float(m.group(2)), True, "text: stat buff")
    for m in re.finditer(_STAT_WORDS_RE + r"\s*\+\s*(\d+(?:\.\d+)?)\s*%?", t, re.I):
        add_stat(m.group(1), float(m.group(2)), True, "text: stat buff")
    # --- plain stat buffs, number-first: "+20% HP", "+6.48% Energy Recharge", "+165 EM" ---
    for m in re.finditer(r"\+\s*(\d+(?:\.\d+)?)\s*%\s*" + _STAT_WORDS_RE + r"\b", t, re.I):
        add_stat(m.group(2), float(m.group(1)), True, "text: stat buff")
    for m in re.finditer(r"\+\s*(\d+(?:\.\d+)?)\s*(elemental\s+mastery|hp|atk|def)\b", t, re.I):
        word = _norm(m.group(2))
        stat = _STAT_WORDS_ALL.get(word, word)
        out.append({"stat": "em" if stat == "em" else stat.replace("%", ""),
                    "value": float(m.group(1)), "note": "text: flat stat"})

    _attach_durations(t, out)
    return out


def _attach_durations(t: str, out: list[dict]) -> None:
    """Attach 'duration' (seconds) to effects whose sentence says 'for Ns'."""
    for seg in re.split(r"(?<=[.!?])\s+", t):
        m = re.search(r"for\s+(\d+(?:\.\d+)?)\s*s\b", seg, re.I)
        if not m:
            continue
        dur = float(m.group(1))
        for e in out:
            if "duration" in e:
                continue
            v = e["value"]
            if f"{v * 100:g}%" in seg or f"{v:g}%" in seg or f"{v:g}" in seg:
                e["duration"] = dur
