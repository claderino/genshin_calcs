"""Tolerant parsers that turn pasted kit / weapon / set description text

(KQM-style talent tables, weapon passives, set bonuses) into structured data.



Two entry points:

  parse_kit_text(text)    -> {label: multiplier_fraction}

  parse_effect_text(text) -> [ {stat, value, note}, ... ]

"""

from __future__ import annotations



import re



# "1-Hit DMG 53.1%", "Skill DMG: 192.3%", "Blood Blossom DMG 135.6% x1", "Q Skill DMG: Melee 835.20%"

_KIT_LINE = re.compile(

    r"^\s*(?P<label>[A-Za-z0-9][A-Za-z0-9 \-'()/,:]*?)\s*[:\-]?\s*"

    r"(?P<mult>\d+(?:\.\d+)?)\s*%\s*(?:[x×*]\s*(?P<count>\d+))?\s*$"

)



# percentage lines that are buffs / shields / costs, not talent damage multipliers

_KIT_EXCLUDE = re.compile(

    r"dmg\s+absorption|dmg\s+bonus|dmg\s+increase|damage\s+reduction|stamina\s+drain|"

    r"conversion\s+ratio|healing|energy|\bcd\b",

    re.I,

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

        label = m.group("label").strip(" :-,")

        if _KIT_EXCLUDE.search(label):

            continue

        low = label.lower()

        if not label or ("dmg" not in low and "charged attack" not in low):

            # keep damage lines only; other lines are ignored

            continue

        mult = float(m.group("mult")) / 100.0

        count = int(m.group("count") or 1)

        out[label] = out.get(label, 0.0) + mult * count

    return out





_INF_ELEM = r"(pyro|hydro|anemo|electro|cryo|geo|dendro)"

_INF_TRIGGER = (r"(?:convert\w*|infus\w*|imbu\w*|transform\w*|dealt|deal\w*|"

                r"become\w*|replac\w+|gain\w+|acquir\w*)")

# <trigger> ... [Nightsoul-aligned] [AoE] <elem> DMG/infused, or "with/as/into/to ... <elem>";

# also matches element-before-word phrasings like "gains a Hydro infusion"

_INFUSION_RE = re.compile(

    r"(?:"

    + _INF_TRIGGER + r"[^.\n]{0,60}?(?:nightsoul-aligned\s+)?(?:aoe\s+)?"

    + r"(?P<elem1>" + _INF_ELEM + r")(?:\s*(?:dmg|damage)(?!\s*bonus)|\s*infus\w*)"

    + r"|(?:with|as|into|to)\s+(?:nightsoul-aligned\s+)?(?:aoe\s+)?(?P<elem2>" + _INF_ELEM + r")\b"

    + r")",

    re.I)

_DUR_RE = re.compile(r"(?:for|lasts?)\s*(\d+(?:\.\d+)?)\s*s\b", re.I)

def parse_infusions(text: str, default_key: str = "self") -> dict:

    """Scan talent/passive text for infusion effects, keyed by talent prefix.



    {"E": {"element": "pyro", "duration": 9.0, "types": ["na", "ca"]}}

    Lines like "Normal and Charged Attacks are infused with Pyro for 9s."

    """

    out: dict = {}

    cur = default_key

    tag = re.compile(r"<[^>]*>")

    for raw_line in (text or "").splitlines():

        line = tag.sub("", raw_line)

        m0 = _KIT_LINE.match(line)

        first_tok = line.split(" ", 1)[0].upper() if line.strip() else ""

        if first_tok in ("NA", "E", "Q", "CA", "A1", "A4", "P", "C1", "C2", "C3", "C4", "C5", "C6"):

            cur = first_tok

        elif m0:

            first = m0.group("label").split(" ", 1)[0].upper()

            if first in ("NA", "E", "Q", "CA", "A1", "A4", "P", "C1", "C2", "C3", "C4", "C5", "C6"):

                cur = first

        mi = _INFUSION_RE.search(line)

        if not mi:

            continue

        elem = (mi.group("elem1") or mi.group("elem2") or "").lower()

        if elem == "physical":

            continue

        low = line.lower()

        types = []

        if "plunge" in low or "plunging" in low: types.append("plunge")

        if "charged" in low or re.search(r"\bca\b", low): types.append("ca")

        if "normal" in low or re.search(r"\bna\b", low): types.append("na")

        if not types:

            if "attack" in low:

                types = ["na", "ca"]

            elif "imbu" in low:

                types = ["na", "ca", "plunge"]

            elif "infus" in low:

                types = ["na", "ca"]

            elif re.search(r"replac\w*|become\w*|convert\w*|transform\w*|gain\w*|acquir\w*", low):

                types = ["na", "ca"]  # stance-like replacement ("replaced by X, dealing AoE Cryo DMG")

        if not types:

            continue

        md = _DUR_RE.search(line)

        dur = float(md.group(1)) if md else None  # param-table durations are not in the text -> stays None

        entry = {"element": elem, "duration": dur, "types": types}

        if "cannot be overridden" in low:

            entry["cannot_be_overridden"] = True

        out[cur] = entry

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

        self RES buffs ("Pyro RES increased by 40%", "All Elemental RES increased by 20%")

        DMG vs opponents affected by an element (Lavawalker/Thundersoother 4pc)

        1pc Prayers auras ("Affected by Hydro for 40% less time")

        flat Energy regen, reaction-involved Elemental DMG Bonus (team),

        incoming healing / healing effectiveness, HP restores, typed "DMG +X%"

    Conditional effects are only picked up when unconditional; anything else

    is skipped (use the structured `effects:` field for those).

    """

    out: list[dict] = []

    t = text



    taken_spans: list[tuple[int, int]] = []



    def add_stat(word: str, raw: float, has_pct: bool, note: str, scope: str | None = None,

                 span: tuple[int, int] | None = None) -> None:

        stat = _STAT_WORDS_ALL.get(_norm(word))

        if stat is None:

            return

        # dedupe overlapping matches (e.g. "Elemental Mastery by 80" matches both the

        # %-pattern and the flat-pattern; "60/120" dual values must only count once)

        if span is not None and any(a < span[1] and span[0] < b for a, b in taken_spans):

            return

        if span is not None:

            taken_spans.append(span)

        if stat == "em" or not has_pct:

            eff = {"stat": "em" if stat == "em" else stat.replace("%", ""),

                   "value": raw, "note": note}

        else:

            eff = {"stat": stat, "value": raw / 100.0, "note": note}

        if scope:

            eff["scope"] = scope

        out.append(eff)



    def scope_at(pos: int, matched: str = "") -> str | None:

        ctx = (t[max(0, pos - 150):pos] + matched + t[pos + len(matched):pos + len(matched) + 100]).lower()

        return "team" if re.search(r"party member|nearby|allies", ctx) else None



    # --- lunar reaction words (KQM lunar guide) ---

    lunar_words = {

        "lunar-bloom": ["lunarbloom"], "lunar bloom": ["lunarbloom"],

        "lunar-charged": ["lunarcharged"], "lunar charged": ["lunarcharged"],

        "lunar-crystallize": ["lunarcrystallize"], "lunar crystallize": ["lunarcrystallize"],

        "lunar reaction": ["lunarbloom", "lunarcharged", "lunarcrystallize"],

        "lunar reactions": ["lunarbloom", "lunarcharged", "lunarcrystallize"],

    }

    team_scope = "party member" in t.lower()



    def add_lunar(word: str, stat_suffix: str, raw: float, note: str) -> None:

        for r in lunar_words.get(_norm(word), []):

            out.append({"stat": f"{r}_{stat_suffix}", "value": raw,

                        "scope": "team" if team_scope else "self", "note": note})



    # "Lunar-Bloom DMG is increased by 40%" / "Lunar Reaction DMG ... by X%"

    for m in re.finditer(

        r"(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg(?:\s+bonus)?\s+(?:is\s+)?(?:increas\w*\s+)?by\s+(\d+(?:\.\d+)?)\s*%",

        t, re.I,

    ):

        ctx = t[max(0, m.start() - 30):m.start()].lower()

        if "crit dmg from" in ctx:

            continue  # that is lunar CRIT DMG, handled below

        add_lunar(m.group(1), "dmg%", float(m.group(2)) / 100.0, "text: lunar reaction DMG")

    # "X% Lunar-Bloom DMG"

    for m in re.finditer(

        r"(\d+(?:\.\d+)?)\s*%\s*(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg\b",

        t, re.I,

    ):

        add_lunar(m.group(2), "dmg%", float(m.group(1)) / 100.0, "text: lunar reaction DMG")

    # "CRIT DMG from Lunar Reaction DMG increases by 60%"

    for m in re.finditer(

        r"crit\s+dmg\s+from\s+(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg[^.]*?by\s+(\d+(?:\.\d+)?)\s*%",

        t, re.I,

    ):

        add_lunar(m.group(1), "cd", float(m.group(2)) / 100.0, "text: lunar CRIT DMG")

    # "Lunar Reaction DMG is elevated by 25%"

    for m in re.finditer(

        r"(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg[^.]*?elevated\s+by\s+(\d+(?:\.\d+)?)\s*%",

        t, re.I,

    ):

        add_lunar(m.group(1), "elevation", float(m.group(2)) / 100.0, "text: lunar elevation")



    # --- All Elemental DMG Bonus ("X% All Elemental DMG Bonus") ---

    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%\s*all\s+elemental\s+dmg\s+bonus", t, re.I):

        out.append({"stat": "all_dmg%", "value": float(m.group(1)) / 100.0, "note": "text: All Elemental DMG Bonus"})

    # future-tense stat buffs: "X will be increased by Y%"

    for m in re.finditer(_STAT_WORDS_RE + r"\s+will\s+be\s+increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):

        add_stat(m.group(1), float(m.group(2)), True, "text: stat buff (future tense)", scope_at(m.start(), m.group(0)), (m.start(), m.end()))



    # percent-before-stat order: "40% increased CRIT Rate"

    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%\s+increas\w*\s+(" + _STAT_WORDS_RE + r")\b", t, re.I):

        add_stat(m.group(2), float(m.group(1)), True, "text: stat buff (percent-first)", scope_at(m.start(), m.group(0)), (m.start(), m.end()))



    # "gains 40% ATK for 8s"

    for m in re.finditer(r"\bgains?\s+(?:an?\s+)?(\d+(?:\.\d+)?)\s*%\s*(" + _STAT_WORDS_RE + r")\b", t, re.I):

        add_stat(m.group(2), float(m.group(1)), True, "text: stat buff (gains)", scope_at(m.start(), m.group(0)), (m.start(), m.end()))

    # enemy DEF shred / DEF ignore

    for m in re.finditer(r"decreas\w*[^.]*?def(?:ense)?[^.]*?by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):

        out.append({"stat": "enemy_def_shred", "value": float(m.group(1)) / 100.0, "scope": "enemy", "note": "text: DEF shred"})

    for m in re.finditer(r"ignor\w*\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+opponent'?s\s+)?def(?:ense)?\b", t, re.I):

        out.append({"stat": "enemy_def_shred", "value": float(m.group(1)) / 100.0, "scope": "enemy", "note": "text: DEF ignore"})



    # passive voice: "DEF is decreased by 30%", "have their DEF decreased by 30%"

    _def_fwd_spans = [(m.start(), m.end()) for m in re.finditer(

        r"decreas\w*[^.]*?def(?:ense)?[^.]*?by\s+(\d+(?:\.\d+)?)\s*%", t, re.I)]

    for m in re.finditer(r"\bdef(?:ense)?\b[^.]*?(?:decreas\w*|reduc\w*)\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):

        if any(a <= m.start() < b for a, b in _def_fwd_spans):

            continue

        out.append({"stat": "enemy_def_shred", "value": float(m.group(1)) / 100.0, "scope": "enemy", "note": "text: DEF shred"})

    # paired-element RES shred: "Pyro and Electro RES decreased by X%" -> both elements

    _RES_ELEM = r"(?:pyro|hydro|anemo|electro|cryo|geo|dendro|physical)"

    _PAIRED_RES = r"((?:" + _RES_ELEM + r"\s*(?:,|and|/)\s*)+" + _RES_ELEM + r")"

    _paired_fwd_spans = []

    for m in re.finditer(r"decreas\w*[^.]*?" + _PAIRED_RES + r"\s+\bres[^.]*?by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):

        _paired_fwd_spans.append((m.start(), m.end()))

        for el in re.findall(_RES_ELEM, m.group(1), re.I):

            out.append({"stat": f"enemy_res_shred:{el.lower()}", "value": float(m.group(2)) / 100.0, "scope": "enemy", "note": "text: RES shred (paired)"})

    # DMG bonus scaling off another stat: "DMG increased by X% of EM/ATK/DEF/Max HP (up to Y%)"

    for m in re.finditer(r"dmg[^.]{0,60}?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+wielder'?s\s+|their\s+|her\s+|his\s+)?(elemental\s+mastery|atk|attack|max\s+hp|def(?:ense)?)", t, re.I):

        if re.search(r"attack|skill|burst|plunge|stele|resonance|befall|nail|slash|orb|flower|construct|wave", t[max(0, m.start() - 60):m.start()], re.I):

            continue  # typed/proper-noun subject ("Planet Befall's DMG +33% of HP") - not a global dmg-from-stat

        base = {"elemental mastery": "em", "atk": "atk", "attack": "atk", "max hp": "hp", "defense": "def", "def": "def"}[re.sub(r"\s+", " ", m.group(2).lower())]

        capm = re.search(r"up?\s*to\s+(\d+(?:\.\d+)?)\s*%", t[m.end():m.end() + 80], re.I)

        eff = {"stat": f"all_dmg_from_{base}", "value": float(m.group(1)) / 100.0, "note": "text: DMG +X% of " + base}

        if capm:

            eff["cap"] = float(capm.group(1)) / 100.0

        out.append(eff)

    # ATK/ER from EM

    for m in re.finditer(r"atk(?:\s+bonus)?\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+wielder'?s\s+|their\s+)?elemental\s+mastery", t, re.I):

        out.append({"stat": "atk_from_em", "value": float(m.group(1)) / 100.0, "note": "text: ATK from EM"})

    for m in re.finditer(r"energy\s+recharge\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+wielder'?s\s+|their\s+)?elemental\s+mastery", t, re.I):

        out.append({"stat": "er_from_em", "value": float(m.group(1)) / 100.0, "note": "text: ER from EM"})

    # typed CRIT Rate: "Elemental Skill/Burst CRIT Rate +X%"

    for m in re.finditer(r"(elemental\s+skill|elemental\s+burst|skill|burst)\s+crit\s+rate\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):

        key = "skill" if "skill" in m.group(1).lower() else "burst"

        out.append({"stat": f"{key}_cr", "value": float(m.group(2)) / 100.0, "note": "text: typed CRIT Rate"})



    # --- "Base DMG ... increased by X% of EM" on a lunar reaction -> added to talent mult per EM ---

    for m in re.finditer(

        r"base\s+dmg[^.]*?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:?her|their|the\s+equip\w*\s+character'?s)?\s*elemental\s+mastery",

        t, re.I,

    ):

        ctx = t[max(0, m.start() - 50):m.end() + 80].lower()

        for r in ("lunar-bloom", "lunar-charged", "lunar-crystallize", "lunar bloom", "lunar charged", "lunar crystallize"):

            if r in ctx:

                key = r.replace("lunar ", "lunar").replace("-", "")

                out.append({"stat": f"{key}_base_em", "value": float(m.group(1)) / 10000.0,  # "60% of EM" = 0.006*EM

                            "note": "text: lunar base DMG +X% of EM (added to talent mult)"})

                break

        else:

            out.append({"stat": "all_base_em", "value": float(m.group(1)) / 10000.0,

                        "note": "text: base DMG +X% of EM (added to talent mult)"})



    # --- special derived passives ---

    # "EM by 0.12% of their Max HP" (self) / "party members' EM ... by 0.2% of the equipping character's max HP" (team)

    for m in re.finditer(

        r"elemental\s+mastery\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:their|the\s+equip\w*\s+character'?s)\s+max\s*hp",

        t, re.I,

    ):

        stacks = re.search(r"max\s+(\d+)\s+stacks", t[m.end():m.end() + 120], re.I)

        val = float(m.group(1)) / 100.0 * (int(stacks.group(1)) if stacks else 1)

        out.append({"stat": "em_from_hp", "value": val,

                    "scope": "self", "note": "text: EM from Max HP"})

    for m in re.finditer(

        r"elemental\s+mastery\s+of\s+(?:all\s+nearby\s+)?party\s+members[^.]*?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+the\s+equip\w*\s+character'?s\s+max\s*hp",

        t, re.I,

    ):

        out.append({"stat": "em_from_hp", "value": float(m.group(1)) / 100.0,

                    "scope": "team", "note": "text: EM from Max HP (team)"})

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

    # (\b before RES so the word "requires" is not misread as RES)

    _shred_fwd = r"decreas\w*[^.]*?(?:(pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\s+)?\bres[^.]*?by\s+(\d+(?:\.\d+)?)\s*%"

    for m in re.finditer(_shred_fwd, t, re.I):

        elem = (m.group(1) or "").lower()

        stat = f"enemy_res_shred:{elem}" if elem else "enemy_res_shred"

        out.append({"stat": stat, "value": float(m.group(2)) / 100.0,

                    "scope": "enemy", "note": "text: RES shred"})



    # reversed paired: "Pyro and Electro RES will be decreased by 40%" -> both elements

    _shred_spans = [(m.start(), m.end()) for m in re.finditer(_shred_fwd, t, re.I)] + _paired_fwd_spans

    _rev_paired_spans = []

    for m in re.finditer(_PAIRED_RES + r"\s+\bres\b[^.]*?(?:decreas\w*|reduc\w*)\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):

        if any(a <= m.start() < b for a, b in _shred_spans):

            continue

        _rev_paired_spans.append((m.start(), m.end()))

        for el in re.findall(_RES_ELEM, m.group(1), re.I):

            out.append({"stat": f"enemy_res_shred:{el.lower()}", "value": float(m.group(2)) / 100.0,

                        "scope": "enemy", "note": "text: RES shred (paired)"})



    # reversed order: "...Dendro RES will be decreased by 30%" (skip spans already matched above)

    for m in re.finditer(

        r"(?:(pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\s+)?\bres\b[^.]*?(?:decreas\w*|reduc\w*)\s+by\s+(\d+(?:\.\d+)?)\s*%",

        t, re.I,

    ):

        if any(a <= m.start() < b for a, b in _shred_spans + _rev_paired_spans):

            continue

        elem = (m.group(1) or "").lower()

        stat = f"enemy_res_shred:{elem}" if elem else "enemy_res_shred"

        out.append({"stat": stat, "value": float(m.group(2)) / 100.0,

                    "scope": "enemy", "note": "text: RES shred"})



    # --- elemental DMG bonuses ---

    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%\s*" + _ELEM_RE + r"\s+dmg(?:\s+bonus)?\b", t, re.I):

        out.append({"stat": f"{m.group(2).lower()}_dmg%",

                    "value": float(m.group(1)) / 100.0, "note": "text: DMG bonus"})

    _TYPED = {**{e: e for e in ("pyro", "hydro", "anemo", "electro", "cryo", "geo", "dendro", "physical", "all")},

              **_REACTION_WORDS}

    _TYPED_RE = r"(hyperbloom|electro[- ]charged|superconduct|overloaded|vaporize|overload|burgeon|shattered|aggravate|burning|swirl|melt|bloom|spread|vape|pyro|hydro|anemo|electro|cryo|geo|dendro|physical|all)"

    for m in re.finditer(_TYPED_RE + r"\s+dmg(?:\s+bonus)?\s+(?:is\s+)?(?:increas\w*\s+)?by\s+(\d+(?:\.\d+)?)\s*%(?!\s*of\s+(?:max\s+hp|elemental\s+mastery|atk|def))", t, re.I):

        prev = t[max(0, m.start() - 60):m.start()]

        if re.search(r"(hyper|lunar)\s*[- ]?$", prev[-12:], re.I):

            continue  # part of Hyperbloom / Lunar-Bloom etc.

        if re.search(r"increas\w*[\s\w']{0,50}(?:and|,)\s*[\w']{0,30}$", prev, re.I):

            continue  # part of an "increases X and Y DMG by Z%" list (handled by the list pattern)

        key = _TYPED.get(_norm(m.group(1)))

        if key:

            out.append({"stat": f"{key}_dmg%",

                        "value": float(m.group(2)) / 100.0, "note": "text: DMG bonus"})

    # "All DMG" / "DMG increased by X%" without element -> all_dmg%

    for m in re.finditer(r"(?:\+(\d+(?:\.\d+)?)\s*%\s*((?:crit)\s+)?dmg(?:\s+bonus)?\b|((?:crit)\s+)?dmg(?:\s+bonus)?\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%)", t, re.I):

        if m.group(2) or m.group(3):

            continue  # CRIT DMG is handled by the stat-buff patterns, not all_dmg%

        ctx = t[max(0, m.start() - 40):m.start()].lower()

        if "lunar" in ctx or "lunar" in (m.group(0) or "").lower():

            continue  # lunar DMG handled by the lunar patterns above

        if re.search(r"(pyro|hydro|anemo|electro|cryo|geo|dendro|physical|bloom|overload|swirl|vaporize|melt|burning|shattered|aggravate|spread|electro[- ]charged|superconduct|hyperbloom|burgeon)\s*$", ctx.strip()):

            continue  # typed DMG handled by the typed patterns

        raw = float(m.group(1) or m.group(4))

        out.append({"stat": "all_dmg%", "value": raw / 100.0, "note": "text: DMG bonus"})



    # --- reaction & typed DMG: "increases Overloaded, Burning and Burgeon DMG by 40%" ---

    for m in re.finditer(

        r"increas\w*\s+([A-Za-z][^.]*?)\s+dmg\s+by\s+(\d+(?:\.\d+)?)\s*%",

        t, re.I,

    ):

        names = re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+|\s*/\s*", m.group(1).lower())

        val = float(m.group(2)) / 100.0

        scope = "team" if "party member" in m.group(1).lower() else "self"

        for n in names:

            n = _norm(n)

            n = re.sub(r"^[^a-z]*(lunar[- ]?(?:bloom|charged|crystallize|reaction)s?|bloom|hyperbloom|burgeon|overload|overloaded|swirl|vaporize|melt|burning|shattered|aggravate|spread|electro[- ]charged|superconduct|normal attack|charged attack|plunge attack|plunge|elemental skill|elemental burst|skill|burst)\b", r"\1", n)

            n = _norm(n)

            if n in _REACTION_WORDS:

                out.append({"stat": f"{_REACTION_WORDS[n]}_dmg%", "value": val,

                            "scope": scope, "note": "text: reaction DMG"})

            elif n in _TYPE_WORDS:

                out.append({"stat": _TYPE_WORDS[n], "value": val,

                            "scope": scope, "note": "text: typed DMG"})

    # "Dendro DMG Bonus +15%" / "15% Dendro DMG Bonus"

    for m in re.finditer(_ELEM_RE + r"\s+dmg(?:\s+bonus)?\s*\+\s*(\d+(?:\.\d+)?)\s*%", t, re.I):

        out.append({"stat": f"{m.group(1).lower()}_dmg%",

                    "value": float(m.group(2)) / 100.0, "note": "text: DMG bonus"})



    # --- plain stat buffs, word-first: "HP increased by 20%", "Elemental Mastery +165", "CRIT Rate +3.9%" ---

    for m in re.finditer(_STAT_WORDS_RE + r"\s+(?:is\s+)?increas\w*\s+by\s+(?:an\s+additional\s+)?(\d+(?:\.\d+)?)\s*%(?!\s*/\s*\d)", t, re.I):

        add_stat(m.group(1), float(m.group(2)), True, "text: stat buff", scope_at(m.start(), m.group(0)), (m.start(), m.end()))

    # "A%/B%" dual values (e.g. "15%/30%" by Moonsign) -> take the max

    for m in re.finditer(_STAT_WORDS_RE + r"\s+(?:is\s+)?increas\w*\s+by\s+(?:an\s+additional\s+)?(\d+(?:\.\d+)?)\s*%?\s*/\s*(\d+(?:\.\d+)?)\s*%?", t, re.I):

        add_stat(m.group(1), max(float(m.group(2)), float(m.group(3))), True, "text: stat buff (max of dual)", scope_at(m.start(), m.group(0)), (m.start(), m.end()))

    # flat (non-%) stat buffs: "Increases Elemental Mastery by 80"

    for m in re.finditer(_STAT_WORDS_RE + r"\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*(?![%\d])", t, re.I):

        add_stat(m.group(1), float(m.group(2)), False, "text: flat stat buff", scope_at(m.start(), m.group(0)), (m.start(), m.end()))

    # verb-first: "Increases [all party members'] CRIT Rate by 15%/30%", "Increases Elemental Mastery by 80"

    for m in re.finditer(

        r"increas\w*\s+(?:(?:all\s+(?:nearby\s+)?)?party\s+members'?|the\s+equip\w*\s+character'?s)?\s*(" + _STAT_WORDS_RE + r")\s+by\s+(?:an\s+additional\s+)?(\d+(?:\.\d+)?)\s*%?(\s*/\s*(\d+(?:\.\d+)?)\s*%?)?",

        t, re.I,

    ):

        raw = max(float(m.group(3)), float(m.group(5) or 0))

        add_stat(m.group(2), raw, True, "text: stat buff", scope_at(m.start(), m.group(0)), (m.start(), m.end()))

    for m in re.finditer(

        r"increas\w*\s+(?:(?:all\s+(?:nearby\s+)?)?party\s+members'?|the\s+equip\w*\s+character'?s)?\s*(" + _STAT_WORDS_RE + r")\s+by\s+(\d+(?:\.\d+)?)\s*(?![%\d])",

        t, re.I,

    ):

        add_stat(m.group(2), float(m.group(3)), False, "text: flat stat buff", scope_at(m.start(), m.group(0)), (m.start(), m.end()))

    for m in re.finditer(_STAT_WORDS_RE + r"\s*\+\s*(\d+(?:\.\d+)?)\s*%?", t, re.I):

        add_stat(m.group(1), float(m.group(2)), True, "text: stat buff", scope_at(m.start(), m.group(0)), (m.start(), m.end()))

    # --- plain stat buffs, number-first: "+20% HP", "+6.48% Energy Recharge", "+165 EM" ---

    for m in re.finditer(r"\+\s*(\d+(?:\.\d+)?)\s*%\s*" + _STAT_WORDS_RE + r"\b", t, re.I):

        add_stat(m.group(2), float(m.group(1)), True, "text: stat buff", None, (m.start(), m.end()))

    for m in re.finditer(r"\+\s*(\d+(?:\.\d+)?)\s*(elemental\s+mastery|hp|atk|def)\b", t, re.I):

        word = _norm(m.group(2))

        stat = _STAT_WORDS_ALL.get(word, word)

        span = (m.start(), m.end())

        if any(a < span[1] and span[0] < b for a, b in taken_spans):

            continue

        taken_spans.append(span)

        out.append({"stat": "em" if stat == "em" else stat.replace("%", ""),

                    "value": float(m.group(1)), "note": "text: flat stat"})



    # --- self RES buffs: "Pyro RES increased by 40%", "All Elemental RES increased by 20%" ---

    _SELF_RES = (r"(all\s+)?((?:pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\s+)?"

                r"(?:elemental\s+)?\bres(?:istance)?\b\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%")

    for m in re.finditer(_SELF_RES, t, re.I):

        val = float(m.group(3)) / 100.0

        if m.group(1) or not m.group(2):

            out.append({"stat": "all_res%", "value": val, "scope": "self",

                        "note": "text: All Elemental RES buff"})

        else:

            out.append({"stat": f"res:{m.group(2).strip().lower()}", "value": val, "scope": "self",

                        "note": "text: self RES buff"})

    for m in re.finditer(

        r"increas\w*\s+(all\s+)?((?:pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\s+)?"

        r"(?:elemental\s+)?\bres(?:istance)?\b\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I,

    ):

        val = float(m.group(3)) / 100.0

        if m.group(1) or not m.group(2):

            out.append({"stat": "all_res%", "value": val, "scope": "self",

                        "note": "text: All Elemental RES buff"})

        else:

            out.append({"stat": f"res:{m.group(2).strip().lower()}", "value": val, "scope": "self",

                        "note": "text: self RES buff"})

    # --- DMG against opponents affected by an element (Lavawalker / Thundersoother 4pc) ---

    for m in re.finditer(

        r"(?:increas\w*\s+)?dmg\s+against\s+opponents\s+affected\s+by\s+"

        r"(pyro|hydro|anemo|electro|cryo|geo|dendro)\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I,

    ):

        el = m.group(1).lower()

        out.append({"stat": f"dmg_vs_{el}_affected%", "value": float(m.group(2)) / 100.0,

                    "note": f"text: DMG vs opponents affected by {el}"})

    # --- 1pc "Prayers" auras: "Affected by Hydro for 40% less time" ---

    for m in re.finditer(

        r"affected\s+by\s+(pyro|hydro|anemo|electro|cryo|geo|dendro)\s+for\s+(\d+(?:\.\d+)?)\s*%\s*less\s+time",

        t, re.I,

    ):

        el = m.group(1).lower()

        out.append({"stat": f"aura_duration_down:{el}", "value": float(m.group(2)) / 100.0,

                    "note": f"text: affected by {el} for X% less time"})

    # --- flat Energy regen: "regenerates 6 Elemental Energy" / "gives 3 Energy to all party members" ---

    for m in re.finditer(r"(?:regenerat\w*|gives?)\s+(\d+(?:\.\d+)?)\s+(?:elemental\s+)?energy\b", t, re.I):

        ctx = t[max(0, m.start() - 120):m.end() + 120].lower()

        scope = "team" if re.search(r"all\s+(?:nearby\s+)?party\s+members", ctx) else "self"

        out.append({"stat": "energy_flat", "value": float(m.group(1)), "scope": scope,

                    "note": "text: regenerates Energy"})

    # --- reaction-involved Elemental DMG Bonus (team): "12% Elemental DMG Bonus for the

    #     Elemental Types involved in the elemental reaction" / "...corresponding to..." ---

    for m in re.finditer(

        r"(\d+(?:\.\d+)?)\s*%\s*elemental\s+dmg\s+bonus\s+for\s+the\s+elemental\s+types?\s+involved",

        t, re.I,

    ):

        out.append({"stat": "reaction_elem_dmg%", "value": float(m.group(1)) / 100.0, "scope": "team",

                    "note": "text: Elemental DMG Bonus for reaction-involved types (team)"})

    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%\s*elemental\s+dmg\s+bonus\s+corresponding\s+to", t, re.I):

        out.append({"stat": "own_elem_dmg%", "value": float(m.group(1)) / 100.0, "scope": "team",

                    "note": "text: Elemental DMG Bonus corresponding to own element (team)"})

    # --- conditional: "Incoming elemental DMG increases corresponding Elemental RES by 30%" ---

    for m in re.finditer(

        r"incoming\s+elemental\s+dmg[^.]*?res(?:istance)?[^.]*?by\s+(\d+(?:\.\d+)?)\s*%", t, re.I,

    ):

        out.append({"stat": "all_res%", "value": float(m.group(1)) / 100.0, "scope": "self",

                    "note": "text: incoming elemental DMG grants RES (conditional)"})

    # --- incoming healing: "Increases incoming healing by 20%", "increases healing received by all party members by 20%" ---

    for m in re.finditer(

        r"increas\w*\s+(?:incoming\s+healing|healing\s+received)[^.]*?by\s+(\d+(?:\.\d+)?)\s*%", t, re.I,

    ):

        scope = "team" if "party member" in t[max(0, m.start() - 80):m.end()].lower() else "self"

        out.append({"stat": "incoming_healing%", "value": float(m.group(1)) / 100.0, "scope": scope,

                    "note": "text: incoming healing buff"})

    for m in re.finditer(r"incoming\s+healing\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%", t, re.I):

        out.append({"stat": "incoming_healing%", "value": float(m.group(1)) / 100.0, "scope": "self",

                    "note": "text: incoming healing buff"})

    # --- healing effectiveness: "Character Healing Effectiveness +15%" ---

    for m in re.finditer(

        r"healing\s+effectiveness\s*(?:\+|(?:is\s+)?increas\w*\s+by)\s*(\d+(?:\.\d+)?)\s*%", t, re.I,

    ):

        out.append({"stat": "healing%", "value": float(m.group(1)) / 100.0,

                    "note": "text: healing effectiveness"})

    # --- HP restore: "restores 20% HP" / "regenerates 30% Max HP" / "restores 300 HP" ---

    for m in re.finditer(

        r"(?:restores?|regenerat\w*)\s+(\d+(?:\.\d+)?)\s*%\s*(?:of\s+(?:the\s+)?)?(?:max\s+)?hp\b", t, re.I,

    ):

        out.append({"stat": "heal_hp%", "value": float(m.group(1)) / 100.0,

                    "note": "text: restores X% HP"})

    for m in re.finditer(r"(?:restores?|regenerat\w*)\s+(\d+(?:\.\d+)?)\s*hp\b", t, re.I):

        out.append({"stat": "heal_flat", "value": float(m.group(1)), "note": "text: restores flat HP"})

    # --- typed DMG in "+X%" order: "Elemental Burst DMG +20%", "Normal Attack DMG +35%" ---

    for m in re.finditer(

        r"(normal\s+attack|charged\s+attack|plunge\s+attack|plunge|elemental\s+skill|elemental\s+burst|skill|burst)"

        r"\s+dmg\s*(?:bonus)?\s*\+\s*(\d+(?:\.\d+)?)\s*%", t, re.I,

    ):

        key = _TYPE_WORDS.get(_norm(m.group(1)))

        if key:

            out.append({"stat": key, "value": float(m.group(2)) / 100.0, "note": "text: typed DMG bonus"})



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

