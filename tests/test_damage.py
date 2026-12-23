"""Tests for the damage formula against known values."""
import math

from genshin_calcs import constants as C
from genshin_calcs import damage as D


def test_def_multiplier_90v90():
    # (90+100) / ((90+100) + (90+100)) = 0.5
    assert D.def_multiplier(90, 90) == 0.5


def test_def_multiplier_with_shred():
    # 30% shred: 190 / (190 + 190*0.7) = 190/323
    assert math.isclose(D.def_multiplier(90, 90, 0.30), 190 / 323)


def test_res_multiplier_bands():
    assert math.isclose(D.res_multiplier(0.10), 0.90)
    assert math.isclose(D.res_multiplier(-0.20), 1.10)          # negative: 1 - r/2
    assert math.isclose(D.res_multiplier(0.80), 1 / (4 * 0.80 + 1))  # >= 75%
    assert math.isclose(D.res_multiplier(0.10, 0.50), 1.20)        # 10%-50% = -40% -> 1.20


def test_crit_expectation():
    assert D.crit_expectation(0.05, 0.50) == 1.025
    assert D.crit_expectation(1.0, 2.0) == 3.0
    assert D.crit_expectation(1.5, 2.0) == 3.0                   # cr capped at 1


def test_amplifying_vape():
    assert D.amplifying_multiplier("vaporize", "hydro", 0) == 2.0
    assert D.amplifying_multiplier("vaporize", "pyro", 0) == 1.5
    assert D.amplifying_multiplier("melt", "pyro", 0) == 2.0
    assert D.amplifying_multiplier("melt", "cryo", 0) == 1.5
    # EM adds: 2.0 * (1 + 2.78*1000/2400)
    assert math.isclose(D.amplifying_multiplier("vaporize", "hydro", 1000),
                        2.0 * (1 + 2.78 * 1000 / 2400))


def test_transformative_swirl_0em():
    # swirl at lvl 90, 0 EM, 10% res: 0.6 * 1446.85 * 0.9 (KQM TCL)
    d = D.transformative_damage("swirl", 0, D.res_multiplier(0.10), level=90)
    assert math.isclose(d, 0.6 * 1446.85 * 0.9)


def test_transformative_hyperbloom_1000em():
    # 3 * 1446.85 * (1 + 16*1000/3000) * 0.9
    d = D.transformative_damage("hyperbloom", 1000, D.res_multiplier(0.10), level=90)
    assert math.isclose(d, 3 * 1446.85 * (1 + 16000 / 3000) * 0.9)


def test_additive_aggravate():
    add = D.additive_flat("aggravate", 0, level=90)
    assert math.isclose(add, 1.15 * 1446.85)  # aggravate 1.15 per KQM TCL


def test_hit_damage_plain():
    # 2000 ATK, 100% mult, 0 dmg bonus, 5%/50% crit, def 0.5, res 0.9
    r = D.hit_damage(2000, 1.0, 0.0, 0.05, 0.50, 0.5, 0.9)
    assert math.isclose(r["total"], 2000 * 1.025 * 0.5 * 0.9)


def test_hit_damage_vape_uptime():
    base = D.hit_damage(2000, 1.0, 0.0, 0.05, 0.50, 0.5, 0.9)
    vaped = D.hit_damage(2000, 1.0, 0.0, 0.05, 0.50, 0.5, 0.9,
                         reaction="vaporize", trigger_element="hydro", em=0)
    assert math.isclose(vaped["total"], base["total"] * 2.0)
    half = D.hit_damage(2000, 1.0, 0.0, 0.05, 0.50, 0.5, 0.9,
                        reaction="vaporize", reaction_uptime=0.5,
                        trigger_element="hydro", em=0)
    assert math.isclose(half["total"], base["total"] * 1.5)


def test_hit_damage_overload_adds_reaction():
    plain = D.hit_damage(2000, 1.0, 0.0, 0.05, 0.50, 0.5, 0.9)
    ol = D.hit_damage(2000, 1.0, 0.0, 0.05, 0.50, 0.5, 0.9,
                      reaction="overload", em=0)
    expected_add = 2.75 * 1446.85 * 0.9  # overload 2.75 per KQM TCL; transformative: res only
    assert math.isclose(ol["total"], plain["total"] + expected_add)
