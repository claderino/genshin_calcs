---
layout: default
title: Example
---

[Home](index.md) · **[Calculator](calculator.md)** · [Usage](usage.md) · [Damage model](model.md) · [Example](examples.md) · [GitHub](https://github.com/claderino/genshin_calcs)

# Example: Hu Tao vaporize team

Input file: [`examples/hutao_vape.yaml`](https://github.com/claderino/genshin_calcs/blob/main/examples/hutao_vape.yaml)
(Hu Tao / Xingqiu / Yelan / Zhongli, all KQM standard, enemy Lv90 10% RES).

```bash
python -m genshin_calcs calc examples/hutao_vape.yaml
```

Output:

```
=== Team: hutao vape (KQM standard) (standard: kqm) ===
Enemy: level 90, res {'all': 0.1}, res shred 19%, def shred 0%

--- Hu Tao (pyro, Lv90) w/ Staff of Homa ---
  ATK 4126 (base 714) | HP 49331 | DEF 1024
  CR 56.0% | CD 116.2% | EM 40 | ER 11.0%
  DMG bonuses: pyro_dmg%=61.6%, burning_dmg%=50.0%, vaporize_dmg%=15.0%, ...
--- Xingqiu (hydro, Lv90) w/ Sacrificial Sword ---
  ATK 1599 (base 767) | HP 19077 | DEF 891
  CR 49.3% | CD 89.7% | EM 40 | ER 157.5%
--- Yelan (hydro, Lv90) w/ Favonius Warbow ---
  ATK 1180 (base 698) | HP 33163 | DEF 830
  CR 21.5% | CD 165.2% | EM 40 | ER 160.7%
--- Zhongli (geo, Lv90) w/ Favonius Lance ---
  ATK 1404 (base 816) | HP 63039 | DEF 869
  CR 21.5% | CD 83.1% | EM 40 | ER 74.7%

=== Rotation DPS ===
Hu Tao: 5081 DPS (rotation 18.0s, dmg/rot 91454)
    E      0.70s  8375   (Blood Blossom DMG 135.6% -> 8375)
    N2C 1  2.80s  19872  (1-Hit 53.1% -> 2116, 2-Hit 58.9% -> 2347, CA 135.6% [vaporize] -> 15409)
    N2C 2  2.80s  19872  (...)
    N2C 3  2.80s  19872  (...)
    Q      1.50s  23464 (Spirit Soother Low-HP 379.9% -> 23464)
Xingqiu: 774 DPS  (E 168.6% -> 2979; Q waves 488.5% -> 10949)
Yelan:   3972 DPS (E 22.6% HP -> 7784; Q initial 13.2% -> 5792; Q throws 132% -> 57921)
Zhongli:  389 DPS  (E hold 144% -> 1246; Q 664.8% -> 5751)

TEAM DPS: 10215
```

(Truncated per-action lines; the real output lists every hit. Numbers are
approximate by design — the rotation, reaction uptimes and KQM-standard
substat allocation define the scenario.)

## Your own team

```bash
python -m genshin_calcs template --out myteam.yaml
# edit myteam.yaml, then:
python -m genshin_calcs calc myteam.yaml --json
```
