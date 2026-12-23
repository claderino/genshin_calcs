"""Rotation-based DPS evaluation.

For every action in a character's rotation, each hit's expected damage is
computed with the damage formula (including reactions), then:
    character DPS = sum(hit damages) / rotation_time
    team DPS      = sum of character DPS
"""
from __future__ import annotations

from . import constants as C
from . import damage as D
from .models import Character, Team


def _dmg_bonus(stats: dict, element: str, dmg_type: str) -> float:
    bonus = stats.get("all_dmg%", 0.0) + stats.get(f"{element}_dmg%", 0.0)
    bonus += stats.get(f"{dmg_type}_dmg%", 0.0) if dmg_type != "other" else 0.0
    return bonus


def _enemy_res(enemy, element: str, enemy_mods: dict) -> float:
    base = enemy.res_for(element)
    shred = enemy.res_shred + enemy_mods.get("enemy_res_shred", 0.0)
    shred += enemy_mods.get(f"enemy_res_shred:{element}", 0.0)
    return base, shred


def _talent_key_for_hit(char: Character, hit) -> str:
    if hit.kit:
        prefix = hit.kit.split(" ", 1)[0].upper()
        return {"NA": "na", "E": "skill", "Q": "burst"}.get(prefix, "na")
    return {"na": "na", "ca": "na", "plunge": "na", "skill": "skill", "burst": "burst"}.get(hit.dmg_type, "na")


def effective_talent_level(char: Character, key: str) -> int:
    lvl = char.talents.get(key, 10)
    for con, tkey in char.talent_boost.items():
        if char.constellation >= int(con) and tkey == key:
            lvl += 3
    return min(13, lvl)


def evaluate_hit(char: Character, stats: dict, enemy, enemy_mods: dict, hit) -> dict:
    # resolve multiplier: kit label lookup at the effective talent level
    # (constellation talent boosts included); `mult` acts as a repeat-count
    # multiplier on top. Inline `mult` when no kit label is given.
    if hit.kit:
        if hit.kit not in char.kit:
            raise KeyError(
                f"{char.name}: rotation references kit label '{hit.kit}' "
                f"but parsed kit has {sorted(char.kit)}"
            )
        tkey = _talent_key_for_hit(char, hit)
        eff = effective_talent_level(char, tkey)
        prefix = hit.kit.split(" ", 1)[0].upper()
        label = hit.kit.split(" ", 1)[1] if " " in hit.kit else hit.kit
        levels = char.kit_levels.get(prefix, {}).get(label)
        if levels and 1 <= eff <= len(levels) and levels[eff - 1] > 0:
            base_mult = levels[eff - 1]
        else:
            base_mult = char.kit[hit.kit]
        mult = base_mult * (hit.mult if hit.mult else 1.0)
    else:
        mult = hit.mult
    if mult <= 0:
        return {"label": hit.label or hit.kit, "mult": mult, "total": 0.0, "detail": None}

    scaling_stat = {"atk": stats["atk"], "hp": stats["hp"], "def": stats["def"],
                    "em": stats.get("em", 0.0)}[hit.scaling]
    dmg_bonus = _dmg_bonus(stats, hit.element, hit.dmg_type)
    def_m = D.def_multiplier(char.level, enemy.level,
                             enemy.def_shred + enemy_mods.get("enemy_def_shred", 0.0))
    base_res, res_shred = _enemy_res(enemy, hit.element, enemy_mods)
    res_m = D.res_multiplier(base_res, res_shred)
    rb = stats.get(C.reaction_bonus_stat(hit.reaction), 0.0) if hit.reaction else 0.0
    base_b = stats.get(C.reaction_base_stat(hit.reaction), 0.0) if hit.reaction else 0.0
    elev = stats.get(C.reaction_elevation_stat(hit.reaction), 0.0) if hit.reaction else 0.0
    add_base = stats.get(C.reaction_additive_stat(hit.reaction), 0.0) if hit.reaction else 0.0
    base_em = stats.get(C.reaction_base_em_stat(hit.reaction), 0.0) if hit.reaction else 0.0
    reaction_crit = None
    if hit.reaction:
        cr_key, cd_key = C.reaction_crit_stats(hit.reaction)
        if stats.get(cr_key):
            reaction_crit = (min(1.0, stats["cr"] + stats[cr_key]),
                             stats["cd"] + stats.get(cd_key, 0.0))
    detail = D.hit_damage(
        scaling_stat=scaling_stat, mult=mult, dmg_bonus=dmg_bonus,
        cr=stats["cr"], cd=stats["cd"], def_m=def_m, res_m=res_m,
        reaction=hit.reaction, reaction_uptime=hit.reaction_uptime,
        trigger_element=hit.element, em=stats.get("em", 0.0),
        reaction_bonus=rb, char_level=char.level,
        em_scaling=(hit.scaling == "em"), base_bonus=base_b,
        reaction_crit=reaction_crit, elevation=elev, additive_base=add_base, base_add_em=base_em,
    )
    return {"label": hit.label or hit.kit, "mult": mult, "element": hit.element,
            "reaction": hit.reaction, "total": detail["total"], "detail": detail}


