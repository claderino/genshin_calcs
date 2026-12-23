"""Node-rotation features: infusions, count, special actions, min_swap_time."""
import tempfile, os, yaml
from genshin_calcs.loader import load_team
from genshin_calcs.rotation import evaluate_team
from genshin_calcs.stats import compute_all_stats

BASE = """
name: test
settings: {standard: kqm, min_swap_time: 0.4}
characters:
  - name: Hutao
    element: pyro
    base_atk: 800
    base_hp: 15000
    base_def: 800
    kit_text: |
      NA 1-Hit DMG 80%
      E Guide: Normal and Charged Attacks are infused with Pyro for 9s.
    rotation:
      time: 10
      actions:
        - {name: NA, time: 0.6, hits: [{label: n1, kit: "NA 1-Hit DMG", dmg_type: na, element: physical, scaling: atk}]}
        - {name: E, time: 0.5, hits: []}
  - name: Xingqiu
    element: hydro
    base_atk: 700
    base_hp: 10000
    base_def: 700
    kit_text: |
      Q Skill DMG 200%
    rotation:
      time: 10
      actions:
        - {name: Q, time: 1.0, hits: [{label: q, kit: "Q Skill DMG", dmg_type: burst, element: hydro, scaling: atk}]}
team_rotation:
  time: 0
  steps:
    - {character: Hutao, action: E, time: 0.5}
    - {character: Hutao, action: NA, time: 0.6, count: 3}
    - {character: Hutao, action: dash, time: 0.4}
    - {character: Xingqiu, action: Q, time: 1.0}
"""


def _run(raw):
    fd, path = tempfile.mkstemp(suffix=".yaml")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(raw)
    try:
        team = load_team(path)
    finally:
        os.unlink(path)
    set_db = {}
    stats_map, enemy_mods = compute_all_stats(team, set_db)
    return evaluate_team(team, stats_map, enemy_mods)


def test_infusion_changes_na_element():
    out = _run(BASE)
    steps = out["team_rotation"]["steps"]
    na = next(s for s in steps if s["action"] == "NA")
    assert na["infused"] is True
    assert all(h["element"] == "pyro" for h in na["hits"])


def test_count_multiplies_damage():
    out = _run(BASE)
    steps = out["team_rotation"]["steps"]
    na = next(s for s in steps if s["action"] == "NA")
    assert na["count"] == 3
    single = _run(BASE.replace("count: 3", "count: 1"))
    na1 = next(s for s in single["team_rotation"]["steps"] if s["action"] == "NA")
    assert abs(na["damage"] - 3 * na1["damage"]) < 1e-6


def test_special_action_and_min_swap():
    out = _run(BASE)
    steps = out["team_rotation"]["steps"]
    dash = next(s for s in steps if s["action"] == "dash")
    assert dash["damage"] == 0 and dash["time"] == 0.4
    xq = next(s for s in steps if s["character"] == "Xingqiu")
    prev = [s for s in steps if s["character"] == "Hutao"][-1]
    # 0.4s min swap inserted between Hutao and Xingqiu
    assert abs(xq["start"] - (prev["start"] + prev["time"] + 0.4)) < 1e-9
