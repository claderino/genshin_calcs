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


def evaluate_hit(char: Character, stats: dict, enemy, enemy_mods: dict, hit, element_override: str | None = None, state: dict | None = None) -> dict:
    state = state if state is not None else {}
    if element_override and hit.dmg_type in ("na", "ca", "plunge"):
        hit = type(hit)(**{**hit.__dict__, "element": element_override}) if hasattr(hit, "__dict__") else hit
        if not hasattr(hit, "__dict__"):
            hit.element = element_override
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
    if state and getattr(hit, "mult_state_if", None):
        c = hit.mult_state_if
        v = state.get(c["key"], 0)
        op = c.get("op", ">")
        ok = (v > c["value"]) if op == ">" else (v >= c["value"]) if op == ">=" else (v < c["value"]) if op == "<" else (v <= c["value"]) if op == "<=" else (v == c["value"])
        if ok:
            mult = (mult or 1) * (c.get("mult") or 1)
    if state and getattr(hit, "state_mult", None):
        sm = hit.state_mult
        v = state.get(sm["key"], 0)
        pts = min(sm["cap"], v) if sm.get("cap") is not None else v
        mult = (mult or 1) * (1 + pts * (sm.get("per") or 0))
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
        reaction_crit = (min(1.0, stats["cr"] + stats.get(cr_key, 0.0)),
                         stats["cd"] + stats.get(cd_key, 0.0))
    cr = stats["cr"] + (stats.get("plunge_cr", 0.0) if hit.dmg_type == "plunge" else 0.0)
    cd = stats["cd"] + (stats.get("plunge_cd", 0.0) if hit.dmg_type == "plunge" else 0.0)
    detail = D.hit_damage(
        scaling_stat=scaling_stat, mult=mult, dmg_bonus=dmg_bonus,
        cr=cr, cd=cd, def_m=def_m, res_m=res_m,
        reaction=hit.reaction, reaction_uptime=hit.reaction_uptime,
        trigger_element=hit.element, em=stats.get("em", 0.0),
        reaction_bonus=rb, char_level=char.level,
        em_scaling=(hit.scaling == "em"), base_bonus=base_b,
        reaction_crit=reaction_crit, elevation=elev, additive_base=add_base, base_add_em=base_em,
    )
    return {"label": hit.label or hit.kit, "mult": mult, "element": hit.element,
            "reaction": hit.reaction, "total": detail["total"], "detail": detail}


def evaluate_character(char: Character, stats: dict, enemy, enemy_mods: dict,
                       actions=None, rot_time=None, infusion: dict | None = None,
                       state: dict | None = None) -> dict:
    actions = char.rotation if actions is None else actions
    state = state if state is not None else {}
    acts = []
    total_damage = 0.0
    total_time = 0.0
    # standard ICD tracking per (reaction): hit count resets when 2.5s elapsed
    icd_state: dict = {}
    for action in actions:
        hits = []
        action_damage = 0.0
        for hit in action.hits:
            ov = None
            if infusion and hit.dmg_type in infusion.get("types", []):
                ov = infusion["element"]
            h = evaluate_hit(char, stats, enemy, enemy_mods, hit, element_override=ov, state=state)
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
        if getattr(action, "state_add", None):
            for k, dv in action.state_add.items():
                state[k] = state.get(k, 0) + dv
        if getattr(action, "state_consume", None):
            for k in action.state_consume:
                state[k] = 0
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
        SPECIAL = {"dash", "walk", "jump", "swap"}
        by_name = {c.name.lower(): c for c in team.characters}
        per_char_actions: dict[str, list] = {c.name: [] for c in team.characters}
        state_by_char: dict[str, dict] = {c.name: {} for c in team.characters}
        for step in team.team_rotation:
            char = by_name.get(step.character.lower())
            if char is None:
                raise ValueError(f"team_rotation references unknown character '{step.character}'")
            if step.action.lower() in SPECIAL:
                continue  # no action needed; consumes time only
            action = next((a for a in char.rotation if a.name == step.action), None)
            if action is None:
                raise ValueError(f"{char.name}: team_rotation references unknown action '{step.action}'")
            cnt = max(1, int(getattr(step, "count", 1) or 1))
            for _ in range(cnt):
                per_char_actions[char.name].append(action)
        def infusion_for(char, action) -> dict | None:
            inf = char.kit_infusions or {}
            for key in [action.name] + [h.kit for h in action.hits if getattr(h, "kit", None)]:
                prefix = str(key).split(" ", 1)[0].upper()
                if prefix in inf:
                    return inf[prefix]
            return None
        evals = {}
        evals_inf = {}
        for c in team.characters:
            evals[c.name] = evaluate_character(c, stats_map[c.name], team.settings.enemy,
                                                enemy_mods, actions=per_char_actions[c.name],
                                                state=state_by_char[c.name])
            inf = next((infusion_for(c, a) for a in per_char_actions[c.name] if infusion_for(c, a)), None)
            evals_inf[c.name] = evaluate_character(c, stats_map[c.name], team.settings.enemy,
                                                    enemy_mods, actions=per_char_actions[c.name],
                                                    infusion=inf) if inf else evals[c.name]
        # walk the steps, assigning start time + evaluated damage to each
        cursors = {name: 0 for name in evals}
        inf_state = {}   # char -> {element, types, until}
        timeline = []
        start = 0.0
        prev_char = None
        min_swap = getattr(team.settings, "min_swap_time", 0.0) or 0.0
        for step in team.team_rotation:
            char = by_name[step.character.lower()]
            if char.name != prev_char and min_swap > 0:
                start += min_swap   # dead time spent swapping characters
            prev_char = char.name
            count = max(1, int(getattr(step, "count", 1) or 1))
            if step.action.lower() in SPECIAL:
                ev = {"time": 0.5, "damage": 0.0, "hits": []}
            else:
                ev = evals[char.name]["actions"][cursors[char.name]]
                cursors[char.name] += count
            # infusion: granted by this step's action?
            if step.action.lower() not in SPECIAL:
                action = next((a for a in char.rotation if a.name == step.action), None)
                inf = infusion_for(char, action) if action else None
                if inf:
                    dur = inf.get("duration") or 0.0
                    inf_state[char.name] = {"element": inf["element"], "types": inf.get("types", []),
                                            "until": start + dur if dur else float("inf")}
            # active infusion for this character's hits?
            active = inf_state.get(char.name)
            use_inf = active and start < active["until"]
            if use_inf and step.action.lower() not in SPECIAL:
                ev = evals_inf[char.name]["actions"][cursors[char.name] - 1]
            time = step.time or (ev["time"] * count if step.action.lower() not in SPECIAL else ev["time"])
            timeline.append({"start": start, "character": char.name,
                             "action": step.action, "time": time,
                             "damage": ev["damage"] * count, "hits": ev["hits"],
                             "count": count, "infused": bool(use_inf)})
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
