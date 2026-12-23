"""End-to-end: load the example team, compute DPS, sanity-check the output."""
import json
import os

from genshin_calcs import loader, rotation, stats

EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "examples", "hutao_vape.yaml")


def test_example_team_runs():
    team = loader.load_team(EXAMPLE)
    assert len(team.characters) == 4
    assert team.characters[0].name == "Hu Tao"
    # kit auto-filled from the db and parsed
    assert "NA Charged Attack" in team.characters[0].kit
    assert team.characters[0].base_atk == 106.4
    # weapon db resolved
    assert abs(team.characters[0].weapon.base_atk - 608) < 1

    set_db = loader.load_set_db()
    stats_map, enemy_mods = stats.compute_all_stats(team, set_db)
    result = rotation.evaluate_team(team, stats_map, enemy_mods)

    assert result["team_dps"] > 0
    for c in result["characters"]:
        assert c["dps"] > 0
        assert c["rotation_time"] == 18
    # Hu Tao should be the main damage dealer in this team
    dps_by_name = {c["character"]: c["dps"] for c in result["characters"]}
    assert dps_by_name["Hu Tao"] == max(dps_by_name.values())
    # Zhongli shield shred counted exactly once: 0.20 * 0.95 uptime
    assert abs(enemy_mods.get("enemy_res_shred", 0) - 0.19) < 1e-9


def test_example_json_serialisable():
    from genshin_calcs import report
    team = loader.load_team(EXAMPLE)
    set_db = loader.load_set_db()
    stats_map, enemy_mods = stats.compute_all_stats(team, set_db)
    result = rotation.evaluate_team(team, stats_map, enemy_mods)
    payload = json.loads(report.result_to_json(team, stats_map, enemy_mods, result))
    assert payload["team_dps"] > 0
    assert len(payload["characters"]) == 4
