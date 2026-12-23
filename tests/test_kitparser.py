"""Tests for the kit / effect text parsers."""
from genshin_calcs import kitparser


def test_parse_kit_text():
    text = """
    Normal Attack: Spear of Wangsheng
    1-Hit DMG 53.1%
    2-Hit DMG: 58.9%
    Charged Attack DMG 135.6%
    Blood Blossom DMG 135.6% x1
    Level 10 something
    """
    kit = kitparser.parse_kit_text(text)
    assert abs(kit["1-Hit DMG"] - 0.531) < 1e-9
    assert abs(kit["2-Hit DMG"] - 0.589) < 1e-9
    assert abs(kit["Charged Attack DMG"] - 1.356) < 1e-9
    assert abs(kit["Blood Blossom DMG"] - 1.356) < 1e-9
    assert "Level 10 something" not in kit


def test_parse_effect_text_stats():
    text = "HP increased by 20%. ATK increased by 12%. Energy Recharge increased by 30%."
    effs = kitparser.parse_effect_text(text)
    stats = {e["stat"]: e["value"] for e in effs}
    assert abs(stats["hp%"] - 0.20) < 1e-9
    assert abs(stats["atk%"] - 0.12) < 1e-9
    assert abs(stats["er"] - 0.30) < 1e-9


def test_parse_effect_text_dmg_and_reactions():
    text = ("Increases Pyro DMG Bonus by 15%. Increases Overloaded and Burning DMG by 50%. "
            "Increases Vaporize and Melt DMG by 15%. Increases Elemental Burst DMG by 25% of Energy Recharge.")
    effs = kitparser.parse_effect_text(text)
    stats = {}
    for e in effs:
        stats.setdefault(e["stat"], 0)
        stats[e["stat"]] += e["value"]
    assert abs(stats["pyro_dmg%"] - 0.15) < 1e-9
    assert abs(stats["overload_dmg%"] - 0.50) < 1e-9
    assert abs(stats["burning_dmg%"] - 0.50) < 1e-9
    assert abs(stats["vaporize_dmg%"] - 0.15) < 1e-9
    assert abs(stats["melt_dmg%"] - 0.15) < 1e-9


def test_parse_effect_text_atk_from_hp():
    text = "provides an ATK Bonus based on 0.8% of the wielder's Max HP."
    effs = kitparser.parse_effect_text(text)
    assert any(e["stat"] == "atk_from_hp" and abs(e["value"] - 0.008) < 1e-9 for e in effs)


def test_parse_effect_text_flat():
    effs = kitparser.parse_effect_text("Elemental Mastery +165. CRIT Rate +3.9%.")
    stats = {e["stat"]: e["value"] for e in effs}
    assert stats["em"] == 165.0
    assert abs(stats["cr"] - 0.039) < 1e-9
