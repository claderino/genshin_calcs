---
layout: default
title: genshin_calcs
---

[Home](index.md) · **[Calculator](calculator.md)** · [Usage](usage.md) · [Damage model](model.md) · [Example](examples.md) · [GitHub](https://github.com/claderino/genshin_calcs)

# genshin_calcs

A Genshin Impact **theorycrafting DPS calculator** that uses the
[KQM (KeqingMains) standard](https://compendium.keqingmains.com/) for stats.

👉 **Use it right in your browser: [open the web calculator](calculator.md)** —
no install needed, it runs entirely client-side on this site.

Feed it a YAML description of a team — character kits (pasted talent text),
weapons, artifacts, and team buffs — and it computes the approximate expected
**damage per second** of a rotation, using the full damage formula with
elemental reactions. The same engine also runs as a Python CLI for scripting
and `--json` output.

## Features

- **Paste-friendly input**: kit descriptions (`1-Hit DMG 53.1%`), weapon
  passives and set bonuses are parsed from plain text, or given as
  structured fields
- **KQM standard stats**: Lv90 characters, 10/10/10 talents, enemy Lv90 / 10% RES,
  and the KQM-standard artifact substats (20 fixed + 20 liquid rolls with
  KQM average roll values)
- **Full reaction model**: vaporize/melt (amplifying), aggravate/spread
  (additive), overload/swirl/hyperbloom/… (transformative) with EM scaling
- **Per-hit rotation annotations**: element, scaling stat, damage type,
  reaction and reaction uptime
- CLI + JSON output for scripting

## Quick start

```bash
git clone https://github.com/claderino/genshin_calcs.git
cd genshin_calcs
python -m genshin_calcs calc examples/hutao_vape.yaml          # human report
python -m genshin_calcs calc examples/hutao_vape.yaml --json   # JSON
python -m genshin_calcs template --out myteam.yaml             # starter file
```

No install needed if you run from the repo root (only dependency: `PyYAML`).

See [Usage](usage.md) for the team-file schema, [Damage model](model.md) for
the exact formulas, and [Example](examples.md) for a full worked team.
