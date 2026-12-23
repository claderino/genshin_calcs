#!/usr/bin/env python3
"""Fetch structured Genshin Impact game data from gi.nanoka.cc (incl. beta
versions) and regenerate the bundled db:
  data/characters.yaml  (element, rarity, lv90 base stats, ascension, kit_text, beta flag)
  data/weapons.yaml     (lv90 base ATK, substat, R1 passive text, beta flag)
  data/artifact_sets.yaml (2pc/4pc texts + structured/parsed effects, beta flag)

nanoka serves static JSON at https://static.nanoka.cc/gi/<version>/en/... with
manifest.json listing versions ("latest" = beta, "live" = current live).
Entries that exist only in the beta version are marked `beta: true`.

Usage:
    python scripts/fetch_data.py            # download (cached in data/_src) + regenerate
    python scripts/fetch_data.py --no-fetch # use cached data/_src only

Generated values win over the old hand-written yaml; hand-written structured
`effects` are kept only where the generated parse produced none.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "_src"
NK = "https://static.nanoka.cc"
MANIFEST = f"{NK}/manifest.json"

PROP_MAP = {
    "FIGHT_PROP_BASE_HP": "hp", "FIGHT_PROP_BASE_ATTACK": "atk", "FIGHT_PROP_BASE_DEFENSE": "def",
    "FIGHT_PROP_HP_PERCENT": "hp%", "FIGHT_PROP_ATTACK_PERCENT": "atk%", "FIGHT_PROP_DEFENSE_PERCENT": "def%",
    "FIGHT_PROP_ELEMENT_MASTERY": "em", "FIGHT_PROP_ENERGY_RECHARGE": "er", "FIGHT_PROP_CHARGE_EFFICIENCY": "er",
    "FIGHT_PROP_CRITICAL": "cr", "FIGHT_PROP_CRITICAL_HURT": "cd",
    "FIGHT_PROP_HEAL_ADD": "healing%", "FIGHT_PROP_PHYSICAL_ADD_HURT": "physical_dmg%",
    "FIGHT_PROP_FIRE_ADD_HURT": "pyro_dmg%", "FIGHT_PROP_WATER_ADD_HURT": "hydro_dmg%",
    "FIGHT_PROP_WIND_ADD_HURT": "anemo_dmg%", "FIGHT_PROP_ELEC_ADD_HURT": "electro_dmg%",
    "FIGHT_PROP_ICE_ADD_HURT": "cryo_dmg%", "FIGHT_PROP_ROCK_ADD_HURT": "geo_dmg%",
    "FIGHT_PROP_GRASS_ADD_HURT": "dendro_dmg%", "FIGHT_PROP_PHYSICAL_SUB_HURT": None,
}
TAG_RE = re.compile(r"<[^>]+>")
LAYOUT_RE = re.compile(r"\{LAYOUT_[^}]*\}")
PARAM_RE = re.compile(r"\{param(\d+)(?::([^}]*))?\}")


def clean(s):
    return TAG_RE.sub("", LAYOUT_RE.sub("", s or "")).replace("\\n", "\n").strip()


def subst(desc, params):
    def rep(m):
        idx = int(m.group(1)) - 1
        fmt = m.group(2) or ""
        if 0 <= idx < len(params):
            v = params[idx]
            return f"{v * 100:.4g}%" if "P" in fmt else f"{v:.6g}"
        return ""
    return PARAM_RE.sub(rep, desc)


UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def fetch(url, dest):
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print("fetch", url)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        f.write(r.read())
    return dest


def load_json(path):
    return json.load(open(path, encoding="utf-8"))


def kit_label_value(raw, params):
    """Parse one 'Label|{paramN:F1P}...' template -> (label, value) or None."""
    if "|" not in raw:
        return None
    label, ph = raw.split("|", 1)
    label = re.sub(r"\{[^}]*\}", "", label).replace("#", " ")
    label = re.sub(r"\s+", " ", label).strip()
    if "COST" in label.upper():
        return None
    if "DMG" not in label.upper() and "CHARGED ATTACK" not in label.upper():
        return None
    idxs = [int(x) - 1 for x in re.findall(r"param(\d+)", ph)]
    if not idxs or not all(0 <= j < len(params) for j in idxs):
        return None
    v = sum(params[j] for j in idxs)
    mult = re.search(r"[×x]\s*(\d+)\s*$", ph)
    if mult:
        v *= int(mult.group(1))
    return label, v


def kit_lines_from_skill(skill, prefix):
    """promote entries: keys '0'.. with 'level' field; talent level 10."""
    promote = skill.get("promote") or {}
    lvl = next((v for v in promote.values() if v.get("level") == 10), None)
    if not lvl:
        return []
    params = lvl.get("param") or []
    lines = []
    for raw in lvl.get("desc") or []:
        kv = kit_label_value(raw, params)
        if kv and kv[1] > 0:
            lines.append(f"{prefix} {kv[0]} {kv[1] * 100:.2f}%")
    return lines


def kit_levels_from_skill(skill, prefix):
    """{label: [value at talent level 1..13]} for all promote levels."""
    out = {}
    for v in (skill.get("promote") or {}).values():
        lvl = v.get("level")
        if not lvl or lvl > 13:
            continue
        params = v.get("param") or []
        for raw in v.get("desc") or []:
            kv = kit_label_value(raw, params)
            if kv and kv[1] > 0:
                out.setdefault(kv[0], [0.0] * 13)[lvl - 1] = round(kv[1], 5)
    return {k: v for k, v in out.items() if any(x > 0 for x in v)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--version", default=None, help="nanoka version, default = latest (beta)")
    args = ap.parse_args()

    SRC.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT))
    from genshin_calcs import kitparser

    manifest = load_json(fetch(MANIFEST, SRC / "manifest.json"))
    gi = manifest["gi"]
    version = args.version or gi["latest"]
    live = gi.get("live", "")
    print(f"nanoka gi latest={gi['latest']} live={live} using version={version}")

    def j_index(name):
        return load_json(fetch(f"{NK}/gi/{version}/{name}", SRC / version / name))

    def j_detail(path):
        return load_json(fetch(f"{NK}/gi/{version}/en/{path}", SRC / version / "en" / path))

    char_index = j_index("character.json")
    weapon_index = j_index("weapon.json")
    artifact_index = j_index("artifact.json")
    live_char_index = load_json(fetch(f"{NK}/gi/{live}/character.json", SRC / live / "character.json")) if live and live != version else {}
    live_weapon_index = load_json(fetch(f"{NK}/gi/{live}/weapon.json", SRC / live / "weapon.json")) if live and live != version else {}
    live_artifact_index = load_json(fetch(f"{NK}/gi/{live}/artifact.json", SRC / live / "artifact.json")) if live and live != version else {}

    # ---------------- characters ----------------
    chars = {}
    for cid, meta in char_index.items():
        detail = j_detail(f"character/{cid}.json")
        name = detail.get("name") or meta.get("en", "")
        if not name:
            continue
        sm = detail.get("stats_modifier", {})
        asc = sm.get("ascension") or []
        asc_last = asc[-1] if asc else {}

        def stat90(base_key, prop):
            curve_key = base_key.replace("base_", "")
            entry = sm.get(curve_key) or {}
            levels = entry.get("levels", entry)  # chars: flat map, weapons: {base, levels}
            return detail.get(base_key, 0) * float(levels.get("90", 1.0)) + float(asc_last.get(prop, 0))

        base_hp = stat90("base_hp", "fight_prop_base_hp")
        base_atk = stat90("base_atk", "fight_prop_base_attack")
        base_def = stat90("base_def", "fight_prop_base_defense")
        asc_stat, asc_val = "", 0.0
        for prop, val in asc_last.items():
            key = PROP_MAP.get(str(prop).upper())
            if key and key not in ("hp", "atk", "def") and val:
                asc_stat, asc_val = key, float(val)

        kit_lines = []
        kit_levels = {}
        skill_names = []
        for i, skill in enumerate(detail.get("skills", [])[:3]):
            prefix = ["NA", "E", "Q"][i]
            kit_lines += kit_lines_from_skill(skill, prefix)
            kl = kit_levels_from_skill(skill, prefix)
            if kl:
                kit_levels[prefix] = kl
            skill_names.append(clean(skill.get("name", "")))
        passives = [{"name": p.get("name", ""), "desc": clean(p.get("desc", ""))}
                    for p in detail.get("passives", [])]

        # constellations: parsed effects + talent-level boosts (C3/C5 style)
        cons_out = []
        talent_boost = {}
        for ci, con in enumerate(detail.get("constellations", [])[:6], start=1):
            raw = clean(subst(con.get("desc", ""), con.get("param_list", [])))
            effs = kitparser.parse_effect_text(raw)
            # Nefer C1: "boosted by Veil of Falsehood" -> x1.4 at 5 stacks (C2 raises cap to 5, +8%/stack)
            if name.lower() == "nefer" and ci == 1:
                for e in effs:
                    if e.get("stat", "").endswith("_base_em"):
                        e["value"] = round(e["value"] * 1.4, 6)
                        e["note"] = (e.get("note", "") or "") + " (Veil x1.4 at 5 stacks)"
            cons_out.append({"name": con.get("name", f"C{ci}"), "desc": raw, "effects": effs})
            m = re.search(r"increases? the level of ([^.\n]+) by 3", raw, re.I)
            if m and ci in (3, 5):
                target = m.group(1).strip()
                for j, sn in enumerate(skill_names):
                    if sn and sn.lower() in target.lower():
                        talent_boost[str(ci)] = ["na", "skill", "burst"][j]
                        break
        chars[name.lower()] = {
            "name": name,
            "element": (detail.get("element") or "").lower(),
            "rarity": 5 if "ORANGE" in str(detail.get("rarity", "")) else 4,
            "weapon_type": str(detail.get("weapon", "")).replace("WEAPON_", "").lower(),
            "base_atk": round(base_atk, 1),
            "base_hp": round(base_hp, 1),
            "base_def": round(base_def, 1),
            "ascension": {"stat": asc_stat, "value": asc_val} if asc_stat else {},
            "kit_text": "\n".join(kit_lines),
            "kit_levels": kit_levels,
            "passives": passives,
            "constellations": cons_out,
            "talent_boost": talent_boost,
            "icon": detail.get("icon", ""),
            "beta": cid not in live_char_index,
        }

    # ---------------- weapons ----------------
    weap = {}
    for wid, meta in weapon_index.items():
        detail = j_detail(f"weapon/{wid}.json")
        name = meta.get("en") or detail.get("name", "")
        if not name:
            continue
        props = detail.get("weapon_prop", [])
        sub_stat, sub_val = "", 0.0
        if len(props) > 1:
            p = props[1]
            key = PROP_MAP.get(p.get("prop_type", ""), "")
            sm = detail.get("stats_modifier", {})
            curve = (sm.get(p.get("prop_type", "").lower()) or sm.get(key) or {}).get("levels", {})
            sub_stat = key
            sub_val = p.get("init_value", 0) * float(curve.get("90", 1.0))
        ref = (detail.get("refinement") or {}).get("1") or {}
        text = clean(subst(ref.get("desc", ""), ref.get("param_list", [])))
        refine_text = {}
        for rk, rv in (detail.get("refinement") or {}).items():
            refine_text[str(rk)] = clean(subst(rv.get("desc", ""), rv.get("param_list", [])))
        weap[name.lower()] = {
            "name": name,
            "rarity": meta.get("rank", detail.get("rarity", 0)),
            "weapon_type": str(meta.get("type", "")).replace("WEAPON_", "").lower(),
            "base_atk": meta.get("atk", 0),
            "substat": {"stat": sub_stat, "value": round(sub_val, 4)} if sub_stat else {},
            "text": text,
            "refine_text": refine_text,
            "icon": detail.get("icon", ""),
            "beta": wid not in live_weapon_index,
        }

    # ---------------- artifact sets ----------------
    setdb = {}
    for aid, meta in artifact_index.items():
        detail = j_detail(f"artifact/{aid}.json")
        affixes = {a.get("affix_id"): a for a in detail.get("affix", [])}
        setname = None
        for a in detail.get("affix", []):
            nm = a.get("name")
            if isinstance(nm, dict):
                nm = nm.get("en")
            if nm:
                setname = nm
                break
        if not setname:
            continue
        need = detail.get("need", [2, 4])
        text = {}
        effects = {}
        affix_list = detail.get("affix", [])
        for idx, pc in enumerate(need):
            a = affix_list[idx] if idx < len(affix_list) else None
            if not a:
                continue
            raw = clean(subst(a.get("desc", ""), a.get("param_list", [])))
            text[str(pc)] = raw
            # structured effects: prefer parsing the (param-substituted) text,
            # which understands conditional/lunar/team-scope wording; fall back to add_props
            effs = kitparser.parse_effect_text(raw)
            if not effs:
                for ap in a.get("add_props", []):
                    key = PROP_MAP.get(ap.get("prop_type", ""))
                    if key and ap.get("value"):
                        effs.append({"stat": key, "value": float(ap["value"])})
            if effs:
                effects[str(pc)] = effs
        entry = {"name": setname, "text": text, "icon": detail.get("icon", ""), "beta": aid not in live_artifact_index}
        if effects:
            entry["effects"] = effects
        setdb[setname.lower()] = entry

    # ---------------- merge: generated wins, hand-written fills gaps ----------------
    def merge(existing, generated):
        out = dict(generated)
        for k, v in (existing or {}).items():
            if k not in out:
                out[k] = v
            elif isinstance(v, dict) and isinstance(out[k], dict):
                if not out[k].get("effects") and v.get("effects"):
                    out[k]["effects"] = v["effects"]
                for f in ("base_atk", "base_hp", "base_def", "ascension", "substat", "element"):
                    if not out[k].get(f) and v.get(f):
                        out[k][f] = v[f]
        return out

    for fname, generated in (
        ("characters.yaml", chars),
        ("weapons.yaml", weap),
        ("artifact_sets.yaml", setdb),
    ):
        p = ROOT / "data" / fname
        existing = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}
        merged = merge(existing or {}, generated)
        p.write_text(yaml.safe_dump(merged, sort_keys=True, allow_unicode=True), encoding="utf-8")
        n_beta = sum(1 for v in merged.values() if isinstance(v, dict) and v.get("beta"))
        print(f"wrote data/{fname}: {len(merged)} entries ({n_beta} beta)")


if __name__ == "__main__":
    main()
