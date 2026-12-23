"""Tests for stat aggregation incl. KQM standard substats."""
import math

from genshin_calcs import constants as C
from genshin_calcs import stats
from genshin_calcs.models import Artifacts, ArtifactPiece, Character, Team, Weapon


def _char(**kw) -> Character:
    base = dict(name="Test", element="pyro", base_atk=100, base_hp=10000, base_def=500,
                artifacts=Artifacts(use_kqm_standard=False))
    base.update(kw)
    return Character(**base)


def test_kqm_standard_substats_fixed():
    subs = stats.kqm_standard_substats(None)
    # fixed: 2 rolls of each type
    assert math.isclose(subs["cr"], 2 * C.SUBSTAT_ROLL_AVG["cr"] + 4 * C.SUBSTAT_ROLL_AVG["cr"])
    # default liquid: cd 8, cr 4, atk% 4, er 2, em 2
    assert math.isclose(subs["cd"], 2 * C.SUBSTAT_ROLL_AVG["cd"] + 8 * C.SUBSTAT_ROLL_AVG["cd"])
    assert math.isclose(subs["em"], 2 * C.SUBSTAT_ROLL_AVG["em"] + 2 * C.SUBSTAT_ROLL_AVG["em"])


def test_kqm_liquid_validation():
    try:
        stats.kqm_standard_substats({"cd": 21})
        assert False, "should raise"
    except ValueError:
        pass


def test_artifact_mains_and_kqm():
    arts = Artifacts(
        pieces=[ArtifactPiece("CW", "flower", "hp", 4780.0),
                ArtifactPiece("CW", "goblet", "pyro_dmg%", 0.466)],
        use_kqm_standard=True,
        liquid={"cd": 10, "cr": 5, "atk%": 5},
    )
    s, _, _ = stats.artifact_stats(arts, [])
    assert math.isclose(s["hp"], 4780.0 + 2 * C.SUBSTAT_ROLL_AVG["hp"])
    assert math.isclose(s["pyro_dmg%"], 0.466)
    assert math.isclose(s["cd"], 2 * C.SUBSTAT_ROLL_AVG["cd"] + 10 * C.SUBSTAT_ROLL_AVG["cd"])
    assert math.isclose(s["cr"], 2 * C.SUBSTAT_ROLL_AVG["cr"] + 5 * C.SUBSTAT_ROLL_AVG["cr"])


def test_final_atk_computation():
    char = _char(weapon=Weapon("W", base_atk=600, substat_stat="atk%", substat_value=0.331),
                 artifacts=Artifacts(use_kqm_standard=False,
                                     pieces=[ArtifactPiece("S", "plume", "atk", 311.0)]))
    team = Team(name="t", characters=[char])
    s, _ = stats.compute_all_stats(team, {})
    st = s["Test"]
    base = 700.0
    expected_atk = base * (1 + 0.331) + 311.0
    assert math.isclose(st["atk"], expected_atk)
    assert math.isclose(st["cr"], 0.05)


def test_atk_from_hp_capped():
    char = _char(base_hp=40000,
                 buffs=[__import__("genshin_calcs.models", fromlist=["Effect"]).Effect(
                     "atk_from_hp", 0.0626)],
                 artifacts=Artifacts(use_kqm_standard=False))
    char.weapon = Weapon("W", base_atk=600)
    team = Team(name="t", characters=[char])
    s, _ = stats.compute_all_stats(team, {})
    st = s["Test"]
    base = 700.0
    # 6.26% of 40000 = 2504 > cap 4*700 = 2800? no -> 2504 below cap
    assert math.isclose(st["atk"], base + 2504.0)
    # now huge HP so it caps
    char.base_hp = 100000
    s, _ = stats.compute_all_stats(team, {})
    st = s["Test"]
    assert math.isclose(st["atk"], base + 4.0 * base)


def test_team_buff_and_resonance():
    from genshin_calcs.models import Effect
    dps = _char(name="DPS")
    sup = _char(name="Sup", element="pyro",
                buffs=[Effect("atk", 1000.0, scope="team", target="DPS")])
    dps.element = "pyro"  # pyro resonance with sup
    team = Team(name="t", characters=[dps, sup])
    s, _ = stats.compute_all_stats(team, {})
    st = s["DPS"]
    # base atk 100 + 25% resonance + 1000 flat buff
    assert math.isclose(st["atk"], 100 * 1.25 + 1000.0)
