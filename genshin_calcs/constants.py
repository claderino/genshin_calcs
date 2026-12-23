"""KQM-standard constants and game data tables for genshin_calcs.

Sources: KQM Calculation Compendium (compendium.keqingmains.com /
library.keqingmains.com) and the Genshin Impact wiki damage formula pages.
All percentage stats are stored as fractions (0.10 == 10%).
"""

# ---------------------------------------------------------------------------
# KQM standard artifact substats (5-star, average roll value)
# ---------------------------------------------------------------------------
SUBSTAT_ROLL_AVG = {
    "hp": 253.94,
    "atk": 16.54,
    "def": 19.68,
    "hp%": 0.0495,
    "atk%": 0.0495,
    "def%": 0.0620,
    "em": 19.82,
    "er": 0.0551,
    "cr": 0.0331,
    "cd": 0.0662,
}
SUBSTAT_TYPES = list(SUBSTAT_ROLL_AVG.keys())

# KQM standard build: 20 fixed substats (2 rolls of each of the 10 substat
# types) + 20 "liquid" rolls distributed per character.
KQM_FIXED_ROLLS = 2
KQM_LIQUID_ROLLS = 20

# Default liquid-roll allocation when a character does not specify one:
# 20 rolls -> 8 CD / 4 CR / 4 ATK% / 2 ER / 2 EM.
KQM_DEFAULT_LIQUID = {"cd": 8, "cr": 4, "atk%": 4, "er": 2, "em": 2}

# ---------------------------------------------------------------------------
# Base character stats
# ---------------------------------------------------------------------------
BASE_CRIT_RATE = 0.05
BASE_CRIT_DMG = 0.50

ELEMENTS = ["physical", "anemo", "geo", "electro", "hydro", "pyro", "cryo", "dendro"]
ELEMENTAL = [e for e in ELEMENTS if e != "physical"]

# ---------------------------------------------------------------------------
# Enemy / formula constants (KQM standard: enemy level 90, 10% all RES)
# ---------------------------------------------------------------------------
DEFAULT_ENEMY_LEVEL = 90
DEFAULT_ENEMY_RES = 0.10

# Reaction "level multiplier" (base reaction damage at coefficient 1.0).
REACTION_LEVEL_MULT = {90: 1446.85}

# Transformative reaction coefficients (x reaction level multiplier).
# Damage = coef * level_mult * (1 + 16*EM/(EM+2000) + reaction_bonus) * RES.
# KQM TCL (library.keqingmains.com/combat-mechanics/elemental-effects/transformative-reactions)
# lunar-bloom = 2x bloom per the lunar reactions guide
TRANSFORMATIVE_COEF = {
    "superconduct": 1.5, "swirl": 0.6, "electrocharged": 2.0, "shattered": 3.0,
    "overload": 2.75, "bloom": 2.0, "hyperbloom": 3.0, "burgeon": 3.0, "burning": 0.25,
    "lunarbloom": 4.0,
}

# Amplifying reactions: multiplier depends on the *triggering* element.
# Damage = hit * base_mult * (1 + 2.78*EM/(1400+EM) + reaction_bonus).
AMPLIFYING = {
    "vaporize": {"hydro": 2.0, "pyro": 1.5},
    "melt": {"pyro": 2.0, "cryo": 1.5},
}

# Additive reactions: flat damage added to the hit (can crit, uses DEF/RES).
# add = coef * level_mult * (1 + 5*EM/(EM+1200) + reaction_bonus).
ADDITIVE_COEF = {"aggravate": 1.15, "spread": 1.25}


def em_bonus_transformative(em: float) -> float:
    return 16.0 * em / (em + 2000.0)


def em_bonus_lunar(em: float) -> float:
    """EM bonus for LUNAR reactions / direct lunar damage.

    Unlike classic transformative reactions (16*EM/(EM+2000)), lunar uses
    6*EM/(EM+2000) — confirmed in gcsim (pkg/core/combat/reaction.go
    CalcSpecialReactionDmg and pkg/enemy/damage.go calcDirectReaction).
    """
    return 6.0 * em / (em + 2000.0)


