#!/usr/bin/env python3
"""Fetch structured Genshin Impact game data and regenerate the bundled db:
  data/characters.yaml  (element, rarity, lv90 base stats, ascension, kit_text)
  data/weapons.yaml     (base ATK @90, substat, passive text @R1)
  data/artifact_sets.yaml (2pc/4pc bonus texts + parsed effects)

Sources:
  - genshin-db (npm)            -> metadata + lv90 base stats (base*curve + promotion)
  - Milkve/GenshinData mirror   -> talent multipliers (ProudSkill ParamList),
                                   weapon passives, artifact set texts (TextMap EN)

Usage:
    python scripts/fetch_data.py            # download (cached in data/_src) + regenerate
    python scripts/fetch_data.py --no-fetch # use cached data/_src only

Generated values win over the old hand-written yaml; hand-written structured
`effects` are kept only where the generated parse produced none.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "_src"
GD = "https://raw.githubusercontent.com/Milkve/GenshinData/master"
GD_FILES = [
    "TextMap/TextEN.json",
    "ExcelBinOutput/AvatarExcelConfigData.json",
    "ExcelBinOutput/AvatarSkillDepotExcelConfigData.json",
    "ExcelBinOutput/AvatarSkillExcelConfigData.json",
    "ExcelBinOutput/ProudSkillExcelConfigData.json",
    "ExcelBinOutput/WeaponExcelConfigData.json",
    "ExcelBinOutput/EquipAffixExcelConfigData.json",
    "ExcelBinOutput/ReliquarySetExcelConfigData.json",
]
GDB_TARBALL = "https://registry.npmjs.org/genshin-db/-/genshin-db-5.2.17.tgz"

PROP_MAP = {
    "FIGHT_PROP_BASE_HP": "hp", "FIGHT_PROP_BASE_ATTACK": "atk", "FIGHT_PROP_BASE_DEFENSE": "def",
    "FIGHT_PROP_HP_PERCENT": "hp%", "FIGHT_PROP_ATTACK_PERCENT": "atk%", "FIGHT_PROP_DEFENSE_PERCENT": "def%",
    "FIGHT_PROP_ELEMENT_MASTERY": "em", "FIGHT_PROP_ENERGY_RECHARGE": "er", "FIGHT_PROP_CHARGE_EFFICIENCY": "er",
    "FIGHT_PROP_CRITICAL": "cr", "FIGHT_PROP_CRITICAL_HURT": "cd",
    "FIGHT_PROP_HEAL_ADD": "healing%", "FIGHT_PROP_PHYSICAL_ADD_HURT": "physical_dmg%",
    "FIGHT_PROP_PHYSICAL_SUB_HURT": None,
}
TAG_RE = re.compile(r"<[^>]+>")
PARAM_RE = re.compile(r"\{param(\d+)(?::([^}]*))?\}")
ELEMENT_RE = re.compile(r"\b(Pyro|Hydro|Anemo|Electro|Cryo|Geo|Dendro)\s+DMG\b", re.I)


def download():
    SRC.mkdir(parents=True, exist_ok=True)
    for f in GD_FILES:
        dest = SRC / Path(f).name
        if not dest.exists():
            print("fetch", f)
            urllib.request.urlretrieve(f"{GD}/{f}", dest)
    trimmed = SRC / "genshin-db-trimmed.json"
    if not trimmed.exists():
        print("fetch genshin-db npm package")
        raw = urllib.request.urlopen(GDB_TARBALL, timeout=120).read()
        tf = tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz")
        data = json.load(tf.extractfile("package/src/min/data.min.json"))
        keep = {
            "characters_meta": data["data"]["English"]["characters"],
            "weapons_meta": data["data"]["English"]["weapons"],
            "talents_meta": data["data"]["English"]["talents"],
            "stats": data["stats"],
            "curve": data["curve"],
        }
        trimmed.write_text(json.dumps(keep))
    print("cache ready")


def load_src(name):
    return json.load(open(SRC / name, encoding="utf-8"))


def clean(s):
    s = re.sub(r"\{LAYOUT_[^}]*\}", "", s or "")
    return TAG_RE.sub("", s).replace("\\n", "\n").strip()


def subst_text(desc, params):
    def rep(m):
        idx = int(m.group(1)) - 1
        fmt = m.group(2) or ""
        if 0 <= idx < len(params):
            v = params[idx]
            return f"{v * 100:.4g}%" if "P" in fmt else f"{v:.6g}"
        return ""
    return PARAM_RE.sub(rep, desc)


def curve_table(curve_root, category):
    """{level: {curveType: value}} from genshin-db root curve[category]."""
    return {int(l): {k: v for k, v in d.items()} for l, d in curve_root.get(category, {}).items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    args = ap.parse_args()
    if not args.no_fetch:
        download()

    sys.path.insert(0, str(ROOT))
    from genshin_calcs import kitparser

    gdb = load_src("genshin-db-trimmed.json")
    tm = load_src("TextEN.json")
    t = lambda h: clean(tm.get(str(h), ""))
    chars_meta = gdb["characters_meta"]          # slug -> meta (name, elementText, rarity, weaponText, substatText)
    weapons_meta = gdb["weapons_meta"]
    stats = gdb["stats"]
    av_curves = curve_table(gdb["curve"], "characters")
    w_curves = curve_table(gdb["curve"], "weapons")

    avatars = load_src("AvatarExcelConfigData.json")
    depots = {d["Id"]: d for d in load_src("AvatarSkillDepotExcelConfigData.json")}
    skills = {s["Id"]: s for s in load_src("AvatarSkillExcelConfigData.json")}
    proud = load_src("ProudSkillExcelConfigData.json")
    weapons_gd = load_src("WeaponExcelConfigData.json")
    affixes = load_src("EquipAffixExcelConfigData.json")
    affix_by_id = {}
    for e in affixes:
        affix_by_id.setdefault(e["Id"], []).append(e)
    sets_gd = load_src("ReliquarySetExcelConfigData.json")

    name_to_slug = {m["name"]: slug for slug, m in chars_meta.items()}
    talents_meta = gdb.get("talents_meta", {})
    proud_by_group = {}
    for p in proud:
        proud_by_group.setdefault(p["ProudSkillGroupId"], {})[p["Level"]] = p

    # fallback match: avatar <-> character slug via combat skill names
    def avatar_skill_names(a):
        depot = depots.get(a.get("SkillDepotId"))
        if not depot:
            return set()
        ids = [s for s in depot.get("Skills", []) if s] + [depot.get("EnergySkill") or 0]
        out = set()
        for sid in ids:
            s = skills.get(sid)
            if s:
                nm = t(s.get("NameTextMapHash"))
                if nm:
                    out.add(nm)
        return out

    skillname_to_avatar = {}
    for a in avatars:
        for nm in avatar_skill_names(a):
            skillname_to_avatar.setdefault(nm, a)

    def slug_for_avatar(a):
        nm = t(a.get("NameTextMapHash"))
        if nm in name_to_slug:
            return name_to_slug[nm]
        # fallback: match via this avatar's skill names against genshin-db talent names
        ans = avatar_skill_names(a)
        for slug, tm_entry in talents_meta.items():
            combat_names = {tm_entry[k]["name"] for k in ("combat1", "combat2", "combat3") if k in tm_entry}
            if combat_names and combat_names & ans:
                return slug
        return ""

    def stat90(base, curve_name, promo_add, table):
        return base * table.get(90, {}).get(curve_name, 1.0) + promo_add

    # ---------------- characters ----------------
    chars = {}
    for a in avatars:
        name = t(a.get("NameTextMapHash"))
        if not name or a.get("Id", 0) < 10000000 or "test" in name.lower():
            continue
        if a.get("QualityType") not in ("QUALITY_ORANGE", "QUALITY_PURPLE"):
            continue
        depot = depots.get(a.get("SkillDepotId"))
        if not depot:
            continue
        slug = slug_for_avatar(a)
        if not slug:
            continue
        meta = chars_meta.get(slug, {})
        cstats = stats["characters"].get(slug, {})
        base = cstats.get("base", {})
        promo = {p["maxlevel"]: p for p in cstats.get("promotion", [])}
        p90 = promo.get(90, {})
        p80 = promo.get(80, p90)
        cc = cstats.get("curve", {})
        base_hp = stat90(base.get("hp", 0), cc.get("hp", ""), p90.get("hp", 0), av_curves)
        base_atk = stat90(base.get("attack", 0), cc.get("attack", ""), p90.get("attack", 0), av_curves)
        base_def = stat90(base.get("defense", 0), cc.get("defense", ""), p90.get("defense", 0), av_curves)
        sub_stat = PROP_MAP.get(meta.get("substatType", ""), "")
        asc_value = p90.get("specialized", 0) or p80.get("specialized", 0)

        # element: prefer genshin-db, fallback to skill text
        element = (meta.get("elementText") or "").lower()
        skill_ids = [s for s in depot.get("Skills", []) if s] + [depot.get("EnergySkill") or 0]
        skill_ids = [s for s in skill_ids if s]
        if not element:
            for sid in skill_ids:
                m = ELEMENT_RE.search(t(skills[sid].get("DescTextMapHash")) if sid in skills else "")
                if m:
                    element = m.group(1).lower()
                    break

        # kit text at talent level 10 (labels from ParamDescList via TextMap)
        kit_lines = []
        prefixes = ["NA", "E", "Q"]
        for i, sid in enumerate(skill_ids[:3]):
            s = skills.get(sid)
            if not s:
                continue
            group = proud_by_group.get(s.get("ProudSkillGroupId", 0), {})
            lvl = group.get(10) or (group.get(max(group)) if group else None)
            if not lvl:
                continue
            params = lvl.get("ParamList", [])
            for h in lvl.get("ParamDescList", []):
                raw = tm.get(str(h), "")
                if "|" not in raw:
                    continue
                label, ph = raw.split("|", 1)
                label = clean(label)
                label = re.sub(r"\{[^}]*\}", "", label).replace("#", " ")
                label = re.sub(r"\s+", " ", label).strip()
                if "COST" in label.upper():
                    continue
                if "DMG" not in label.upper() and "CHARGED ATTACK" not in label.upper():
                    continue
                idxs = [int(x) - 1 for x in re.findall(r"param(\d+)", ph)]
                if not all(0 <= j < len(params) for j in idxs):
                    continue
                v = sum(params[j] for j in idxs)
                mult = re.search(r"[×x]\s*(\d+)\s*$", ph)
                if mult:
                    v *= int(mult.group(1))
                if v > 0:
                    kit_lines.append(f"{prefixes[i]} {label} {v * 100:.2f}%")
        kit_text = "\n".join(kit_lines)

        chars[(meta.get("name") or name).lower()] = {
            "name": meta.get("name") or name,
            "element": element or "physical",
            "rarity": meta.get("rarity", 5 if a.get("QualityType") == "QUALITY_ORANGE" else 4),
            "weapon_type": (meta.get("weaponText") or a.get("WeaponType", "")).lower(),
            "base_atk": round(base_atk, 1),
            "base_hp": round(base_hp, 1),
            "base_def": round(base_def, 1),
            "ascension": {"stat": sub_stat, "value": asc_value} if sub_stat else {},
            "kit_text": kit_text,
        }

    # ---------------- weapons ----------------
    wmeta_by_name = {m["name"]: slug for slug, m in weapons_meta.items()}
    weap = {}
    for w in weapons_gd:
        if w.get("ItemType") != "ITEM_WEAPON":
            continue
        name = t(w.get("NameTextMapHash"))
        if not name:
            continue
        slug = wmeta_by_name.get(name, "")
        wstats = stats["weapons"].get(slug, {})
        base = wstats.get("base", {})
        promo = {p["maxlevel"]: p for p in wstats.get("promotion", [])}
        p90 = promo.get(90, {})
        cc = wstats.get("curve", {})
        base_atk = stat90(base.get("attack", 0), cc.get("attack", ""), p90.get("attack", 0), w_curves)
        sub_prop = wstats.get("specialized", "")
        sub_stat = PROP_MAP.get(sub_prop, "")
        sub_val = base.get("specialized", 0) * w_curves.get(90, {}).get(cc.get("specialized", ""), 1.0)
        text = ""
        affix_id = (w.get("SkillAffix") or [0])[0]
        for e in affix_by_id.get(affix_id, []):
            if e["AffixId"] == affix_id * 10:  # R1
                text = clean(subst_text(t(e.get("DescTextMapHash")), e.get("ParamList", [])))
                break
        weap[name.lower()] = {
            "name": name,
            "rarity": w.get("RankLevel", 0),
            "weapon_type": (w.get("WeaponType") or "").replace("WEAPON_", "").lower(),
            "base_atk": round(base_atk, 1),
            "substat": {"stat": sub_stat, "value": round(sub_val, 4)} if sub_stat else {},
            "text": text,
        }

    # ---------------- artifact sets ----------------
    setdb = {}
    for s in sets_gd:
        affix_id = s.get("EquipAffixId", 0)
        entries = affix_by_id.get(affix_id, [])
        if not entries:
            continue
        name = t(entries[0].get("NameTextMapHash"))
        if not name:
            continue
        text = {}
        effects = {}
        for idx, pc in enumerate(s.get("SetNeedNum", [])):
            e = next((x for x in entries if x["AffixId"] == affix_id * 10 + idx), None)
            if not e:
                continue
            raw = clean(subst_text(t(e.get("DescTextMapHash")), e.get("ParamList", [])))
            text[str(pc)] = raw
            parsed = kitparser.parse_effect_text(raw)
            if parsed:
                effects[str(pc)] = parsed
        entry = {"name": name, "text": text}
        if effects:
            entry["effects"] = effects
        setdb[name.lower()] = entry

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
        print(f"wrote data/{fname}: {len(merged)} entries")


if __name__ == "__main__":
    main()
