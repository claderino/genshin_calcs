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

## KQM TCL combat-mechanics coverage

Checked against https://library.keqingmains.com/combat-mechanics page by page:

- **Damage formula**: `DMG = (base + additive base) x (1 + dmg% - reduction) x CRIT x DEF x RES x amplifying`; base can scale with ATK/DEF/HP/EM (`scaling` on hits) — implemented.
- **Transformative reactions**: KQM multipliers (superconduct 1.5, swirl 0.6, EC 2.0, overload 2.75, bloom 2, hyperbloom/burgeon/shatter 3, burning 0.25); `16*EM/(2000+EM)`; no crit (except via `<reaction>_cr/_cd`), no DEF — implemented.
- **Amplifying** (vape/melt 2.0/1.5, `2.78*EM/(1400+EM)`) and **additive** (spread 1.25 / aggravate 1.15, `5*EM/(1200+EM)`) — implemented.
- **Lunar reactions** (KQM lunar guide, keqingmains.com/misc/lunar): lunar reactions deal no reaction damage; lunar damage is DIRECT ability damage = `(Talent% x scaling x (1 + base bonus) + additive base) x (1 + EM bonus + lunar dmg%) x (1 + elevation) x RES (x crit)` — no DEF/level/dmg% goblets. `additive base` = flat Additive Base DMG bonuses (Lauma Pale Hymn stacks: +472.26% of Lauma's EM per stack consumed, +400% of EM from her C2), stat key `<reaction>_additive`. `base bonus` = `<reaction>_base%` (Moonsign benedictions 0.0175%/EM cap 14%, Nefer C1 60% of EM). `elevation` = `<reaction>_elevation` (separate bracket, constellation-only). Crit via `<reaction>_cr/_cd` (Lauma A1). Implemented via `LUNAR_REACTIONS`.
- **Enemy RES/DEF formulas** (incl. negative and >=75% RES branches, DEF reduction) — implemented.
- **Elemental resonance**: pyro ATK+25%, hydro HP+25%, cryo CR+15% vs cryo-affected, dendro +30 EM (6s, uptime), geo shield/dmg/RES shred, 4-unique +15% all RES — implemented.
- **ICD**: standard ICD (3 hits / 2.5s) supported opt-in per hit (`icd: true` on a reaction hit) — implemented.
- **Trigger-dependent effects**: parsed "for Ns" durations -> `uptime = duration/rotation`; manual `uptime` override — implemented.
- Not modeled (documented approximations): gauge/aura theory details, snapshot timing (approximated by uptime), enemy shields/armor EHP, energy/frames/poise, hitlag.
