/* Pure form-state <-> team-YAML conversion for the web calculator.
 * No DOM here, so it can be unit-tested in node.
 * Exposes globalThis.GC_FORM (and module.exports in node).
 */
(function () {
  "use strict";
  const F = {};

  F.ELEMENTS = ["physical", "anemo", "geo", "electro", "hydro", "pyro", "cryo", "dendro"];
  F.ELEMENT_COLORS = {
    pyro: "#ff7651", hydro: "#4fc3f7", dendro: "#a5d157", electro: "#c792ea",
    cryo: "#9fd6e8", anemo: "#74d6b4", geo: "#fab632", physical: "#c8c8c8",
  };
  F.SLOTS = ["flower", "plume", "sands", "goblet", "circlet"];
  // max 5-star main-stat values
  F.MAIN_STAT_VALUE = {
    hp: 4780, atk: 311,
    "hp%": 0.466, "atk%": 0.466, "def%": 0.583, em: 186, er: 0.518,
    "physical_dmg%": 0.583,
    "anemo_dmg%": 0.466, "geo_dmg%": 0.466, "electro_dmg%": 0.466,
    "hydro_dmg%": 0.466, "pyro_dmg%": 0.466, "cryo_dmg%": 0.466, "dendro_dmg%": 0.466,
    cr: 0.311, cd: 0.622, "healing%": 0.359,
  };
  F.SLOT_MAINS = {
    flower: ["hp"],
    plume: ["atk"],
    sands: ["hp%", "atk%", "def%", "em", "er"],
    goblet: ["physical_dmg%", "anemo_dmg%", "geo_dmg%", "electro_dmg%", "hydro_dmg%", "pyro_dmg%", "cryo_dmg%", "dendro_dmg%", "em"],
    circlet: ["hp%", "atk%", "def%", "em", "cr", "cd", "healing%"],
  };
  F.LIQUID_STATS = ["cr", "cd", "atk%", "hp%", "def%", "er", "em", "hp", "atk", "def"];
  F.REACTIONS = ["", "vaporize", "melt", "overload", "electrocharged", "superconduct", "swirl", "shattered", "bloom", "hyperbloom", "burgeon", "burning", "aggravate", "spread", "lunarbloom", "lunarcharged", "lunarcrystallize"];
  F.SCOPES = ["self", "team", "enemy"];
  F.STAT_OPTIONS = [
    "atk%", "hp%", "def%", "atk", "hp", "def", "em", "er", "cr", "cd",
    "all_dmg%", "physical_dmg%", "anemo_dmg%", "geo_dmg%", "electro_dmg%", "hydro_dmg%", "pyro_dmg%", "cryo_dmg%", "dendro_dmg%",
    "na_dmg%", "ca_dmg%", "plunge_dmg%", "skill_dmg%", "burst_dmg%",
    "vaporize_dmg%", "melt_dmg%", "overload_dmg%", "electrocharged_dmg%", "superconduct_dmg%", "swirl_dmg%",
    "shattered_dmg%", "bloom_dmg%", "hyperbloom_dmg%", "burgeon_dmg%", "burning_dmg%", "aggravate_dmg%", "spread_dmg%",
    "lunarbloom_dmg%", "lunarcharged_dmg%", "lunarcrystallize_dmg%",
    "lunarbloom_cr", "lunarbloom_cd", "lunarcharged_cr", "lunarcharged_cd", "lunarcrystallize_cr", "lunarcrystallize_cd",
    "lunarbloom_elevation", "lunarcharged_elevation", "lunarcrystallize_elevation",
    "lunarbloom_additive", "lunarcharged_additive", "lunarcrystallize_additive",
    "lunarbloom_base%", "lunarcharged_base%", "lunarcrystallize_base%",
    "lunarbloom_base_em", "lunarcharged_base_em", "lunarcrystallize_base_em",
    "atk_from_hp", "atk_from_er", "atk_from_em", "er_from_em", "em_from_hp", "burst_dmg_from_er",
    "all_dmg_from_em", "all_dmg_from_atk", "all_dmg_from_hp", "all_dmg_from_def",
    "skill_cr", "burst_cr",
    "shield%", "healing%", "enemy_res_shred", "enemy_def_shred",
    "enemy_res_shred:pyro", "enemy_res_shred:hydro", "enemy_res_shred:anemo", "enemy_res_shred:electro",
    "enemy_res_shred:cryo", "enemy_res_shred:geo", "enemy_res_shred:dendro", "enemy_res_shred:physical",
  ];

  F.defaultCharForm = function (name) {
    return {
      name: name || "",
      constellation: 0,
      element: "physical", base_atk: 0, base_hp: 0, base_def: 0, ascension_stat: "", ascension_value: 0,
      weapon: { name: "", refine: 1 },
      artifacts: {
        set: "",
        mains: { flower: { stat: "hp" }, plume: { stat: "atk" }, sands: { stat: "er" }, goblet: { stat: "physical_dmg%" }, circlet: { stat: "cr" } },
        kqm_standard: true,
        liquid: { cd: 8, cr: 4, "atk%": 4, er: 2, em: 2 },
      },
      kit_text: "",
      buffs: [],
      rotation: { time: 18, actions: [] },
    };
  };

  F.defaultState = function () {
    return { name: "my team", enemy: { level: 90, res_all: 0.10, res_shred: 0, def_shred: 0 }, characters: [F.defaultCharForm("Hu Tao")],
             team_rotation: { time: 0, steps: [] } };
  };

  function charToYaml(c, db) {
    const out = { name: c.name };
    if (Number(c.level) && Number(c.level) !== 90) out.level = Number(c.level);
    if (Number(c.constellation) > 0) out.constellation = Number(c.constellation);
    const inDb = db && db.characters && db.characters[String(c.name).toLowerCase()];
    if (!inDb) {
      out.element = c.element;
      out.base_atk = Number(c.base_atk) || 0;
      out.base_hp = Number(c.base_hp) || 0;
      out.base_def = Number(c.base_def) || 0;
      if (c.ascension_stat) out.ascension = { stat: c.ascension_stat, value: Number(c.ascension_value) || 0 };
    }
    out.weapon = { name: c.weapon.name, refine: Number(c.weapon.refine) || 1 };
    const arts = { kqm_standard: !!c.artifacts.kqm_standard, pieces: [] };
    if (c.artifacts.sets) arts.sets = c.artifacts.sets;
    if (c.artifacts.kqm_standard && c.artifacts.liquid && Object.keys(c.artifacts.liquid).length)
      arts.liquid = c.artifacts.liquid;
    F.SLOTS.forEach((slot) => {
      const st = c.artifacts.mains[slot] && c.artifacts.mains[slot].stat;
      if (!st) return;
      const val = c.artifacts.mains[slot].value != null && c.artifacts.mains[slot].value !== ""
        ? Number(c.artifacts.mains[slot].value) : F.MAIN_STAT_VALUE[st];
      arts.pieces.push({ set: (c.artifacts.sets && c.artifacts.sets[slot]) || c.artifacts.set, slot, main: { stat: st, value: val } });
    });
    out.artifacts = arts;
    if (c.kit_text && c.kit_text.trim()) out.kit_text = c.kit_text;
    if (c.buffs && c.buffs.length) {
      out.buffs = c.buffs.filter((b) => b.stat).map((b) => {
        const e = { stat: b.stat, value: Number(b.value) || 0, scope: b.scope || "self" };
        if (b.target) e.target = b.target;
        if (b.uptime != null && b.uptime !== 1) e.uptime = Number(b.uptime);
        if (b.note) e.note = b.note;
        return e;
      });
    }
    out.rotation = {
      time: Number(c.rotation.time) || 0,
      actions: (c.rotation.actions || []).map((a) => ({
        name: a.name || "action",
        time: Number(a.time) || 0,
        hits: (a.hits || []).map((h) => {
          const x = {};
          if (h.kit) x.kit = h.kit; else x.label = h.label || "hit";
          if (h.kit && h.mult && h.mult !== 1) x.mult = Number(h.mult);
          if (!h.kit && h.mult) x.mult = Number(h.mult);
          if (h.element && h.element !== "physical") x.element = h.element;
          if (h.scaling && h.scaling !== "atk") x.scaling = h.scaling;
          if (h.dmg_type && h.dmg_type !== "other") x.dmg_type = h.dmg_type;
          if (h.reaction) x.reaction = h.reaction;
          if (h.reaction_uptime != null && h.reaction_uptime !== 1) x.reaction_uptime = Number(h.reaction_uptime);
          if (h.icd) x.icd = true;
          return x;
        }),
      })),
    };
    return out;
  }

  F.formStateToYaml = function (st, db) {
    const out = {
      name: st.name || "my team",
      settings: {
        standard: "kqm",
        character_level: 90,
        default_talents: [10, 10, 10],
        weapon_level: 90,
        enemy: {
          level: Number(st.enemy.level) || 90,
          res: { all: Number(st.enemy.res_all) ?? 0.10 },
          res_shred: Number(st.enemy.res_shred) || 0,
          def_shred: Number(st.enemy.def_shred) || 0,
        },
      },
      characters: st.characters.map((c) => charToYaml(c, db)),
    };
    if (st.team_rotation && st.team_rotation.steps && st.team_rotation.steps.length) {
      out.team_rotation = {
        time: Number(st.team_rotation.time) || 0,
        steps: st.team_rotation.steps.filter((s) => s.character && s.action).map((s) => ({
          character: s.character, action: s.action, time: Number(s.time) || 0,
        })),
      };
    }
    return out;
  };

  function charFromYaml(c, db) {
    const cf = F.defaultCharForm(c.name || "");
    cf.constellation = Number(c.constellation || 0);
    const ce = db && db.characters && db.characters[String(c.name || "").toLowerCase()];
    cf.element = c.element || (ce && ce.element) || "physical";
    if (!ce) {
      cf.base_atk = c.base_atk || 0; cf.base_hp = c.base_hp || 0; cf.base_def = c.base_def || 0;
      cf.ascension_stat = (c.ascension && c.ascension.stat) || "";
      cf.ascension_value = (c.ascension && c.ascension.value) || 0;
    }
    if (c.weapon) cf.weapon = { name: c.weapon.name || "", refine: c.weapon.refine || 1 };
    const arts = c.artifacts || {};
    cf.artifacts.kqm_standard = arts.kqm_standard ?? true;
    cf.artifacts.liquid = { ...(arts.liquid || {}) };
    cf.artifacts.set = (arts.pieces && arts.pieces[0] && arts.pieces[0].set) || "";
    cf.artifacts.sets = {};
    (arts.pieces || []).forEach((p) => { cf.artifacts.sets[p.slot] = p.set; });
    (arts.pieces || []).forEach((p) => {
      if (p.slot) cf.artifacts.mains[p.slot] = { stat: (p.main && p.main.stat) || "", value: p.main ? p.main.value : "" };
    });
    cf.kit_text = c.kit_text || "";
    cf.buffs = (c.buffs || []).map((b) => ({
      stat: b.stat || "", value: b.value ?? 0, scope: b.scope || "self",
      target: b.target || "", uptime: b.uptime ?? 1, note: b.note || "",
    }));
    const rot = c.rotation || {};
    cf.rotation = {
      time: rot.time || 0,
      actions: (rot.actions || []).map((a) => ({
        name: a.name || "", time: a.time || 0,
        hits: (a.hits || []).map((h) => ({
          kit: h.kit || "", label: h.label || "", mult: h.mult || 1,
          element: h.element || "physical", scaling: h.scaling || "atk",
          dmg_type: h.dmg_type || "other", reaction: h.reaction || "",
          reaction_uptime: h.reaction_uptime ?? h.uptime ?? 1,
          icd: !!h.icd,
        })),
      })),
    };
    return cf;
  }

  F.yamlToFormState = function (obj, db) {
    const s = obj.settings || {};
    const en = s.enemy || {};
    const res = typeof en.res === "object" && en.res !== null ? en.res.all ?? 0.10 : en.res ?? 0.10;
    const tr = obj.team_rotation || {};
    return {
      name: obj.name || "my team",
      enemy: { level: en.level ?? 90, res_all: res, res_shred: en.res_shred ?? 0, def_shred: en.def_shred ?? 0 },
      characters: (obj.characters || []).map((c) => charFromYaml(c, db)),
      team_rotation: {
        time: Number(tr.time || 0),
        steps: (tr.steps || []).map((s) => ({ character: String(s.character || ""), action: String(s.action || ""), time: Number(s.time || 0) })),
      },
    };
  };

  globalThis.GC_FORM = F;
  if (typeof module !== "undefined" && module.exports) module.exports = F;
})();
