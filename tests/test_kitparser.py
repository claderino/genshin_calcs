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


def test_parse_kit_text_label_colon_comma_and_star_count():
    kit = kitparser.parse_kit_text(
        "Q Skill DMG: Melee 835.20%\n"
        "4-Hit DMG 27.88%*4\n"
        "Skill DMG 192.30% x2"
    )
    assert abs(kit["Q Skill DMG: Melee"] - 8.352) < 1e-9
    assert abs(kit["4-Hit DMG"] - 4 * 0.2788) < 1e-9
    assert abs(kit["Skill DMG"] - 2 * 1.923) < 1e-9


def test_parse_kit_text_excludes_non_damage_lines():
    text = (
        "E Shield DMG Absorption 322461.63%\n"
        "Charged Attack Charging Stamina Drain 1815.00%\n"
        "Pyro DMG Bonus 40.00%\n"
        "Q Bloom, Hyperbloom, and Burgeon DMG Increase 499.97%\n"
        "Damage Reduction 20.00%\n"
        "Conversion Ratio 33.00%\n"
        "Healing 1000.00%\n"
        "CD Reduction 12.00%\n"
        "Skill DMG 192.30%"
    )
    kit = kitparser.parse_kit_text(text)
    assert list(kit.keys()) == ["Skill DMG"]
    assert abs(kit["Skill DMG"] - 1.923) < 1e-9


def test_parse_infusions_conversion_phrasings():
    cases = [
        ("Normal Attacks deal Nightsoul-aligned Pyro DMG.", "pyro"),
        ("attacks will deal Geo DMG instead.", "geo"),
        ("her attacks deal Electro DMG that cannot be overridden by other Elemental infusions.", "electro"),
        ("the character gains a Hydro infusion.", "hydro"),
        ("the character gains an Anemo Infusion for 10s.", "anemo"),
        ("imbues characters within the AoE with Pyro.", "pyro"),
        ("imbues them with Anemo.", "anemo"),
        ("Normal and Charged Attack DMG is converted into AoE Hydro DMG.", "hydro"),
        ("Q is replaced by X, dealing AoE Cryo DMG that cannot be overridden.", "cryo"),
        ("Normal Attacks become Anemo DMG for 12s.", "anemo"),
    ]
    for text, elem in cases:
        inf = kitparser.parse_infusions(text)
        assert inf, text
        entry = list(inf.values())[0]
        assert entry["element"] == elem, (text, entry)


def test_parse_infusions_plunging_na_ca_tokens_and_override_flag():
    inf = kitparser.parse_infusions(
        "NA/CA/Plunging Attack AoE is converted to Dendro DMG that cannot be overridden for 12s."
    )
    e = inf["self"]
    assert e["element"] == "dendro"
    assert set(e["types"]) == {"na", "ca", "plunge"}  # "Plunging" maps to plunge
    assert e["duration"] == 12.0
    assert e.get("cannot_be_overridden") is True


def test_parse_infusions_param_only_duration_stays_null():
    inf = kitparser.parse_infusions("Imbues characters within the AoE with Pyro.")
    e = inf["self"]
    assert e["element"] == "pyro"
    assert set(e["types"]) == {"na", "ca", "plunge"}  # imbue with no attack words -> na/ca/plunge
    assert e["duration"] is None  # param-table durations are not in the text
    assert "cannot_be_overridden" not in e


def test_parse_effect_text_passive_voice_def_shred():
    effs = kitparser.parse_effect_text("DEF is decreased by 30% for 6s. Have their DEF decreased by 20%.")
    shreds = [e["value"] for e in effs if e["stat"] == "enemy_def_shred"]
    assert any(abs(v - 0.30) < 1e-9 for v in shreds)
    assert any(abs(v - 0.20) < 1e-9 for v in shreds)


def test_parse_effect_text_res_shred_reversed_and_paired():
    effs = kitparser.parse_effect_text("The opponent's RES will be decreased by 40% for 6s.")
    assert any(e["stat"] == "enemy_res_shred" and abs(e["value"] - 0.4) < 1e-9 for e in effs)

    effs = kitparser.parse_effect_text("Pyro and Electro RES will be decreased by 40% for 6s.")
    stats = [e["stat"] for e in effs]
    assert "enemy_res_shred:pyro" in stats and "enemy_res_shred:electro" in stats
    # generic single-element pattern must not double-count the paired match
    assert "enemy_res_shred" not in stats

    effs = kitparser.parse_effect_text("Pyro and Electro RES decreased by 40%.")
    stats = [e["stat"] for e in effs]
    assert "enemy_res_shred:pyro" in stats and "enemy_res_shred:electro" in stats


def test_parse_effect_text_requires_is_not_res():
    effs = kitparser.parse_effect_text("This requires the enemy's DEF to be decreased by 30%.")
    assert any(e["stat"] == "enemy_def_shred" and abs(e["value"] - 0.3) < 1e-9 for e in effs)
    assert not any("res_shred" in e["stat"] for e in effs)
    assert not any(e["stat"].startswith("res:") for e in effs)


def test_parse_effect_text_percent_first_and_gains():
    effs = kitparser.parse_effect_text("40% increased CRIT Rate. Gains 40% ATK for 8s.")
    cr = [e for e in effs if e["stat"] == "cr"]
    assert cr and abs(cr[0]["value"] - 0.40) < 1e-9
    atk = [e for e in effs if e["stat"] == "atk%" and abs(e["value"] - 0.40) < 1e-9]
    assert atk and atk[0].get("duration") == 8.0
