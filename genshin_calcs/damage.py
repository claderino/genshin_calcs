"""Genshin Impact damage formula (KQM compendium / wiki).

Main hit:
    dmg = scaling_stat * mult * (1 + dmg_bonus) * crit_expectation
          * DEF_mult * RES_mult
Reactions modify this per the wiki:
  - amplifying (vaporize/melt): hit * base_mult * (1 + 2.78*EM/(1400+EM) + RB)
  - additive (aggravate/spread): flat add = coef * lvl_mult * (1 + 5*EM/(EM+1200) + RB),
    affected by DMG bonus, crit, DEF, RES like the hit
  - transformative (overload/swirl/...): coef * lvl_mult * (1 + 16*EM/(EM+2000) + RB)
    * RES only (no crit, no DEF)
All percentage values are fractions.
"""
from __future__ import annotations

from . import constants as C


def def_multiplier(char_level: int, enemy_level: int, def_shred: float = 0.0) -> float:
    """DEF multiplier. def_shred is a fraction (e.g. 0.30 for 30% shred)."""
    shred = max(0.0, min(0.9, def_shred))
    return (char_level + 100) / ((char_level + 100) + (enemy_level + 100) * (1.0 - shred))


def res_multiplier(res: float, res_shred: float = 0.0) -> float:
    """RES multiplier given (possibly negative after shred) resistance."""
    r = res - res_shred
    if r < 0:
        return 1.0 - r / 2.0
    if r < 0.75:
        return 1.0 - r
    return 1.0 / (4.0 * r + 1.0)


def crit_expectation(cr: float, cd: float) -> float:
    """Expected crit multiplier: 1 + min(cr,1) * cd."""
    cr = max(0.0, min(1.0, cr))
    return 1.0 + cr * max(0.0, cd)


def level_mult(level: int) -> float:
    if level in C.REACTION_LEVEL_MULT:
        return C.REACTION_LEVEL_MULT[level]
    # only level 90 is tabulated (KQM standard); fall back to nearest
    return C.REACTION_LEVEL_MULT[max(C.REACTION_LEVEL_MULT)]


def amplifying_multiplier(reaction: str, trigger_element: str, em: float,
                           reaction_bonus: float = 0.0) -> float:
    """Total multiplier applied to the triggering hit for vape/melt."""
    base = C.AMPLIFYING[reaction][trigger_element]
    return base * (1.0 + C.em_bonus_amplifying(em) + reaction_bonus)


def additive_flat(reaction: str, em: float, level: int = 90,
                  reaction_bonus: float = 0.0) -> float:
    """Flat damage added by aggravate/spread (before DMG%/crit/DEF/RES)."""
    coef = C.ADDITIVE_COEF[reaction]
    return coef * level_mult(level) * (1.0 + C.em_bonus_additive(em) + reaction_bonus)


def transformative_damage(reaction: str, em: float, res_mult: float, level: int = 90,
                          reaction_bonus: float = 0.0, base_bonus: float = 0.0) -> float:
    """Damage of a transformative reaction instance (no crit, no DEF).

    base_bonus: fractional increase of the reaction's BASE damage
    (e.g. Nefer C1 "Base DMG +60% of EM" -> base_bonus = 0.006 * EM;
    benedictions "+0.0175% Base DMG per EM, max 14%" -> min(0.14, 0.000175*EM)).
    Per the KQM formula this multiplies the base (coef x level mult), NOT the
    (1 + EM bonus + reaction dmg%) term.
    """
    coef = C.TRANSFORMATIVE_COEF[reaction]
    return (coef * level_mult(level) * (1.0 + base_bonus)
            * (1.0 + C.em_bonus_transformative(em) + reaction_bonus)
            * res_mult)


