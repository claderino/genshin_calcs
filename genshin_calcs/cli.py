"""Command line interface for genshin_calcs.

Usage:
    python -m genshin_calcs calc <team.yaml> [--json]
    python -m genshin_calcs template [--out FILE]
    python -m genshin_calcs parse-kit <text-or-file>
    python -m genshin_calcs parse-effects <text-or-file>
    python -m genshin_calcs db characters|weapons|sets
"""
from __future__ import annotations

import argparse
import os
import sys

import yaml

from . import kitparser, loader, report, rotation, stats


def _read_text(arg: str) -> str:
    if os.path.isfile(arg):
        with open(arg, "r", encoding="utf-8") as f:
            return f.read()
    return arg


def cmd_calc(args) -> int:
    team = loader.load_team(args.file)
    set_db = loader.load_set_db()
    stats_map, enemy_mods = stats.compute_all_stats(team, set_db)
    result = rotation.evaluate_team(team, stats_map, enemy_mods)
    if args.json:
        print(report.result_to_json(team, stats_map, enemy_mods, result))
    else:
        print(report.format_report(team, stats_map, enemy_mods, result))
    return 0


def cmd_template(args) -> int:
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "examples", "template.yaml")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"template written to {args.out}")
    else:
        print(text)
    return 0


def cmd_parse_kit(args) -> int:
    parsed = kitparser.parse_kit_text(_read_text(args.text))
    print(yaml.safe_dump({k: round(v, 6) for k, v in parsed.items()}, sort_keys=False))
    return 0


def cmd_parse_effects(args) -> int:
    parsed = kitparser.parse_effect_text(_read_text(args.text))
    print(yaml.safe_dump(parsed, sort_keys=False))
    return 0


def cmd_db(args) -> int:
    which = args.which.lower()
    if which == "characters":
        db = loader.load_char_db()
    elif which == "weapons":
        db = loader.load_weapon_db()
    elif which == "sets":
        db = loader.load_set_db()
    else:
        print(f"unknown db '{which}' (characters|weapons|sets)", file=sys.stderr)
        return 2
    for name, entry in sorted(db.items()):
        print(f"- {name}: {entry if not isinstance(entry, dict) else {k: v for k, v in entry.items() if k != 'text'}}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="genshin-calcs",
        description="Genshin Impact theorycrafting DPS calculator (KQM standard).",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("calc", help="calculate team DPS from a team YAML file")
    c.add_argument("file", help="path to team yaml")
    c.add_argument("--json", action="store_true", help="output JSON")
    c.set_defaults(fn=cmd_calc)

    t = sub.add_parser("template", help="print (or write) a starter team YAML template")
    t.add_argument("--out", help="write template to this file instead of printing")
    t.set_defaults(fn=cmd_template)

    pk = sub.add_parser("parse-kit", help="parse pasted kit/talent text into multipliers")
    pk.add_argument("text", help="text or path to a file")
    pk.set_defaults(fn=cmd_parse_kit)

    pe = sub.add_parser("parse-effects", help="parse pasted passive/set text into effects")
    pe.add_argument("text", help="text or path to a file")
    pe.set_defaults(fn=cmd_parse_effects)

    d = sub.add_parser("db", help="list bundled database entries")
    d.add_argument("which", choices=["characters", "weapons", "sets"])
    d.set_defaults(fn=cmd_db)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
