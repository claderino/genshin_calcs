---
layout: default
title: Damage model
---

[Home](index.md) · **[Calculator](calculator.md)** · [Usage](usage.md) · [Damage model](model.md) · [Example](examples.md) · [GitHub](https://github.com/claderino/genshin_calcs)

# Damage model

Formulas follow the [KQM Calculation Compendium](https://library.keqingmains.com/combat-mechanics/damage/damage-formula)
and the Genshin Impact wiki. Percentages are fractions throughout.

## Main hit

```
hit = scaling_stat * mult * (1 + DMG%) * (1 + CR*CD) * DEF_mult * RES_mult

DEF_mult = (lvl+100) / ((lvl+100) + (enemy_lvl+100) * (1 - def_shred))
RES_mult = 1 - r            for r < 75%
         = 1 - r/2          for r < 0
         = 1/(4r + 1)      for r >= 75%
```

`CR` is capped at 100%; expected crit multiplier is `1 + CR*CD`.
`DMG%` = `all_dmg%` + `<element>_dmg%` + typed (`na/ca/plunge/skill/burst_dmg%`).

## Reactions

Reaction base at level 90: **1446.85**.

| type | examples | formula |
|---|---|---|
| Amplifying | vaporize, melt | `hit * base * (1 + 2.78*EM/(1400+EM) + RB)` — base 2.0 (hydro→vape, pyro→melt), 1.5 (pyro→vape, cryo→melt) |
| Additive | aggravate, spread | flat add `coef * 1446.85 * (1 + 5*EM/(EM+1200) + RB)` (coef 1.75 / 1.25), then affected by DMG%, CRIT, DEF, RES like the hit |
| Transformative | overload, swirl, electro-charged, superconduct, shattered, bloom, hyperbloom, burgeon, burning | `coef * 1446.85 * (1 + 16*EM/(EM+2000) + RB) * RES_mult` — no crit, no DEF. Coefs: 4.0, 1.2, 2.4, 0.5, 3.0, 2.0, 3.0, 3.0, 0.5 |

`RB` is the matching reaction bonus (`vaporize_dmg%`, `swirl_dmg%`, …, e.g.
from Viridescent Venerer or Crimson Witch). `reaction_uptime` blends reacted and
unreacted damage linearly.

## DPS

```
character DPS = sum(expected damage of all hits in rotation) / rotation_time
team DPS      = sum of character DPS
```

## KQM standard assumptions

- Character level 90, talents 10/10/10, weapon level 90 (R1 passives)
- Enemy level 90, 10% RES (all elements), no DEF shred unless declared
- Artifact substats: **20 fixed rolls** (2 of each of the 10 substat types)
  plus **20 liquid rolls** allocated per character (`liquid:` in the team
  file; default 8 CD / 4 CR / 4 ATK% / 2 ER / 2 EM)
- KQM average 5★ substat roll values:

| stat | avg roll | stat | avg roll |
|---|---|---|---|
| HP | 253.94 | EM | 19.82 |
| ATK | 16.54 | ER | 5.51% |
| DEF | 19.68 | CR | 3.31% |
| HP% | 4.95% | CD | 6.62% |
| ATK% | 4.95% | DEF% | 6.20% |


## References

Reaction multipliers, RES/DEF formulas, EM bonuses and crit rules follow the [KQM Theorycrafting Library](https://library.keqingmains.com/combat-mechanics) (transformative reaction multipliers, additive 1.15/1.25, amplifying 2.0/1.5, RES and DEF formulas). Lunar-Bloom uses 2x Bloom's multiplier; lunar base-DMG bonuses (Nefer C1, benedictions) multiply the reaction base per the KQM formula; lunar-bloom crits (Lauma A1) use `<reaction>_cr`/`_cd` bonuses.
