# genshin_calcs

Genshin Impact **theorycrafting DPS calculator** using the **KQM standard**
(KeqingMains) for stats. Feed it character kits, weapons, artifacts and
team buffs as a YAML file (or pasted description text) and it computes the
approximate expected damage per second of a rotation.

## Quick start

**Web calculator (no install):** https://claderino.github.io/genshin_calcs/calculator —
paste a team YAML in the browser and get the DPS report instantly (runs fully
client-side; the JS engine is verified to match the Python CLI exactly via
`node scripts/verify_web_parity.mjs`).

**CLI:**

```bash
pip install -e .            # optional; or just run from the repo root
python -m genshin_calcs calc examples/hutao_vape.yaml          # human report
python -m genshin_calcs calc examples/hutao_vape.yaml --json   # machine output
python -m genshin_calcs template --out myteam.yaml             # starter template
python -m genshin_calcs parse-kit "1-Hit DMG 53.1% ..."         # parse pasted kit text
python -m genshin_calcs parse-effects "HP increased by 20% ..." # parse passive text
python -m genshin_calcs db characters                          # list bundled data
```

Docs live in `docs/` (GitHub Pages). After changing `data/` or `examples/`,
regenerate the web bundle with `python scripts/build_web.py`.

The bundled game database (`data/*.yaml`) is generated from **gi.nanoka.cc**
(including **beta versions** — entries only in the beta build are marked
`beta: true` and shown as "(beta)" in the web dropdown): characters with real
talent-10 kit multipliers, lv90 base stats and ascension, weapons with lv90
base ATK/substat/R1 passive text, artifact set bonuses.
`python scripts/fetch_data.py` (version defaults to nanoka's "latest" beta;
cached in `data/_src/`, which is gitignored). In the web form, picking a
character from the dropdown auto-fills its kit; weapons and artifact sets
resolve automatically by name.

**Constellations:** set `constellation: 0-6` per character (form dropdown or
YAML). C3/C5-style "talent level +3" boosts are auto-detected from the db and
applied to the effective talent level (kit multipliers are looked up per level,
1-13); other constellations contribute their parsed effects (e.g. Hu Tao C4
+12% CR) as buffs.

## How to describe a team

See `examples/template.yaml` for a fully commented template and
`examples/hutao_vape.yaml` for a complete team (Hu Tao / Xingqiu / Yelan /
Zhongli under KQM standard).

Each character in the YAML has:

| field | meaning |
|---|---|
| `name` | auto-fills element/base stats/ascension from `data/characters.yaml` (override with `element`, `base_atk`, `base_hp`, `base_def`, `ascension`) |
| `weapon` | `name` (auto-filled from `data/weapons.yaml`), `refine`, or explicit `base_atk`/`substat`/`effects`/`text` |
| `artifacts` | `pieces` (set/slot/main/substats), `kqm_standard: true` adds KQM-standard substats, `liquid` allocates the 20 liquid rolls, `set_texts` pastes set-bonus text for sets not in the db |
| `kit_text` | pasted talent description lines (`1-Hit DMG 53.1%`) — parsed into multipliers |
| `buffs` | outgoing effects: `{stat, value, scope: self\|team\|enemy, target, uptime, note}` |
| `rotation` | `time` (total rotation seconds) + `actions` with `hits` |

Hit fields: `kit` (label from `kit_text`; `mult` then acts as a repeat count)
or `mult` directly, plus `element`, `scaling: atk|hp|def`,
`dmg_type: na|ca|plunge|skill|burst|other`, `reaction` (`vaporize`, `melt`,
`overload`, `electrocharged`, `superconduct`, `swirl`, `shattered`, `bloom`,
`hyperbloom`, `burgeon`, `burning`, `aggravate`, `spread`) and
`reaction_uptime` (fraction of the time the reaction triggers).

All percentages are fractions (`0.466` = 46.6%).

## KQM standard applied by default

- Character level 90, talents 10/10/10, weapon level 90 (R1 passives)
- Enemy level 90 with 10% RES (override in `settings.enemy`)
- Artifact substats: **20 fixed** (2 rolls of each of the 10 substat types)
  + **20 liquid** rolls (`liquid:` per character; default 8 CD / 4 CR / 4 ATK% /
  2 ER / 2 EM), using KQM average 5★ roll values
  (HP 253.94, ATK 16.54, DEF 19.68, HP% 4.95%, ATK% 4.95%, DEF% 6.20%,
  EM 19.82, ER 5.51%, CR 3.31%, CD 6.62%)

## Damage model

```
hit = scaling_stat * mult * (1 + DMG bonus) * (1 + CR*CD) * DEF_mult * RES_mult
DEF_mult = (lvl+100) / ((lvl+100) + (enemy_lvl+100)*(1 - def_shred))
RES_mult = 1 - r        (r < 75%),  1 - r/2 (r < 0),  1/(4r+1) (r >= 75%)
```

Reactions (KQM compendium):

- **Amplifying** (vaporize/melt): hit × base (2.0/1.5 by trigger element)
  × (1 + 2.78·EM/(1400+EM) + reaction bonus)
- **Additive** (aggravate/spread): flat add = coef (1.75/1.25) × 1446.85 ×
  (1 + 5·EM/(EM+1200) + reaction bonus), affected by DMG%/CRIT/DEF/RES
- **Transformative** (overload/swirl/...): coef × 1446.85 ×
  (1 + 16·EM/(EM+2000) + reaction bonus) × RES only (no crit, no DEF)

Team DPS = Σ character DPS, where character DPS = Σ hit damage in the
rotation / rotation time.

## Project structure

```
genshin_calcs/
├── pyproject.toml
├── genshin_calcs/        # the package
│   ├── cli.py             # calc / template / parse-kit / parse-effects / db
│   ├── loader.py          # YAML -> models, db resolution, text parsing
│   ├── kitparser.py       # pasted kit/passive text -> multipliers / effects
│   ├── stats.py           # stat aggregation incl. KQM standard substats
│   ├── damage.py          # damage formula + reactions
│   ├── rotation.py        # rotation DPS evaluation
│   └── report.py          # text / JSON output
├── data/                  # characters.yaml, weapons.yaml, artifact_sets.yaml
├── examples/              # template.yaml, hutao_vape.yaml
└── tests/                 # pytest suite (formula, stats, parser, e2e)
```

## Limitations (approximate by design)

- Rotation is user-defined; energy economy / particle generation, ICDs and
  aura management are your responsibility (annotate reactions with
  `reaction_uptime`).
- Weapon passives are modelled at R1 (refine scaling not automatic); conditional
  passives should be entered as structured `effects` with an `uptime`.
- Reaction damage uses the triggering character's EM; level-90 reaction base.
- Add `data/*.yaml` entries or per-character overrides to extend the database.

## Development

```bash
python -m pytest          # run the test suite
```

## License

MIT
