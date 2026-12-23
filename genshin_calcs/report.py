"""Human-readable and JSON reporting for calculation results."""
from __future__ import annotations

import json


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def format_report(team, stats_map, enemy_mods, result) -> str:
    lines: list[str] = []
    enemy = team.settings.enemy
    lines.append(f"=== Team: {team.name} (standard: {team.settings.standard}) ===")
    lines.append(f"Enemy: level {enemy.level}, res {enemy.res}, "
                 f"res shred {enemy_mods.get('enemy_res_shred', 0.0) + enemy.res_shred:.0%}, "
                 f"def shred {enemy_mods.get('enemy_def_shred', 0.0) + enemy.def_shred:.0%}")
    lines.append("")
    for char in team.characters:
        s = stats_map[char.name]
        lines.append(f"--- {char.name} ({char.element}, Lv{char.level}) "
                     f"w/ {char.weapon.name} ---")
        lines.append(
            f"  ATK {s['atk']:.0f} (base {s['base_atk']:.0f}) | HP {s['hp']:.0f} | DEF {s['def']:.0f}"
        )
        lines.append(
            f"  CR {_fmt_pct(s['cr'])} | CD {_fmt_pct(s['cd'])} | EM {s.get('em', 0):.0f} | ER {_fmt_pct(s.get('er', 0))}"
        )
        dmg_bits = [f"{k}={_fmt_pct(v)}" for k, v in s.items()
                    if k.endswith("_dmg%") and v > 0]
        if dmg_bits:
            lines.append("  DMG bonuses: " + ", ".join(dmg_bits))
    lines.append("")
    if result.get("team_rotation"):
        tr = result["team_rotation"]
        lines.append(f"=== Team rotation ({tr['time']:.1f}s) ===")
        for st in tr["steps"]:
            lines.append(f"  {st['start']:5.1f}s  {st['character']:<12} {st['action']:<18} "
                         f"{st['time']:.2f}s  {st['damage']:.0f}")
        lines.append("")
        lines.append("=== Rotation DPS ===")
    else:
        lines.append("=== Rotation DPS ===")
    for c in result["characters"]:
        lines.append(f"{c['character']}: {c['dps']:.0f} DPS "
                     f"(rotation {c['rotation_time']:.1f}s, "
                     f"dmg/rot {c['rotation_damage']:.0f})")
        for a in c["actions"]:
            hits = ", ".join(
                f"{h['label']} {h['mult'] * 100:.1f}%{(' [' + h['reaction'] + ']') if h['reaction'] else ''}"
                f" -> {h['total']:.0f}"
                for h in a["hits"]
            )
            lines.append(f"    {a['name']:<18} {a['time']:.2f}s  {a['damage']:.0f}  ({hits})")
    lines.append("")
    lines.append(f"TEAM DPS: {result['team_dps']:.0f}")
    return "\n".join(lines)


def result_to_json(team, stats_map, enemy_mods, result) -> str:
    payload = {
        "team": result["team"],
        "team_dps": result["team_dps"],
        "enemy": {
            "level": team.settings.enemy.level,
            "res": team.settings.enemy.res,
            "res_shred": enemy_mods.get("enemy_res_shred", 0.0),
            "def_shred": enemy_mods.get("enemy_def_shred", 0.0),
        },
        "characters": [],
    }
    for c in result["characters"]:
        s = stats_map[c["character"]]
        payload["characters"].append({
            "name": c["character"],
            "element": c["element"],
            "dps": c["dps"],
            "rotation_time": c["rotation_time"],
            "rotation_damage": c["rotation_damage"],
            "stats": {k: v for k, v in s.items()},
            "actions": [
                {
                    "name": a["name"], "time": a["time"], "damage": a["damage"],
                    "hits": [
                        {"label": h["label"], "mult": h["mult"], "element": h["element"],
                         "reaction": h["reaction"], "damage": h["total"]}
                        for h in a["hits"]
                    ],
                }
                for a in c["actions"]
            ],
        })
    return json.dumps(payload, indent=2)
