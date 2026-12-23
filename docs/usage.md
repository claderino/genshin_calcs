---
layout: default
title: Usage
---

[Home](index.md) · **[Calculator](calculator.md)** · [Usage](usage.md) · [Damage model](model.md) · [Example](examples.md) · [GitHub](https://github.com/claderino/genshin_calcs)

# Usage

## CLI

```bash
python -m genshin_calcs calc <team.yaml> [--json]   # compute team DPS
python -m genshin_calcs template [--out FILE]       # print/write a starter template
python -m genshin_calcs parse-kit "1-Hit DMG 53.1%"   # parse pasted kit text
python -m genshin_calcs parse-effects "HP increased by 20% ..."  # parse passive text
python -m genshin_calcs db characters|weapons|sets  # list bundled data
```

## Team file schema

Top level: `name`, `settings`, `characters:` (1–4). All percentages are
fractions (`0.466` = 46.6%).

```yaml
name: my team
settings:
  standard: kqm                 # Lv90 chars, 10/10/10 talents, Lv90 weapons
  enemy: {level: 90, res: {all: 0.10}}   # per-element res overrides possible

characters:
  - name: Hu Tao                # names in data/characters.yaml auto-fill
    talents: {na: 10, skill: 10, burst: 10}
    weapon:
      name: Staff of Homa       # names in data/weapons.yaml auto-fill the rest
      refine: 1
      # or explicit: base_atk / substat / effects / text (parsed)
    artifacts:
      kqm_standard: true        # add KQM-standard substats on top of mains
      liquid: {cd: 8, cr: 4, atk%: 4, hp%: 4}   # 20 liquid rolls (must sum to 20)
      pieces:
        - {set: Crimson Witch of Flames, slot: flower,  main: {stat: hp, value: 4780}}
        - {set: Crimson Witch of Flames, slot: goblet,  main: {stat: pyro_dmg%, value: 0.466}}
        # ... 5 pieces total; explicit substats per piece also possible
      # set_texts: {"Some Set": "2pc: ... 4pc: ..."}  # parsed if not in db
    kit_text: |                  # pasted talent lines -> multipliers
      1-Hit DMG 53.1%
      Charged Attack DMG 135.6%
    buffs:                      # outgoing effects
      - {stat: atk_from_hp, value: 0.0626, scope: self, uptime: 0.85}
      - {stat: atk, value: 1039, scope: team, target: "Hu Tao", uptime: 0.8}
      - {stat: enemy_res_shred, value: 0.20, scope: enemy, uptime: 0.95}
    rotation:
      time: 18                  # total rotation seconds
      actions:
        - {name: N2C, time: 2.8, hits: [
            {kit: "1-Hit DMG", element: physical, dmg_type: na},
            {kit: "Charged Attack DMG", element: pyro, dmg_type: ca,
             reaction: vaporize, reaction_uptime: 1.0}]}
```

### Team-wide rotation (optional)

By default each character's DPS is computed over its own `rotation.time` and the team DPS is the sum. If you instead want one shared timeline across the whole team (e.g. a 20s rotation: Nilou E → Nilou Q → Columbina E → ... → Nefer 6×CA), add a top-level `team_rotation`. Each step references an action name from that character's own `rotation.actions`:

```yaml
team_rotation:
  time: 20                 # total rotation length (0 = sum of step times)
  steps:
    - {character: Nilou, action: E, time: 1.5}
    - {character: Nefer, action: "CA 1", time: 1.4}
```

Team DPS is then `total damage of all steps / team_rotation.time`, and the report shows the full timeline with start times. On the website this is the "Team rotation" box in the Team panel.

### Hit fields

| field | values |
|---|---|
| `kit` | label from `kit_text` (`mult` then acts as a repeat count, e.g. `mult: 5` = 5 waves) |
| `mult` | direct multiplier as fraction (`0.531`), used when no `kit` |
| `element` | `physical` `anemo` `geo` `electro` `hydro` `pyro` `cryo` `dendro` |
| `scaling` | `atk` (default) `hp` `def` `em` (flat EM-scaled damage, e.g. "DMG equal to 85% of EM"; with a transformative `reaction` it scales with the reaction bonus like reaction DMG) |
| `dmg_type` | `na` `ca` `plunge` `skill` `burst` `other` |
| `reaction` | `vaporize` `melt` `overload` `electrocharged` `superconduct` `swirl` `shattered` `bloom` `hyperbloom` `burgeon` `burning` `aggravate` `spread` |
| `reaction_uptime` | fraction of the time the reaction triggers (default 1.0) |

### Reaction crits (`<reaction>_cr` / `<reaction>_cd`)

Transformative reactions normally cannot crit. Effects like Lauma A1 (Ascendant
Gleam: "Lunar-Bloom DMG CRIT Rate +10%, CRIT DMG +20%") let them crit: set
`lunarbloom_cr: 0.10` and `lunarbloom_cd: 0.20` (scope team). The reaction then
uses the triggering character's CRIT Rate + `_cr` bonus and CRIT DMG + `_cd` bonus.

### Reaction base bonus (`<reaction>_base%`)

Per the KQM damage formula, transformative reaction damage is
`coef × levelMult × (1 + base bonus) × (1 + EM bonus + reaction DMG bonus) × RES`.
Some effects modify the reaction's **Base DMG** (e.g. Nefer C1 "Base DMG +60% of EM",
Lauma/Nefer/Columbina benedictions "+0.0175% Base DMG per EM, max 14%") — those go
into the `(1 + base bonus)` term, NOT into `<reaction>_dmg%`. Use the stat
`{reaction}_base%` (e.g. `lunarbloom_base%`) for them. Lunar-Bloom's reaction
coefficient is 4 (= 2x Bloom's 2), level multiplier 1446.85 at Lv90, and like all
transformative reactions it does not crit and ignores DEF.

### Trigger-dependent effects (uptime)

Conditional passives ("...for 12s", "when X happens") are modeled with
`uptime` = fraction of the rotation the effect is active. Effects parsed from
description text get a `duration` (seconds) attached automatically and are
converted to `uptime = duration / rotation_time` at load. You can always override
`uptime` manually on any buff row (e.g. an effect that refreshes on every trigger
should use uptime 1, not duration/rotation).

### Buff/effect fields

`{stat, value, scope, target, uptime, note}` — `scope` is `self`, `team`
(optionally `target`: a character name) or `enemy`. Useful special stats:
`atk_from_hp` (capped at 400% base ATK), `atk_from_er`, `burst_dmg_from_er`
(Emblem), `enemy_res_shred[:element]`, `enemy_def_shred`, plus all
`<element>_dmg%`, `<reaction>_dmg%`, and typed `na_dmg%`/`skill_dmg%`/…

Elemental resonance is applied automatically from team elements.

## Limitations

Rotations (and thus energy economy, ICDs, aura uptime) are defined by you —
annotate reactions with `reaction_uptime`. Weapon passives are modelled at R1;
use structured `effects` with `uptime` for conditional passives.
