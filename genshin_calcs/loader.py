"""Load a team YAML file into the model, resolving names against the bundled
data/ databases (characters, weapons, artifact sets) and parsing any pasted
description text (kit / passives / set bonuses)."""
from __future__ import annotations
import re

import os

import yaml

from . import kitparser
from .models import Character, Effect, RotationStep, Settings, Team

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _load_yaml_db(filename: str) -> dict:
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    return {str(k).lower(): v for k, v in raw.items()}


def load_char_db() -> dict:
    return _load_yaml_db("characters.yaml")


def load_weapon_db() -> dict:
    return _load_yaml_db("weapons.yaml")


def load_set_db() -> dict:
    return _load_yaml_db("artifact_sets.yaml")


def _resolve_character(d: dict, char_db: dict) -> dict:
    d = dict(d)
    entry = char_db.get(str(d.get("name", "")).lower())
    if entry:
        d.setdefault("element", entry.get("element", d.get("element", "physical")))
        d.setdefault("base_atk", entry.get("base_atk", 0.0))
        d.setdefault("base_hp", entry.get("base_hp", 0.0))
        d.setdefault("base_def", entry.get("base_def", 0.0))
        asc = entry.get("ascension") or {}
        d.setdefault("ascension", asc)
        d.setdefault("kit_text", entry.get("kit_text", ""))
        d.setdefault("kit_levels", entry.get("kit_levels", {}))
        d.setdefault("skill_descs", entry.get("skill_descs", {}))
        d.setdefault("special_states", entry.get("special_states", []))
        d.setdefault("extra_effects", entry.get("extra_effects", []))
        d.setdefault("constellations", entry.get("constellations", []))
        # parse passive/constellation descriptions into structured effects when missing
        from . import kitparser as _kp
        d.setdefault("passive_effects", _kp.parse_effect_text(" ".join(
            p.get("desc", "") for p in (entry.get("passives") or []))))
        for con in d["constellations"]:
            if not con.get("effects") and con.get("desc"):
                con["effects"] = _kp.parse_effect_text(con["desc"])
        d.setdefault("talent_boost", entry.get("talent_boost", {}))
    return d


# weapon substat refine scaling (R1..R5): x1, x1.25, x1.5, x1.75, x2
REFINE_MULT = {1: 1.0, 2: 1.25, 3: 1.5, 4: 1.75, 5: 2.0}


def _resolve_weapon(d: dict, weapon_db: dict) -> dict:
    d = dict(d or {})
    entry = weapon_db.get(str(d.get("name", "")).lower())
    if entry:
        d.setdefault("base_atk", entry.get("base_atk", 0.0))
        refine = int(d.get("refine") or 1)
        sub = dict(entry.get("substat") or {})
        if sub.get("value"):
            sub["value"] = round(float(sub["value"]) * REFINE_MULT.get(refine, 1.0), 4)
        if "substat" not in d:
            d["substat"] = sub
        if not d.get("effects") and entry.get("effects"):
            d["effects"] = entry["effects"]
        rt = entry.get("refine_text") or {}
        d.setdefault("text", rt.get(str(refine)) or entry.get("text", ""))
    return d


def _resolve_artifacts(d: dict, set_db: dict) -> dict:
    return dict(d or {})


def load_team(path: str) -> Team:
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    char_db = load_char_db()
    weapon_db = load_weapon_db()
    set_db = load_set_db()

    settings = Settings.from_dict(raw.get("settings"))

    chars: list[Character] = []
    for cd in raw.get("characters", []):
        cd = _resolve_character(cd, char_db)
        cd["weapon"] = _resolve_weapon(cd.get("weapon"), weapon_db)
        cd["artifacts"] = _resolve_artifacts(cd.get("artifacts"), set_db)
        char = Character.from_dict(cd, default_level=settings.character_level,
                                   default_talents=settings.default_talents)
        # weapon level default
        if not cd.get("weapon", {}).get("level"):
            char.weapon.level = settings.weapon_level
        # parse pasted kit text into multipliers
        if char.kit_text and not char.kit:
            char.kit = kitparser.parse_kit_text(char.kit_text)
        # parse infusions (e.g. Hu Tao E: NA/CA -> Pyro for 9s) from kit/passive/constellation text
        inf = {}
        if char.kit_text:
            inf.update(kitparser.parse_infusions(char.kit_text))
        for p in char.constellations or []:
            pass
        raw_inf = cd.get("kit_infusions") or {}
        for src in [char.kit_text] + [p.get("desc", "") for p in (cd.get("passives") or [])] + [c.get("desc", "") for c in (cd.get("constellations") or [])]:
            for k, v in kitparser.parse_infusions(src or "").items():
                inf.setdefault(k, v)
        for prefix, desc in (cd.get("skill_descs") or {}).items():
            for k, v in kitparser.parse_infusions(desc or "", default_key=prefix).items():
                inf.setdefault(k, v)
        inf.update(raw_inf)
        char.kit_infusions = inf
        # structured mechanics from the character DB: unconditional extra_effects become buffs
        for ex in (cd.get("extra_effects") or []):
            try:
                val = float(ex.get("value"))
            except (TypeError, ValueError):
                continue
            if ex.get("condition"):
                continue  # conditional - needs rotation state, handled by engine notes
            mcon = re.match(r"^[Cc](\d+)", str(ex.get("source") or ""))
            if mcon and int(mcon.group(1)) > (char.constellation or 0):
                continue  # constellation-gated mechanic, not active at this cons level
            char.buffs.append(Effect(
                str(ex.get("stat", "")), val,
                scope=str(ex.get("scope", "self")),
                duration=float(ex.get("duration") or 0.0) or None,
                note=f"{ex.get('source', '?')} (db mechanics)",
            ))
        # parse pasted weapon passive text if no structured effects given
        if char.weapon.text and not char.weapon.effects:
            char.weapon.effects = [
                Effect.from_dict(e) for e in kitparser.parse_effect_text(char.weapon.text)
            ]
        # parse pasted set-bonus text for sets that are not in the bundled db
        for set_name, text in char.artifacts.set_texts.items():
            if set_name.lower() in set_db:
                continue
            for e in kitparser.parse_effect_text(text):
                char.buffs.append(Effect.from_dict({**e, "scope": "self",
                                                    "note": e.get("note", set_name)}))
        chars.append(char)

    tr = raw.get("team_rotation") or {}
    steps = [RotationStep.from_dict(s) for s in tr.get("steps", [])]
    return Team(name=str(raw.get("name", "team")), characters=chars, settings=settings,
                team_rotation=steps, team_rotation_time=float(tr.get("time", 0.0)))


def team_to_dict(team: Team) -> dict:
    """Serialise a team back to a plain dict (used for --json output)."""
    return {
        "name": team.name,
        "settings": {
            "standard": team.settings.standard,
            "character_level": team.settings.character_level,
            "default_talents": team.settings.default_talents,
            "weapon_level": team.settings.weapon_level,
            "enemy": {"level": team.settings.enemy.level, "res": team.settings.enemy.res},
            "min_swap_time": team.settings.min_swap_time,
        },
        "characters": [
            {
                "name": c.name,
                "element": c.element,
                "level": c.level,
                "weapon": c.weapon.name,
                "talents": c.talents,
                "kit_labels": sorted(c.kit),
                "rotation_time": c.rotation_time,
            }
            for c in team.characters
        ],
    }