def hit_damage(scaling_stat: float, mult: float, dmg_bonus: float, cr: float, cd: float,
               def_m: float, res_m: float,
               reaction: str | None = None, reaction_uptime: float = 1.0,
               trigger_element: str = "physical", em: float = 0.0,
               reaction_bonus: float = 0.0, char_level: int = 90,
               em_scaling: bool = False, base_bonus: float = 0.0,
               reaction_crit: tuple | None = None, elevation: float = 0.0,
               additive_base: float = 0.0, base_add_em: float = 0.0) -> dict:
    """Expected damage of one hit, including its reaction if any.

    em_scaling=True means the hit's damage is `mult * EM` (flat EM-scaled
    damage, e.g. "DMG equal to 85% of Elemental Mastery"). If such a hit is
    "considered X reaction DMG" (transformative), it scales with the
    reaction bonus but not with the EM bonus / DEF / crit, like reactions.

    Returns a dict with the breakdown: base, dmg_bonus, crit, def, res,
    reaction_mult, reaction_add, total.
    """
    crit = crit_expectation(cr, cd)
    reaction_mult = 1.0
    reaction_add = 0.0
    if reaction in C.LUNAR_REACTIONS or (em_scaling and reaction in C.TRANSFORMATIVE_COEF):
        # direct lunar damage (KQM lunar guide + gcsim pkg/enemy/damage.go):
        #   Talent% x scaling x (1+base bonus) x (1 + 6*EM/(EM+2000) + reaction dmg%)
        #   + additive base (Pale Hymn flat, added AFTER the EM bracket per gcsim)
        #   x (1 + elevation) x RES (x CRIT if enabled)
        # No DEF, no level multiplier, regular dmg% does not apply.
        t = (scaling_stat * (mult * (1.0 + base_bonus) + base_add_em * em)
             * (1.0 + C.em_bonus_lunar(em) + reaction_bonus)
             + additive_base) * (1.0 + elevation) * res_m * reaction_uptime
        if reaction_crit:
            t *= crit_expectation(reaction_crit[0], reaction_crit[1])
        return {"raw": scaling_stat * mult, "crit": 1.0, "def": 1.0, "res": res_m,
                "reaction_mult": 1.0, "reaction_add": t, "total": t}
    if em_scaling and reaction in C.TRANSFORMATIVE_COEF:
        # flat EM damage that is considered transformative reaction DMG
        reaction_add = (mult * em * (1.0 + base_bonus) * (1.0 + reaction_bonus)
                        * res_m * reaction_uptime)
        if reaction_crit:
            reaction_add *= crit_expectation(reaction_crit[0], reaction_crit[1])
        return {"raw": mult * em, "crit": 1.0, "def": 1.0, "res": res_m,
                "reaction_mult": 1.0, "reaction_add": reaction_add,
                "total": reaction_add}
    raw = scaling_stat * mult * (1.0 + dmg_bonus)
    body = raw * crit * def_m * res_m
    if reaction in C.AMPLIFYING:
        amp = amplifying_multiplier(reaction, trigger_element, em, reaction_bonus)
        u = reaction_uptime
        reaction_mult = (1.0 - u) + u * amp
        total = body * reaction_mult
    elif reaction in C.ADDITIVE_COEF:
        add = additive_flat(reaction, em, char_level, reaction_bonus)
        reaction_add = add * (1.0 + dmg_bonus) * crit * def_m * res_m * reaction_uptime
        total = body + reaction_add
    elif reaction in C.TRANSFORMATIVE_COEF:
        t = transformative_damage(reaction, em, res_m, char_level, reaction_bonus,
                                   base_bonus=base_bonus)
        if reaction_crit:
            t *= crit_expectation(reaction_crit[0], reaction_crit[1])
        reaction_add = t * reaction_uptime
        total = body + reaction_add
    else:
        total = body
    return {
        "raw": raw,
        "crit": crit,
        "def": def_m,
        "res": res_m,
        "reaction_mult": reaction_mult,
        "reaction_add": reaction_add,
        "total": total,
    }
