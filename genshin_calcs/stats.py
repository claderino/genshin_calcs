"""Stat aggregation: artifacts (incl. KQM standard substats), weapon, set
bonuses, character ascension, outgoing buffs, team buffs and resonance
are combined into a final stat sheet per character."""
from __future__ import annotations

from . import constants as C
from .models import Character, Effect, Team

PCT_STATS = {"hp%", "atk%", "def%", "er", "cr", "cd", "healing%", "shield%"} | {
    f"{e}_dmg%" for e in C.ELEMENTS
} | {"na_dmg%", "ca_dmg%", "plunge_dmg%", "skill_dmg%", "burst_dmg%"} | {
    f"{r}_dmg%" for r in list(C.TRANSFORMATIVE_COEF) + list(C.AMPLIFYING) + list(C.ADDITIVE_COEF)
} | {
    f"{r}_base%" for r in C.TRANSFORMATIVE_COEF
} | {
    f"{r}_{k}" for r in C.TRANSFORMATIVE_COEF for k in ("cr", "cd")
} | {
    f"{r}_elevation" for r in C.LUNAR_REACTIONS
}
FLAT_STATS = {"hp", "atk", "def", "em"} | {
    f"{r}_additive" for r in C.LUNAR_REACTIONS
} | {
    f"{r}_base_em" for r in C.LUNAR_REACTIONS
}
# derived stats that convert another stat into EM (e.g. Key of Khaj-Nisut)
DERIVED_STATS = {"em_from_hp", "atk_from_em", "er_from_em", "all_dmg_from_em", "all_dmg_from_atk", "all_dmg_from_hp", "all_dmg_from_def"}


def base_stats() -> dict:
    s = {k: 0.0 for k in list(PCT_STATS) + list(FLAT_STATS)}
    s["cr"] = C.BASE_CRIT_RATE
    s["cd"] = C.BASE_CRIT_DMG
    s["er"] = 1.0   # base Energy Recharge is 100%
    return s


def add(s: dict, stat: str, value: float) -> None:
    s[stat] = s.get(stat, 0.0) + value


def kqm_standard_substats(liquid: dict | None) -> dict:
    """KQM standard substats: 2 fixed rolls of each of the 10 substat types
    plus 20 liquid rolls allocated per `liquid` (rolls per stat)."""
    subs: dict = {}
    for t in C.SUBSTAT_TYPES:
        subs[t] = C.KQM_FIXED_ROLLS * C.SUBSTAT_ROLL_AVG[t]
    alloc = liquid or C.KQM_DEFAULT_LIQUID
    total = sum(alloc.values())
    if total > C.KQM_LIQUID_ROLLS + 1e-9:
        raise ValueError(
            f"kqm liquid allocation has {total} rolls, KQM standard allows {C.KQM_LIQUID_ROLLS}"
        )
    for stat, rolls in alloc.items():
        if stat not in C.SUBSTAT_ROLL_AVG:
            raise ValueError(f"unknown substat in kqm_liquid: {stat}")
        subs[stat] = subs.get(stat, 0.0) + rolls * C.SUBSTAT_ROLL_AVG[stat]
    return subs


def artifact_stats(artifacts, set_effects: list[Effect]) -> dict:
    """Main stats + substats of all pieces + KQM standard substats + set bonus effects."""
    s: dict = {k: 0.0 for k in list(PCT_STATS) + list(FLAT_STATS)}
    set_counts: dict[str, int] = {}
    for p in artifacts.pieces:
        set_counts[p.set_name] = set_counts.get(p.set_name, 0) + 1
        if p.main_stat:
            add(s, p.main_stat, p.main_value)
        for stat, val in p.substats.items():
            add(s, stat, val)
    has_explicit_subs = any(p.substats for p in artifacts.pieces)
    if artifacts.use_kqm_standard and not has_explicit_subs:
        liquid = artifacts.liquid or None
        for stat, val in kqm_standard_substats(liquid).items():
            add(s, stat, val)
    effects = list(set_effects)
    return s, set_counts, effects


