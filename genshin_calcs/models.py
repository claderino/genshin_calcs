"""Data model for genshin_calcs teams, characters, weapons, artifacts."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Effect:
    """A stat modifier.

    stat:    stat key, e.g. 'atk%', 'pyro_dmg%', 'hp', 'atk_from_hp',
             'enemy_res_shred:pyro', 'enemy_def_shred'.
    value:   amount (fractions for % stats, flat for hp/atk/def/em).
    scope:   'self' | 'team' | 'enemy'
    target:  character name when scope == 'team' (None = whole team)
    uptime:  fraction of the time the effect is active (default 1.0)
    note:    human-readable source (weapon passive, set bonus, buff, ...)
    """
    stat: str
    value: float
    scope: str = "self"
    cap: float = 0.0  # optional cap for *_from_* derived stats
    target: str | None = None
    uptime: float = 1.0
    note: str = ""
    duration: float = 0.0   # parsed "for Ns"; converted to uptime at load time

    @classmethod
    def from_dict(cls, d: dict) -> "Effect":
        return cls(
            stat=str(d["stat"]),
            value=float(d["value"]),
            scope=str(d.get("scope", "self")),
            target=d.get("target"),
            uptime=float(d.get("uptime", 1.0)),
            duration=float(d.get("duration", 0.0)),
            note=str(d.get("note", "")),
        )


@dataclass
class Weapon:
    name: str
    base_atk: float = 0.0
    substat_stat: str = ""
    substat_value: float = 0.0
    effects: list[Effect] = field(default_factory=list)
    text: str = ""            # raw passive description (parsed if no effects)
    refine: int = 1
    level: int = 90

    @classmethod
    def from_dict(cls, d: dict, level: int = 90) -> "Weapon":
        sub = d.get("substat") or {}
        return cls(
            name=str(d.get("name", "Unknown weapon")),
            base_atk=float(d.get("base_atk", 0.0)),
            substat_stat=str(sub.get("stat", "")),
            substat_value=float(sub.get("value", 0.0)),
            effects=[Effect.from_dict(e) for e in d.get("effects", [])],
            text=str(d.get("text", "")),
            refine=int(d.get("refine", 1)),
            level=int(d.get("level", level)),
        )


@dataclass
class ArtifactPiece:
    set_name: str
    slot: str                       # flower | plume | sands | goblet | circlet
    main_stat: str = ""
    main_value: float = 0.0
    substats: dict = field(default_factory=dict)   # stat -> value

    @classmethod
    def from_dict(cls, d: dict) -> "ArtifactPiece":
        main = d.get("main") or {}
        return cls(
            set_name=str(d.get("set", "")),
            slot=str(d.get("slot", "")).lower(),
            main_stat=str(main.get("stat", "")),
            main_value=float(main.get("value", 0.0)),
            substats={str(k): float(v) for k, v in (d.get("substats") or {}).items()},
        )


@dataclass
class Artifacts:
    pieces: list[ArtifactPiece] = field(default_factory=list)
    use_kqm_standard: bool = True   # add KQM-standard substats on top of mains
    liquid: dict = field(default_factory=dict)  # per-character liquid roll allocation
    set_texts: dict = field(default_factory=dict)  # set name -> pasted set-bonus text

    @classmethod
    def from_dict(cls, d: dict | None) -> "Artifacts":
        d = d or {}
        return cls(
            pieces=[ArtifactPiece.from_dict(p) for p in d.get("pieces", [])],
            use_kqm_standard=bool(d.get("kqm_standard", True)),
            liquid={str(k): float(v) for k, v in (d.get("liquid") or {}).items()},
            set_texts={str(k): str(v) for k, v in (d.get("set_texts") or {}).items()},
        )


@dataclass
class Hit:
    """One damaging instance inside a rotation action.

    label:            display name; if `kit` is given, multiplier is looked up
                      from the parsed kit text by this label.
    kit:              optional kit label to pull `mult` from.
    mult:             talent multiplier as a fraction (0.531 == 53.1%).
    element:          physical | anemo | geo | electro | hydro | pyro | cryo | dendro
    scaling:          which stat the hit scales on: atk | hp | def (default atk)
    dmg_type:         na | ca | plunge | skill | burst | other (for typed DMG bonuses)
    reaction:         None | vaporize | melt | overload | electrocharged |
                      superconduct | swirl | shattered | bloom | hyperbloom |
                      burgeon | burning | aggravate | spread
    reaction_uptime:  fraction of the time the reaction triggers (default 1.0)
    """
    label: str = ""
    kit: str | None = None
    mult: float = 0.0
    element: str = "physical"
    scaling: str = "atk"
    dmg_type: str = "other"
    reaction: str | None = None
    reaction_uptime: float = 1.0
    icd: bool = False          # apply standard ICD (3 hits / 2.5s) to the reaction trigger
    mult_state_if: dict | None = None   # {key, op, value, mult}: multiply if state[key] passes op vs value
    state_mult: dict | None = None       # {key, per, cap?}: mult *= 1 + min(cap, state[key]) * per

    @classmethod
    def from_dict(cls, d: dict) -> "Hit":
        return cls(
            label=str(d.get("label", d.get("kit", "hit"))),
            kit=d.get("kit"),
            mult=float(d.get("mult", 0.0)),
            element=str(d.get("element", "physical")).lower(),
            scaling=str(d.get("scaling", "atk")).lower(),
            dmg_type=str(d.get("dmg_type", "other")).lower(),
            reaction=(str(d["reaction"]).lower() if d.get("reaction") else None),
            reaction_uptime=float(d.get("reaction_uptime", d.get("uptime", 1.0))),
            icd=bool(d.get("icd", False)),
            mult_state_if=d.get("mult_state_if"),
            state_mult=d.get("state_mult"),
        )


@dataclass
class Action:
    name: str
    time: float                    # seconds this action takes
    hits: list[Hit] = field(default_factory=list)
    state_add: dict | None = None      # {state_key: delta} applied after this action's hits
    state_consume: list | None = None  # state keys reset to 0 after this action

    @classmethod
    def from_dict(cls, d: dict) -> "Action":
        return cls(
            name=str(d.get("name", "action")),
            time=float(d.get("time", 0.0)),
            hits=[Hit.from_dict(h) for h in d.get("hits", [])],
            state_add=d.get("state_add"),
            state_consume=d.get("state_consume"),
        )


@dataclass
class RotationStep:
    """One step of a team-wide rotation: `character` performs the rotation
    action named `action` for `time` seconds (0 => the action's own time).
    `count` repeats the action (e.g. N3 = 3 normal attacks). Special actions
    dash/walk/jump/swap deal no damage and only consume time."""
    character: str
    action: str
    time: float = 0.0
    count: int = 1

    @classmethod
    def from_dict(cls, d: dict) -> "RotationStep":
        return cls(
            character=str(d.get("character", "")),
            action=str(d.get("action", "")),
            time=float(d.get("time", 0.0)),
            count=max(1, int(d.get("count", 1) or 1)),
        )


@dataclass
class Character:
    name: str
    element: str
    level: int = 90
    base_atk: float = 0.0         # character base ATK (weapon excluded)
    base_hp: float = 0.0
    base_def: float = 0.0
    ascension_stat: str = ""
    ascension_value: float = 0.0
    weapon: Weapon = field(default_factory=lambda: Weapon("Unequipped"))
    talents: dict = field(default_factory=lambda: {"na": 10, "skill": 10, "burst": 10})
    constellation: int = 0
    kit: dict = field(default_factory=dict)       # label -> multiplier at talent 10 (parsed kit text)
    kit_infusions: dict = field(default_factory=dict)  # talent prefix -> {element, duration, types}
    special_states: list = field(default_factory=list)  # [{name, source, duration, description}]
    extra_effects: list = field(default_factory=list)     # [{source, stat, value, scope, duration, condition}]
    kit_levels: dict = field(default_factory=dict)  # prefix -> label -> [mult per talent level 1..13]
    constellations: list = field(default_factory=list)  # [{name, desc, effects}]
    passive_effects: list = field(default_factory=list)  # parsed from passives[].desc
    talent_boost: dict = field(default_factory=dict)     # {"3": "skill", "5": "burst"}
    kit_text: str = ""
    rotation: list[Action] = field(default_factory=list)
    rotation_time: float = 0.0     # 0 => sum of action times
    buffs: list[Effect] = field(default_factory=list)  # outgoing effects
    artifacts: Artifacts = field(default_factory=Artifacts)
    kqm_liquid: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict, default_level: int = 90, default_talents: list | None = None) -> "Character":
        talents = d.get("talents") or {}
        dt = default_talents or [10, 10, 10]
        talents = {
            "na": int(talents.get("na", dt[0])),
            "skill": int(talents.get("skill", dt[1])),
            "burst": int(talents.get("burst", dt[2])),
        }
        asc = d.get("ascension") or {}
        return cls(
            name=str(d.get("name", "Unknown")),
            element=str(d.get("element", "physical")).lower(),
            level=int(d.get("level", default_level)),
            base_atk=float(d.get("base_atk", 0.0)),
            base_hp=float(d.get("base_hp", 0.0)),
            base_def=float(d.get("base_def", 0.0)),
            ascension_stat=str(asc.get("stat", "")),
            ascension_value=float(asc.get("value", 0.0)),
            weapon=Weapon.from_dict(d.get("weapon") or {}, level=default_level),
            talents=talents,
            constellation=int(d.get("constellation", 0)),
            kit=d.get("kit") or {},
            kit_levels=d.get("kit_levels") or {},
            constellations=d.get("constellations") or [],
            passive_effects=[Effect.from_dict(e) for e in (d.get("passive_effects") or [])],
            talent_boost={str(k): str(v) for k, v in (d.get("talent_boost") or {}).items()},
            kit_text=str(d.get("kit_text", "")),
            kit_infusions=dict(d.get("kit_infusions") or {}),
            special_states=list(d.get("special_states") or []),
            extra_effects=list(d.get("extra_effects") or []),
            rotation=[Action.from_dict(a) for a in d.get("rotation", {}).get("actions", [])],
            rotation_time=float(d.get("rotation", {}).get("time", 0.0)),
            buffs=[Effect.from_dict(b) for b in d.get("buffs", [])],
            artifacts=Artifacts.from_dict(d.get("artifacts")),
            kqm_liquid={str(k): float(v) for k, v in (d.get("kqm_liquid") or {}).items()},
        )


@dataclass
class Enemy:
    level: int = 90
    res: dict = field(default_factory=lambda: {"all": 0.10})
    res_shred: float = 0.0                     # global, all elements
    def_shred: float = 0.0

    @classmethod
    def from_dict(cls, d: dict | None) -> "Enemy":
        d = d or {}
        res = d.get("res", 0.10)
        if not isinstance(res, dict):
            res = {"all": float(res)}
        else:
            res = {"all": 0.10, **{str(k): float(v) for k, v in res.items()}}
        return cls(
            level=int(d.get("level", 90)),
            res=res,
            res_shred=float(d.get("res_shred", 0.0)),
            def_shred=float(d.get("def_shred", 0.0)),
        )

    def res_for(self, element: str) -> float:
        return float(self.res.get(element, self.res.get("all", 0.10)))


@dataclass
class Settings:
    standard: str = "kqm"
    character_level: int = 90
    default_talents: list = field(default_factory=lambda: [10, 10, 10])
    weapon_level: int = 90
    enemy: Enemy = field(default_factory=Enemy)
    min_swap_time: float = 0.0   # minimum seconds between switching characters in team_rotation

    @classmethod
    def from_dict(cls, d: dict | None) -> "Settings":
        d = d or {}
        talents = d.get("default_talents", [10, 10, 10])
        return cls(
            standard=str(d.get("standard", "kqm")).lower(),
            character_level=int(d.get("character_level", 90)),
            default_talents=[int(t) for t in talents],
            weapon_level=int(d.get("weapon_level", 90)),
            enemy=Enemy.from_dict(d.get("enemy")),
            min_swap_time=float(d.get("min_swap_time", 0.0)),
        )


@dataclass
class Team:
    name: str = "team"
    characters: list[Character] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
    # optional team-wide rotation: ordered steps across characters.
    # when present, team DPS = total damage of all steps / team_rotation_time
    # and each character's rotation is the subsequence of its own actions.
    team_rotation: list = field(default_factory=list)          # list[RotationStep]
    team_rotation_time: float = 0.0                             # 0 => sum of step times