def em_bonus_amplifying(em: float) -> float:
    return 2.78 * em / (1400.0 + em)


def em_bonus_additive(em: float) -> float:
    return 5.0 * em / (em + 1200.0)


# Reaction -> stat key that boosts that reaction's damage (e.g. VV swirl+60%).
# Lunar reactions (KQM lunar guide): the reaction itself deals no damage;
# lunar damage comes from abilities as DIRECT damage:
#   dmg = Talent% x scaling stat (EM for LB/LC users) x (1 + base bonus)
#         x (1 + 6*EM/(EM+2000) + lunar reaction dmg%) + additive (Pale Hymn)
#         x RES (x CRIT if enabled)
# no DEF, no level multiplier, regular dmg% does NOT apply.
LUNAR_REACTIONS = {"lunarbloom", "lunarcharged", "lunarcrystallize", "stellarglimmer"}


def reaction_crit_stats(reaction: str) -> tuple[str, str]:
    """Stat keys that allow a transformative reaction to crit and their bonus
    values, e.g. Lauma A1 Ascendant Gleam: lunarbloom_cr +10%, lunarbloom_cd +20%."""
    return reaction + "_cr", reaction + "_cd"


def reaction_elevation_stat(reaction: str) -> str:
    """'<reaction>_elevation': lunar reaction Elevation, a separate multiplier
    bracket (1 + elevation) per the KQM lunar guide (independent of dmg%)."""
    return reaction + "_elevation"


def reaction_base_stat(reaction: str) -> str:
    """Stat key holding a fractional bonus to the reaction's BASE damage
    (e.g. 'lunarbloom_base%'), per the KQM formula base x (1 + base bonus)."""
    return reaction + "_base%"


def reaction_base_em_stat(reaction: str) -> str:
    """Stat key for a coefficient added to the talent multiplier per point of
    EM (e.g. 'lunarbloom_base_em'): mult_eff = mult + value*EM. Used for effects
    like Nefer C1 'Base DMG +60% of EM' which the in-game log shows is ADDED to
    the talent multiplier, not multiplied into the base."""
    return reaction + "_base_em"


def reaction_additive_stat(reaction: str) -> str:
    """Stat key holding FLAT additive base damage for a lunar reaction
    (e.g. 'lunarbloom_additive'), per the KQM lunar guide's "Additive Base DMG
    Bonus" (Lauma Pale Hymn stacks: +X% of EM flat per stack, added to the
    base before the (1 + EM bonus + ...) multipliers)."""

    return reaction + "_additive"


def reaction_bonus_stat(reaction: str) -> str:
    return f"{reaction}_dmg%"


# Team elemental resonance effects (applied when 2+ of an element are present).
def resonance_effects(elements: list) -> list:
    from collections import Counter
    from .models import Effect

    counts = Counter(elements)
    out = []
    if counts.get("pyro", 0) >= 2:
        out.append(Effect("atk%", 0.25, scope="team", note="Pyro resonance"))
    if counts.get("hydro", 0) >= 2:
        out.append(Effect("hp%", 0.25, scope="team", note="Hydro resonance"))
    if counts.get("cryo", 0) >= 2:
        out.append(Effect("cr", 0.15, scope="team", target="enemies with Cryo aura",
                           note="Cryo resonance (vs cryo-affected enemies)"))
    if counts.get("dendro", 0) >= 2:
        out.append(Effect("em", 30.0, scope="team", uptime=0.3, note="Dendro resonance (30 EM for 6s after bloom/quicken/burning)"))
    if len(set(elements)) >= 4:
        out.append(Effect("all_res%", 0.15, scope="team", note="Protective Canopy (4 unique elements)"))
    if counts.get("geo", 0) >= 2:
        out.append(Effect("all_dmg%", 0.15, scope="team", note="Geo resonance"))
        out.append(Effect("enemy_res_shred:geo", 0.20, scope="enemy", note="Geo resonance"))
    return out