def apply_effect(s: dict, eff: Effect, enemy_mods: dict | None = None) -> None:
    v = eff.value * eff.uptime
    if eff.scope == "enemy" or eff.stat.startswith("enemy_"):
        if enemy_mods is not None:
            enemy_mods[eff.stat] = enemy_mods.get(eff.stat, 0.0) + v
        return
    if eff.stat == "burst_dmg_from_er":
        # Emblem of Severed Fate style: burst DMG += coef * ER (cap 75%)
        add(s, "burst_dmg%", min(0.75, eff.value * eff.uptime * s.get("er", 0.0)))
        return
    add(s, eff.stat, v)


def collect_set_effects(team: Team, char: Character, set_db: dict) -> list[Effect]:
    """Look up set bonuses for the pieces this character wears.
    Structured `effects` win; otherwise the set's raw `text` (per piece-count)
    is parsed with the kit parser."""
    from collections import Counter
    from . import kitparser
    counts = Counter(p.set_name for p in char.artifacts.pieces)
    out: list[Effect] = []
    for set_name, n in counts.items():
        entry = set_db.get(set_name.lower())
        if not entry:
            continue
        effects_map = entry.get("effects") or {}
        text = entry.get("text") or {}
        for req in (2, 4):
            if n < req:
                continue
            effects = effects_map.get(str(req)) or effects_map.get(req)
            if not effects and text:
                raw = text.get(str(req)) if isinstance(text, dict) else text
                if raw:
                    effects = kitparser.parse_effect_text(raw)
            for e in effects or []:
                out.append(Effect.from_dict({**e, "scope": e.get("scope", "self"),
                                              "note": e.get("note", f"{set_name} {req}pc")}))
    return out


def collect_team_effects(char: Character, set_db: dict) -> list:
    """Weapon/set/constellation effects with team scope (cached on the char)."""
    if getattr(char, "_team_effects", None) is not None:
        return char._team_effects
    out = [e for e in char.weapon.effects if e.scope == "team"]
    out += [e for e in getattr(char, "passive_effects", []) if e.scope == "team"]
    for e in collect_set_effects(None, char, set_db):
        if e.scope == "team":
            out.append(e)
    for ci, con in enumerate(char.constellations, start=1):
        if ci <= char.constellation:
            for e in con.get("effects", []):
                eff = Effect.from_dict(e)
                if eff.scope == "team":
                    out.append(eff)
    char._team_effects = out
    return out


