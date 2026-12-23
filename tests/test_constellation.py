"""Constellation support: talent-level boosts + parsed con effects."""
import os

from genshin_calcs import loader, rotation, stats
from genshin_calcs.models import Hit

EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "examples", "hutao_vape.yaml")


def _team():
    return loader.load_team(EXAMPLE)


def test_talent_boost_c3_c5():
    team = _team()
    hu = team.characters[0]
    assert hu.talent_boost == {"3": "skill", "5": "burst"}
    hu.constellation = 0
    assert rotation.effective_talent_level(hu, "skill") == 10
    hu.constellation = 3
    assert rotation.effective_talent_level(hu, "skill") == 13
    assert rotation.effective_talent_level(hu, "burst") == 10
    hu.constellation = 6
    assert rotation.effective_talent_level(hu, "burst") == 13
    assert rotation.effective_talent_level(hu, "na") == 10


def test_kit_levels_used_at_boosted_level():
    team = _team()
    hu = team.characters[0]
    set_db = loader.load_set_db()
    stats_map, enemy_mods = stats.compute_all_stats(team, set_db)
    hit_c0 = Hit(label="E", kit="E Blood Blossom DMG", element="pyro", dmg_type="skill")
    r0 = rotation.evaluate_hit(hu, stats_map["Hu Tao"], team.settings.enemy, enemy_mods, hit_c0)
    hu.constellation = 3
    stats_map, enemy_mods = stats.compute_all_stats(team, set_db)
    r3 = rotation.evaluate_hit(hu, stats_map["Hu Tao"], team.settings.enemy, enemy_mods, hit_c0)
    lvl10 = hu.kit_levels["E"]["Blood Blossom DMG"][9]
    lvl13 = hu.kit_levels["E"]["Blood Blossom DMG"][12]
    assert lvl13 > lvl10
    # damage ratio should track the multiplier ratio (same stats otherwise)
    assert abs((r3["total"] / r0["total"]) - (lvl13 / lvl10)) < 0.02


def test_constellation_effects_applied():
    team = _team()
    hu = team.characters[0]
    set_db = loader.load_set_db()
    s0, _ = stats.compute_all_stats(team, set_db)
    hu.constellation = 6
    s6, _ = stats.compute_all_stats(team, set_db)
    # C4 (+12% CR team) and C6 (+20% CR under 50% HP) parsed as cr effects
    assert s6["Hu Tao"]["cr"] > s0["Hu Tao"]["cr"] + 0.30