def evaluate_character(char: Character, stats: dict, enemy, enemy_mods: dict,
                       actions=None, rot_time=None) -> dict:
    actions = char.rotation if actions is None else actions
    acts = []
    total_damage = 0.0
    total_time = 0.0
    # standard ICD tracking per (reaction): hit count resets when 2.5s elapsed
    icd_state: dict = {}
    for action in actions:
        hits = []
        action_damage = 0.0
        for hit in action.hits:
            h = evaluate_hit(char, stats, enemy, enemy_mods, hit)
            if hit.icd and hit.reaction and h.get("reaction") :
                key = (char.name, hit.reaction)
                cnt, t0 = icd_state.get(key, (0, total_time))
                if total_time - t0 >= 2.5:
                    cnt, t0 = 0, total_time
                cnt += 1
                if cnt > 3:  # standard ICD: 3 hits / 2.5s
                    h = {**h, "total": h["total"] - h["detail"]["reaction_add"] if h.get("detail") else h["total"]}
                    h["total"] = (h.get("detail") or {}).get("total", h["total"])
                    # remove reaction portion: recompute as body only
                    d = h.get("detail")
                    if d:
                        h["total"] = d["total"] - d["reaction_add"]
                icd_state[key] = (cnt, t0)
            hits.append(h)
            action_damage += h["total"]
        total_damage += action_damage
        total_time += action.time
        acts.append({"name": action.name, "time": action.time,
                     "damage": action_damage, "hits": hits})
    if rot_time is None:
        rot_time = char.rotation_time or total_time
    dps = total_damage / rot_time if rot_time > 0 else 0.0
    return {"character": char.name, "element": char.element,
            "rotation_time": rot_time, "rotation_damage": total_damage,
            "dps": dps, "actions": acts}


def evaluate_team(team: Team, stats_map: dict, enemy_mods: dict) -> dict:
    if team.team_rotation:
        by_name = {c.name.lower(): c for c in team.characters}
        per_char_actions: dict[str, list] = {c.name: [] for c in team.characters}
        for step in team.team_rotation:
            char = by_name.get(step.character.lower())
            if char is None:
                raise ValueError(f"team_rotation references unknown character '{step.character}'")
            action = next((a for a in char.rotation if a.name == step.action), None)
            if action is None:
                raise ValueError(f"{char.name}: team_rotation references unknown action '{step.action}'")
            per_char_actions[char.name].append(action)
        evals = {c.name: evaluate_character(c, stats_map[c.name], team.settings.enemy,
                                             enemy_mods, actions=per_char_actions[c.name])
                 for c in team.characters}
        # walk the steps, assigning start time + evaluated damage to each
        cursors = {name: 0 for name in evals}
        timeline = []
        start = 0.0
        for step in team.team_rotation:
            char = by_name[step.character.lower()]
            ev = evals[char.name]["actions"][cursors[char.name]]
            cursors[char.name] += 1
            time = step.time or ev["time"]
            timeline.append({"start": start, "character": char.name,
                             "action": step.action, "time": time,
                             "damage": ev["damage"], "hits": ev["hits"]})
            start += time
        total_time = team.team_rotation_time or start
        chars = []
        for c in team.characters:
            ev = evals[c.name]
            dps = ev["rotation_damage"] / total_time if total_time > 0 else 0.0
            chars.append({**ev, "rotation_time": total_time, "dps": dps})
        return {
            "team": team.name,
            "team_dps": sum(c["dps"] for c in chars),
            "characters": chars,
            "team_rotation": {"time": total_time, "steps": timeline},
        }
    chars = []
    for char in team.characters:
        chars.append(evaluate_character(char, stats_map[char.name],
                                        team.settings.enemy, enemy_mods))
    return {
        "team": team.name,
        "team_dps": sum(c["dps"] for c in chars),
        "characters": chars,
    }