def compute_stats(team: Team, char: Character, set_db: dict) -> tuple[dict, dict]:
    """Final stat sheet for one character + enemy-wide modifiers that THIS
    character contributes (res shred etc.). Returns (stats, enemy_mods)."""
    enemy_mods: dict = {}

    # --- gather every effect that applies to this character ---
    self_effects: list[Effect] = []

    # weapon substat + passive effects
    w = char.weapon
    if w.substat_stat:
        add_tmp = Effect(w.substat_stat, w.substat_value, note=f"{w.name} substat")
        self_effects.append(add_tmp)
    collect_team_effects(char, set_db)
    self_effects.extend(e for e in w.effects if e.scope != "team")

    # set bonuses from artifact pieces
    for e in collect_set_effects(team, char, set_db):
        if e.scope != "team":
            self_effects.append(e)

    # constellation effects (C1..C6, applied when constellation level reached)
    for ci, con in enumerate(char.constellations, start=1):
        if ci <= char.constellation:
            for e in con.get("effects", []):
                eff = Effect.from_dict({**e, "note": e.get("note", f"C{ci} {con.get('name', '')}")})
                if eff.scope != "team":
                    self_effects.append(eff)

    # character's own buffs (scope self)
    self_effects.extend(e for e in getattr(char, "passive_effects", []) if e.scope != "team")
    self_effects.extend(b for b in char.buffs if b.scope == "self")

    # team-wide buffs from other characters (enemy-scope ones are collected
    # globally in compute_all_stats, not per character)
    for other in team.characters:
        # team-scope buffs also apply to their source ("all nearby party members")
        for b in list(other.buffs) + list(getattr(other, "_team_effects", [])):
            if b.scope == "team" and (b.target is None or b.target == char.name):
                if b.stat in DERIVED_STATS:
                    continue  # resolved in compute_all_stats with the source's HP
                self_effects.append(b)
    for r in C.resonance_effects([c.element for c in team.characters]):
        if r.scope == "enemy":
            pass  # applied once globally in compute_all_stats
        else:
            self_effects.append(r)
    # own enemy-scope buffs (e.g. VV on the anemo char)
    for b in char.buffs:
        if b.scope == "enemy":
            enemy_mods[b.stat] = enemy_mods.get(b.stat, 0.0) + b.value * b.uptime

    # --- build the stat sheet ---
    s = base_stats()
    art_stats, _, art_effects = artifact_stats(char.artifacts, [])
    for k, v in art_stats.items():
        add(s, k, v)
    # parsed "for Ns" durations -> uptime relative to the rotation length
    rot = char.rotation_time or getattr(team, "team_rotation_time", 0.0) or 20.0
    for eff in art_effects + self_effects:
        if getattr(eff, "duration", 0.0) and eff.uptime == 1.0:
            eff.uptime = min(1.0, eff.duration / rot)
    for eff in art_effects + self_effects:
        apply_effect(s, eff, enemy_mods)

    # ascension stat
    if char.ascension_stat:
        add(s, char.ascension_stat, char.ascension_value)

    # derived: HP first (atk_from_hp needs final HP), then ATK
    base_atk_total = char.base_atk + char.weapon.base_atk
    hp = char.base_hp * (1.0 + s.get("hp%", 0.0)) + s.get("hp", 0.0)
    def_ = char.base_def * (1.0 + s.get("def%", 0.0)) + s.get("def", 0.0)
    atk = base_atk_total * (1.0 + s.get("atk%", 0.0)) + s.get("atk", 0.0)
    if s.get("atk_from_hp"):
        bonus = s["atk_from_hp"] * hp
        cap = 4.0 * base_atk_total  # "cannot exceed 400% of base ATK" convention
        atk += min(bonus, cap)
    if s.get("atk_from_er"):
        er_excess = max(0.0, s.get("er", 0.0) - 1.0)
        atk += min(s["atk_from_er"] * er_excess, 0.80) * base_atk_total
    if s.get("em_from_hp"):
        s["em"] = s.get("em", 0.0) + s["em_from_hp"] * hp
    if s.get("atk_from_em"):
        atk += min(s["atk_from_em"] * s.get("em", 0.0), 0.80) * base_atk_total
    if s.get("er_from_em"):
        s["er"] = s.get("er", 1.0) + s["er_from_em"] * s.get("em", 0.0)
    for base in ("em", "atk", "hp", "def"):
        k = f"all_dmg_from_{base}"
        if s.get(k):
            pass  # resolved after final stats below
    s["hp"], s["def"], s["atk"] = hp, def_, atk
    s["base_atk"] = base_atk_total
    for base, stat in (("em", s.get("em", 0.0)), ("atk", atk), ("hp", hp), ("def", def_)):
        k = f"all_dmg_from_{base}"
        if s.get(k):
            s["all_dmg%"] = s.get("all_dmg%", 0.0) + s[k] * stat
    s["cr"] = min(1.0, s.get("cr", 0.0))
    return s, enemy_mods


def compute_all_stats(team: Team, set_db: dict) -> tuple[dict, dict]:
    """stats per character name + enemy modifiers merged ONCE from every
    character's enemy-scope buffs and from team resonance."""
    stats_map: dict[str, dict] = {}
    enemy_mods: dict = {}
    for r in C.resonance_effects([c.element for c in team.characters]):
        if r.scope == "enemy":
            enemy_mods[r.stat] = enemy_mods.get(r.stat, 0.0) + r.value * r.uptime
    for char in team.characters:
        collect_team_effects(char, set_db)  # pre-cache so every char sees them
    for char in team.characters:
        s, em = compute_stats(team, char, set_db)
        stats_map[char.name] = s
        for k, v in em.items():
            enemy_mods[k] = enemy_mods.get(k, 0.0) + v
    # team-scope derived stats (e.g. Key of Khaj-Nisut team EM from HP) resolve
    # against the SOURCE character's final HP
    for char in team.characters:
        for other in team.characters:
            for b in list(other.buffs) + list(getattr(other, "_team_effects", [])):
                if b.scope == "team" and b.stat in DERIVED_STATS and (b.target is None or b.target == char.name):
                    if b.stat == "em_from_hp":
                        add(stats_map[char.name], "em", b.value * b.uptime * stats_map[other.name]["hp"])
    for r in C.resonance_effects([c.element for c in team.characters]):
        if r.scope == "enemy":
            enemy_mods[r.stat] = enemy_mods.get(r.stat, 0.0) + r.value * r.uptime
    return stats_map, enemy_mods
