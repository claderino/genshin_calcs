/* genshin_calcs web engine — JS port of the Python package.


 * Exposes globalThis.GC with: loadTeam(rawObj, db), run(rawObj) -> {text, json, result,...}


 * Depends on globalThis.GC_DATA / GC_EXAMPLES (data.js) for the bundled databases.


 */


(function () {


  "use strict";


  const GC = {};





  // ---------------- constants ----------------


  GC.SUBSTAT_ROLL_AVG = {


    hp: 253.94, atk: 16.54, def: 19.68,


    "hp%": 0.0495, "atk%": 0.0495, "def%": 0.0620,


    em: 19.82, er: 0.0551, cr: 0.0331, cd: 0.0662,


  };


  GC.SUBSTAT_TYPES = Object.keys(GC.SUBSTAT_ROLL_AVG);


  GC.KQM_FIXED_ROLLS = 2;


  GC.KQM_LIQUID_ROLLS = 20;


  GC.KQM_DEFAULT_LIQUID = { cd: 8, cr: 4, "atk%": 4, er: 2, em: 2 };


  GC.BASE_CRIT_RATE = 0.05;


  GC.BASE_CRIT_DMG = 0.50;


  GC.ELEMENTS = ["physical", "anemo", "geo", "electro", "hydro", "pyro", "cryo", "dendro"];


  GC.DEFAULT_ENEMY_LEVEL = 90;


  GC.DEFAULT_ENEMY_RES = 0.10;


  GC.REACTION_LEVEL_MULT = { 90: 1446.85 };


  // KQM TCL transformative-reaction multipliers; lunar-bloom = 2x bloom


  GC.TRANSFORMATIVE_COEF = {


    superconduct: 1.5, swirl: 0.6, electrocharged: 2.0, shattered: 3.0,


    overload: 2.75, bloom: 2.0, hyperbloom: 3.0, burgeon: 3.0, burning: 0.25,


    lunarbloom: 4.0,


  };


  GC.AMPLIFYING = { vaporize: { hydro: 2.0, pyro: 1.5 }, melt: { pyro: 2.0, cryo: 1.5 } };


  GC.ADDITIVE_COEF = { aggravate: 1.15, spread: 1.25 }; // KQM TCL


  GC.emBonusTransformative = (em) => 16.0 * em / (em + 2000.0);


  // lunar reactions use 6*EM/(EM+2000), NOT 16 (gcsim pkg/enemy/damage.go calcDirectReaction)


  GC.emBonusLunar = (em) => 6.0 * em / (em + 2000.0);


  GC.emBonusAmplifying = (em) => 2.78 * em / (1400.0 + em);


  GC.emBonusAdditive = (em) => 5.0 * em / (em + 1200.0);


  GC.reactionBonusStat = (r) => r + "_dmg%";


  GC.reactionBaseStat = (r) => r + "_base%";


  GC.reactionBaseEmStat = (r) => r + "_base_em";


  GC.reactionElevationStat = (r) => r + "_elevation";


  GC.reactionCritStats = (r) => [r + "_cr", r + "_cd"];


  // lunar reactions deal DIRECT ability damage (KQM lunar guide), not transformative:


  // dmg = Talent% x scaling x (1+baseBonus) x (1+EM bonus + reaction dmg%) x RES (x crit)


  GC.LUNAR_REACTIONS = { lunarbloom: 1, lunarcharged: 1, lunarcrystallize: 1, stellarglimmer: 1 };





  GC.resonanceEffects = function (elements) {


    const counts = {};


    elements.forEach((e) => (counts[e] = (counts[e] || 0) + 1));


    const out = [];


    const eff = (stat, value, scope, note, uptime) => out.push({ stat, value, scope, target: null, uptime: uptime != null ? uptime : 1.0, note });


    if ((counts.pyro || 0) >= 2) eff("atk%", 0.25, "team", "Pyro resonance");


    if ((counts.hydro || 0) >= 2) eff("hp%", 0.25, "team", "Hydro resonance");


    if ((counts.cryo || 0) >= 2) eff("cr", 0.15, "team", "Cryo resonance (vs cryo-affected enemies)");


    if ((counts.dendro || 0) >= 2) eff("em", 30.0, "team", "Dendro resonance (30 EM for 6s after bloom)", 0.3);


    if (new Set(elements).size >= 4) eff("all_res%", 0.15, "team", "Protective Canopy (4 unique elements)");


    if ((counts.geo || 0) >= 2) {


      eff("all_dmg%", 0.15, "team", "Geo resonance");


      eff("enemy_res_shred:geo", 0.20, "enemy", "Geo resonance");


    }


    return out;


  };





  // ---------------- kit / effect text parser ----------------


  const KIT_LINE = /^\s*([A-Za-z0-9][A-Za-z0-9 \-'()/,:]*?)\s*[:-]?\s*(\d+(?:\.\d+)?)\s*%\s*(?:[x×*]\s*(\d+))?\s*$/;
  const KIT_EXCLUDE = /dmg\s+absorption|dmg\s+bonus|dmg\s+increase|damage\s+reduction|stamina\s+drain|conversion\s+ratio|healing|energy|\bcd\b/i;


  const SKIP = /^(lv|level|talent|no\.?|#|\s)*$/i;





  GC.parseKitText = function (text) {


    const out = {};


    String(text).split(/\r?\n/).forEach((line) => {


      if (SKIP.test(line)) return;


      const m = line.match(KIT_LINE);


      if (!m) return;


      const label = m[1].replace(/[:\-,\s]+$/, "");


      if (KIT_EXCLUDE.test(label)) return;


      if (!label || !/dmg|charged attack/i.test(label)) return;


      const mult = parseFloat(m[2]) / 100.0;


      const count = parseInt(m[3] || "1", 10);


      out[label] = (out[label] || 0) + mult * count;


    });


    return out;


  };





      GC.parseInfusions = function (text, defaultKey) {
    const out = {};
    const PREFIXES = ["NA","E","Q","CA","A1","A4","P","C1","C2","C3","C4","C5","C6"];
        const INF = new RegExp("(?:(?:convert\\w*|infus\\w*|imbu\\w*|transform\\w*|dealt|deal\\w*|become\\w*|replac\\w+|gain\\w+|acquir\\w*)[^.\\n]{0,60}?(?:nightsoul-aligned\\s+)?(?:aoe\\s+)?(?<elem1>pyro|hydro|anemo|electro|cryo|geo|dendro)(?:\\s*(?:dmg|damage)(?!\\s*bonus)|\\s*infus\\w*)|(?:with|as|into|to)\\s+(?:nightsoul-aligned\\s+)?(?:aoe\\s+)?(?<elem2>pyro|hydro|anemo|electro|cryo|geo|dendro)\\b)", "i");
const DUR = new RegExp("(?:for|lasts?)\\s*(\\d+(?:\\.\\d+)?)\\s*s\\b", "i");
    let cur = defaultKey || "self";
    String(text || "").split(/\r?\n/).forEach((rawLine) => {
      const line = rawLine.replace(/<[^>]*>/g, "");
      const tok = (line.trim().split(/\s+/, 1)[0] || "").toUpperCase();
      if (PREFIXES.includes(tok)) cur = tok;
      else { const m = line.match(KIT_LINE); if (m) { const f = m[1].split(" ")[0].toUpperCase(); if (PREFIXES.includes(f)) cur = f; } }
      const mi = line.match(INF);
      if (!mi) return;
      const elem = (mi.groups.elem1 || mi.groups.elem2 || "").toLowerCase();
      const low = line.toLowerCase();
      let types = [];
      if (low.includes("plunge") || low.includes("plunging")) types.push("plunge");
      if (low.includes("charged") || /\bca\b/.test(low)) types.push("ca");
      if (low.includes("normal") || /\bna\b/.test(low)) types.push("na");
      if (!types.length && low.includes("attack")) types = ["na", "ca"];
      else if (!types.length && low.includes("imbu")) types = ["na", "ca", "plunge"];
      else if (!types.length && low.includes("infus")) types = ["na", "ca"];
      else if (!types.length && /replac\w*|become\w*|convert\w*|transform\w*|gain\w*|acquir\w*/.test(low)) types = ["na", "ca"];
      if (!types.length) return;
      const md = line.match(DUR);
      const entry = { element: elem, duration: md ? parseFloat(md[1]) : null, types };
      if (low.includes("cannot be overridden")) entry.cannot_be_overridden = true;
      out[cur] = entry;
    });
    return out;
  };
const REACTION_WORDS = {


    vaporize: "vaporize", vape: "vaporize", melt: "melt", overload: "overload",


    overloaded: "overload", "electro-charged": "electrocharged", "electro charged": "electrocharged",


    superconduct: "superconduct", swirl: "swirl", shattered: "shattered", bloom: "bloom",


    hyperbloom: "hyperbloom", burgeon: "burgeon", burning: "burning",


    aggravate: "aggravate", spread: "spread",


  };


  const TYPE_WORDS = {


    "normal attack": "na_dmg%", "charged attack": "ca_dmg%", plunge: "plunge_dmg%",


    "plunge attack": "plunge_dmg%", "elemental skill": "skill_dmg%", skill: "skill_dmg%",


    "elemental burst": "burst_dmg%", burst: "burst_dmg%",


  };


  const STAT_WORDS = {


    "max hp": "hp%", hp: "hp%", "max atk": "atk%", atk: "atk%", attack: "atk%",


    def: "def%", defense: "def%", "elemental mastery": "em", "energy recharge": "er",


    "crit rate": "cr", "crit dmg": "cd", "crit dmg bonus": "cd",


    "healing bonus": "healing%", "shield strength": "shield%",


  };


  const STAT_WORDS_RE = "(max\\s+hp|max\\s+atk|hp|atk|attack|defense|def|elemental\\s+mastery|energy\\s+recharge|crit\\s+rate|crit\\s+dmg(?:\\s+bonus)?|healing\\s+bonus|shield\\s+strength)";


  const ELEM_RE = "(pyro|hydro|anemo|electro|cryo|geo|dendro|physical|all)";


  const norm = (s) => s.trim().toLowerCase().replace(/\s+/g, " ");





  GC.parseEffectText = function (text) {


    const out = [];


    const t = String(text);


    const takenSpans = [];


    const addStat = (word, raw, hasPct, note, span) => {


      const stat = STAT_WORDS[norm(word)];


      if (!stat) return null;


      if (span && takenSpans.some(([a, b]) => a < span[1] && span[0] < b)) return null; // dedupe overlapping matches


      if (span) takenSpans.push(span);


      const eff = (stat === "em" || !hasPct)


        ? { stat: stat === "em" ? "em" : stat.replace("%", ""), value: raw, note }


        : { stat, value: raw / 100.0, note };


      out.push(eff);





      return eff;





    };





    const scopeAt = (pos, matched) => {





      const m = matched || "";





      const ctx = (t.slice(Math.max(0, pos - 150), pos) + m + t.slice(pos + m.length, pos + m.length + 100)).toLowerCase();





      return /party member|nearby|allies/.test(ctx) ? "team" : undefined;





    };





    let m;


    // lunar reaction words (KQM lunar guide)


    const lunarWords = {


      "lunar-bloom": ["lunarbloom"], "lunar bloom": ["lunarbloom"],


      "lunar-charged": ["lunarcharged"], "lunar charged": ["lunarcharged"],


      "lunar-crystallize": ["lunarcrystallize"], "lunar crystallize": ["lunarcrystallize"],


      "lunar reaction": ["lunarbloom", "lunarcharged", "lunarcrystallize"],


      "lunar reactions": ["lunarbloom", "lunarcharged", "lunarcrystallize"],


    };


    const teamScope = /party member/i.test(t);


    const addLunar = (word, suffix, raw, note) => {


      (lunarWords[norm(word)] || []).forEach((r) =>


        out.push({ stat: r + "_" + suffix, value: raw, scope: teamScope ? "team" : "self", note }));


    };


    const reLunar1 = /(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg(?:\s+bonus)?\s+(?:is\s+)?(?:increas\w*\s+)?by\s+(\d+(?:\.\d+)?)\s*%/gi;


    while ((m = reLunar1.exec(t))) {


      if (/crit\s+dmg\s+from\s*$/.test(t.slice(Math.max(0, m.index - 30), m.index).toLowerCase())) continue;


      addLunar(m[1], "dmg%", parseFloat(m[2]) / 100, "text: lunar reaction DMG");


    }


    const reLunar2 = /(\d+(?:\.\d+)?)\s*%\s*(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg\b/gi;


    while ((m = reLunar2.exec(t))) addLunar(m[2], "dmg%", parseFloat(m[1]) / 100, "text: lunar reaction DMG");


    const reLunar3 = /crit\s+dmg\s+from\s+(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg[^.]*?by\s+(\d+(?:\.\d+)?)\s*%/gi;


    while ((m = reLunar3.exec(t))) addLunar(m[1], "cd", parseFloat(m[2]) / 100, "text: lunar CRIT DMG");


    const reLunar4 = /(lunar[- ](?:bloom|charged|crystallize|reaction)s?)\s+dmg[^.]*?elevated\s+by\s+(\d+(?:\.\d+)?)\s*%/gi;


    while ((m = reLunar4.exec(t))) addLunar(m[1], "elevation", parseFloat(m[2]) / 100, "text: lunar elevation");





    const re1 = new RegExp("elemental\\s+burst\\s+dmg\\s+by\\s+(\\d+(?:\\.\\d+)?)\\s*%\\s*of\\s*energy\\s+recharge", "gi");


    while ((m = re1.exec(t))) out.push({ stat: "burst_dmg_from_er", value: parseFloat(m[1]) / 100, note: "text: burst DMG from ER" });


    const re2 = new RegExp("atk(?:\\s+bonus)?\\s+(?:is\\s+)?(?:increased\\s+by|based\\s+on)\\s+(\\d+(?:\\.\\d+)?)\\s*%\\s*of\\s+(?:the\\s+wielder'?s\\s+)?max\\s*hp", "gi");


    while ((m = re2.exec(t))) out.push({ stat: "atk_from_hp", value: parseFloat(m[1]) / 100, note: "text: ATK from Max HP" });


    const re3 = new RegExp("atk\\s+(?:is\\s+)?increased\\s+by\\s+(\\d+(?:\\.\\d+)?)\\s*%\\s*of\\s*(?:energy\\s+recharge|er)\\b", "gi");


    while ((m = re3.exec(t))) out.push({ stat: "atk_from_er", value: parseFloat(m[1]) / 100, note: "text: ATK from ER" });


    const re3b = /elemental\s+mastery\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:their|the\s+equip\w*\s+character'?s)\s+max\s*hp/gi;


    while ((m = re3b.exec(t))) {


      const sm = /max\s+(\d+)\s+stacks/i.exec(t.slice(m.index + m[0].length, m.index + m[0].length + 120));


      out.push({ stat: "em_from_hp", value: parseFloat(m[1]) / 100 * (sm ? parseInt(sm[1]) : 1), scope: "self", note: "text: EM from Max HP" });


    }


    const re3c = /elemental\s+mastery\s+of\s+(?:all\s+nearby\s+)?party\s+members[^.]*?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+the\s+equip\w*\s+character'?s\s+max\s*hp/gi;


    while ((m = re3c.exec(t))) out.push({ stat: "em_from_hp", value: parseFloat(m[1]) / 100, scope: "team", note: "text: EM from Max HP (team)" });





    // "X% All Elemental DMG Bonus"


    { const re = /(\d+(?:\.\d+)?)\s*%\s*all\s+elemental\s+dmg\s+bonus/gi;


      while ((m = re.exec(t))) out.push({ stat: "all_dmg%", value: parseFloat(m[1]) / 100, note: "text: All Elemental DMG Bonus" }); }


    // future-tense stat buffs


    { const re = new RegExp(STAT_WORDS_RE + "\\s+will\\s+be\\s+increas\\w*\\s+by\\s+(\\d+(?:\\.\\d+)?)\\s*%", "gi");


      while ((m = re.exec(t))) { const e = addStat(m[1], parseFloat(m[2]), true, "text: stat buff (future tense)", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; } }


    // percent-before-stat order: "40% increased CRIT Rate"
    { const re = new RegExp("(\\d+(?:\\.\\d+)?)\\s*%\\s+increas\\w*\\s+(" + STAT_WORDS_RE + ")\\b", "gi");
      while ((m = re.exec(t))) { const e = addStat(m[2], parseFloat(m[1]), true, "text: stat buff (percent-first)", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; } }

    // "gains 40% ATK for 8s"
    { const re = new RegExp("\\bgains?\\s+(?:an?\\s+)?(\\d+(?:\\.\\d+)?)\\s*%\\s*(" + STAT_WORDS_RE + ")\\b", "gi");
      while ((m = re.exec(t))) { const e = addStat(m[2], parseFloat(m[1]), true, "text: stat buff (gains)", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; } }

    // enemy DEF shred / ignore


    { const re = /decreas\w*[^.]*?def(?:ense)?[^.]*?by\s+(\d+(?:\.\d+)?)\s*%/gi;


      while ((m = re.exec(t))) out.push({ stat: "enemy_def_shred", value: parseFloat(m[1]) / 100, scope: "enemy", note: "text: DEF shred" }); }


    { const re = /ignor\w*\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+opponent'?s\s+)?def(?:ense)?/gi;


      while ((m = re.exec(t))) out.push({ stat: "enemy_def_shred", value: parseFloat(m[1]) / 100, scope: "enemy", note: "text: DEF ignore" }); }


    // passive voice: "DEF is decreased by 30%", "have their DEF decreased by 30%"
    { const fwd = /decreas\w*[^.]*?def(?:ense)?[^.]*?by\s+(\d+(?:\.\d+)?)\s*%/gi;
      const fwdSpans = []; let mm;
      while ((mm = fwd.exec(t))) fwdSpans.push([mm.index, mm.index + mm[0].length]);
      const re = /\bdef(?:ense)?\b[^.]*?(?:decreas\w*|reduc\w*)\s+by\s+(\d+(?:\.\d+)?)\s*%/gi;
      while ((m = re.exec(t))) {
        if (fwdSpans.some(([a, b]) => a <= m.index && m.index < b)) continue;
        out.push({ stat: "enemy_def_shred", value: parseFloat(m[1]) / 100, scope: "enemy", note: "text: DEF shred" });
      } }

    // paired-element RES shred


    const RE_SHRED_PAIRED = /decreas\w*[^.]*?((?:(?:pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\s*(?:,|and|\/)\s*)+(?:pyro|hydro|anemo|electro|cryo|geo|dendro|physical))\s+\bres[^.]*?by\s+(\d+(?:\.\d+)?)\s*%/gi;


    { const re = RE_SHRED_PAIRED;


      while ((m = re.exec(t))) for (const el of m[1].match(/pyro|hydro|anemo|electro|cryo|geo|dendro|physical/gi)) out.push({ stat: "enemy_res_shred:" + el.toLowerCase(), value: parseFloat(m[2]) / 100, scope: "enemy", note: "text: RES shred (paired)" }); }


    // DMG +X% of EM/ATK/DEF/Max HP (cap Y%)


    { const re = /dmg[^.]{0,60}?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+wielder'?s\s+|their\s+|her\s+|his\s+)?(elemental\s+mastery|atk|attack|max\s+hp|def(?:ense)?)/gi;


      while ((m = re.exec(t))) {


        if (/attack|skill|burst|plunge|stele|resonance|befall|nail|slash|orb|flower|construct|wave/i.test(t.slice(Math.max(0, m.index - 60), m.index))) continue;


        const base = ({ "elemental mastery": "em", "atk": "atk", "attack": "atk", "max hp": "hp", "defense": "def", "def": "def" })[m[2].toLowerCase().replace(/\s+/g, " ")] || "em";


        const cm = /up?\s*to\s+(\d+(?:\.\d+)?)\s*%/.exec(t.slice(m.index + m[0].length, m.index + m[0].length + 80));


        const eff = { stat: "all_dmg_from_" + base, value: parseFloat(m[1]) / 100, note: "text: DMG +X% of " + base };


        if (cm) eff.cap = parseFloat(cm[1]) / 100;


        out.push(eff);


      } }


    // ATK/ER from EM


    { const re = /atk(?:\s+bonus)?\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+wielder'?s\s+|their\s+)?elemental\s+mastery/gi;


      while ((m = re.exec(t))) out.push({ stat: "atk_from_em", value: parseFloat(m[1]) / 100, note: "text: ATK from EM" }); }


    { const re = /energy\s+recharge\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:the\s+wielder'?s\s+|their\s+)?elemental\s+mastery/gi;


      while ((m = re.exec(t))) out.push({ stat: "er_from_em", value: parseFloat(m[1]) / 100, note: "text: ER from EM" }); }


    // typed CRIT Rate


    { const re = /(elemental\s+skill|elemental\s+burst|skill|burst)\s+crit\s+rate\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%/gi;


      while ((m = re.exec(t))) { const key = m[1].toLowerCase().includes("skill") ? "skill" : "burst"; out.push({ stat: key + "_cr", value: parseFloat(m[2]) / 100, note: "text: typed CRIT Rate" }); } }


    // "Base DMG ... increased by X% of ... Elemental Mastery" (lunar -> added to talent mult per EM)


    const reBE = /base\s+dmg[^.]*?increas\w*\s+by\s+(\d+(?:\.\d+)?)\s*%\s*of\s+(?:\w+\s+)?elemental\s+mastery/gi;


    while ((m = reBE.exec(t))) {


      const ctx = t.slice(Math.max(0, m.index - 50), m.index + m[0].length + 80).toLowerCase();


      let done = false;


      for (const r of ["lunar-bloom", "lunar-charged", "lunar-crystallize", "lunar bloom", "lunar charged", "lunar crystallize"]) {


        if (ctx.includes(r)) {


          out.push({ stat: r.replace("lunar ", "lunar").replace("-", "") + "_base_em", value: parseFloat(m[1]) / 10000, note: "text: lunar base DMG +X% of EM (added to talent mult)" });


          done = true; break;


        }


      }


      if (!done) out.push({ stat: "all_base_em", value: parseFloat(m[1]) / 10000, note: "text: base DMG +X% of EM (added to talent mult)" });


    }





    const reShred = new RegExp("decreas\\w*[^.]*?(?:(pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\\s+)?\\bres[^.]*?by\\s+(\\d+(?:\\.\\d+)?)\\s*%", "gi");


    while ((m = reShred.exec(t))) {


      const elem = (m[1] || "").toLowerCase();


      out.push({ stat: elem ? "enemy_res_shred:" + elem : "enemy_res_shred", value: parseFloat(m[2]) / 100, scope: "enemy", note: "text: RES shred" });


    }


    const reShred2 = new RegExp("(?:(pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\\s+)?\\bres\\b[^.]*?(?:decreas\\w*|reduc\\w*)\\s+by\\s+(\\d+(?:\\.\\d+)?)\\s*%", "gi");





    const shredSpans = [];





    while ((m = reShred.exec(t))) shredSpans.push([m.index, m.index + m[0].length]);


    while ((m = RE_SHRED_PAIRED.exec(t))) shredSpans.push([m.index, m.index + m[0].length]);





    // reversed paired: "Pyro and Electro RES will be decreased by 40%" -> both elements


    const revPairedSpans = [];


    const reShredPairedRev = new RegExp("((?:(?:pyro|hydro|anemo|electro|cryo|geo|dendro|physical)\\s*(?:,|and|\\/)\\s*)+(?:pyro|hydro|anemo|electro|cryo|geo|dendro|physical))\\s+\\bres\\b[^.]*?(?:decreas\\w*|reduc\\w*)\\s+by\\s+(\\d+(?:\\.\\d+)?)\\s*%", "gi");


    while ((m = reShredPairedRev.exec(t))) {


      if (shredSpans.some(([a, b]) => a <= m.index && m.index < b)) continue;


      revPairedSpans.push([m.index, m.index + m[0].length]);


      for (const el of m[1].match(/pyro|hydro|anemo|electro|cryo|geo|dendro|physical/gi)) out.push({ stat: "enemy_res_shred:" + el.toLowerCase(), value: parseFloat(m[2]) / 100, scope: "enemy", note: "text: RES shred (paired)" });


    }





    while ((m = reShred2.exec(t))) {





      if (shredSpans.concat(revPairedSpans).some(([a, b]) => a <= m.index && m.index < b)) continue;





      const elem = (m[1] || "").toLowerCase();





      out.push({ stat: elem ? "enemy_res_shred:" + elem : "enemy_res_shred", value: parseFloat(m[2]) / 100, scope: "enemy", note: "text: RES shred" });





    }





    const re4 = new RegExp("(\\d+(?:\\.\\d+)?)\\s*%\\s*" + ELEM_RE + "\\s+dmg(?:\\s+bonus)?\\b", "gi");


    while ((m = re4.exec(t))) out.push({ stat: m[2].toLowerCase() + "_dmg%", value: parseFloat(m[1]) / 100, note: "text: DMG bonus" });


    const TYPED = { ...Object.fromEntries(["pyro","hydro","anemo","electro","cryo","geo","dendro","physical","all"].map((e) => [e, e])), ...REACTION_WORDS };


    const TYPED_RE = "(hyperbloom|electro[- ]charged|superconduct|overloaded|vaporize|overload|burgeon|shattered|aggravate|burning|swirl|melt|bloom|spread|vape|pyro|hydro|anemo|electro|cryo|geo|dendro|physical|all)";


    const re5 = new RegExp(TYPED_RE + "\\s+dmg(?:\\s+bonus)?\\s+(?:is\\s+)?(?:increas\\w*\\s+)?by\\s+(\\d+(?:\\.\\d+)?)\\s*%", "gi");


    while ((m = re5.exec(t))) {


      const prev = t.slice(Math.max(0, m.index - 60), m.index);


      if (/(hyper|lunar)\s*[- ]?$/.test(prev.slice(-12))) continue; // part of Hyperbloom / Lunar-Bloom


      if (/increas\w*[\s\w']{0,50}(?:and|,)\s*[\w']{0,30}$/i.test(prev)) continue; // list pattern handles it


      const key = TYPED[norm(m[1])];


      if (key) out.push({ stat: key + "_dmg%", value: parseFloat(m[2]) / 100, note: "text: DMG bonus" });


    }


    const re5b = new RegExp(ELEM_RE + "\\s+dmg(?:\\s+bonus)?\\s*\\+\\s*(\\d+(?:\\.\\d+)?)\\s*%", "gi");


    while ((m = re5b.exec(t))) out.push({ stat: m[1].toLowerCase() + "_dmg%", value: parseFloat(m[2]) / 100, note: "text: DMG bonus" });


    const re6 = /(?:\+(\d+(?:\.\d+)?)\s*%\s*((?:crit)\s+)?dmg(?:\s+bonus)?\b|((?:crit)\s+)?dmg(?:\s+bonus)?\s+(?:is\s+)?increas\w*\s+by\s+(\d+(?:\.\d+)?))\s*%/gi;


    while ((m = re6.exec(t))) {


      if (m[2] || m[3]) continue; // CRIT DMG handled by stat-buff patterns, not all_dmg%


      const ctx6 = t.slice(Math.max(0, m.index - 40), m.index).toLowerCase();

      // "+X% of ATK/HP/DEF/EM" is a flat scaling addend, NOT a DMG% bonus
      if (/%\s*of\s*(?:\w+\s+){0,2}?(?:elemental\s+mastery|max\s+(?:hp|atk|def)|atk|attack|hp|def|em|energy)\b/i.test(t.slice(Math.max(0, m.index - 10), m.index + m[0].length + 30))) continue;


      if (/lunar/i.test(m[0]) || /lunar/.test(ctx6)) continue; // lunar DMG handled above


      if (/(pyro|hydro|anemo|electro|cryo|geo|dendro|physical|bloom|overload|swirl|vaporize|melt|burning|shattered|aggravate|spread|electro[- ]charged|superconduct|hyperbloom|burgeon)\s*$/.test(ctx6.trim())) continue;


      out.push({ stat: "all_dmg%", value: parseFloat(m[1] || m[4]) / 100, note: "text: DMG bonus" });


    }





    const re7 = /increas\w*\s+([A-Za-z][^.]*?)\s+dmg\s+by\s+(\d+(?:\.\d+)?)\s*%/gi;


    while ((m = re7.exec(t))) {


      const names = m[1].toLowerCase().split(/\s*,\s*(?:and\s+)?|\s+and\s+|\s*\/\s*/);


      const val = parseFloat(m[2]) / 100;


      const scope = /party member/i.test(m[1]) ? "team" : "self";


      names.forEach((n0) => {


        let n = norm(n0).replace(/^[^a-z]*(lunar[- ]?(?:bloom|charged|crystallize|reaction)s?|bloom|hyperbloom|burgeon|overload|overloaded|swirl|vaporize|melt|burning|shattered|aggravate|spread|electro[- ]charged|superconduct|normal attack|charged attack|plunge attack|plunge|elemental skill|elemental burst|skill|burst)\b/, "$1");


        n = norm(n);


        if (REACTION_WORDS[n]) out.push({ stat: REACTION_WORDS[n] + "_dmg%", value: val, scope, note: "text: reaction DMG" });


        else if (TYPE_WORDS[n]) out.push({ stat: TYPE_WORDS[n], value: val, scope, note: "text: typed DMG" });


      });


    }








    const re8 = new RegExp(STAT_WORDS_RE + "\\s+(?:is\\s+)?increas\\w*\\s+by\\s+(?:an\\s+additional\\s+)?(\\d+(?:\\.\\d+)?)\\s*%(?!\\s*/\\s*\\d)", "gi");


    while ((m = re8.exec(t))) { const e = addStat(m[1], parseFloat(m[2]), true, "text: stat buff", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; }


    const re8b = new RegExp(STAT_WORDS_RE + "\\s+(?:is\\s+)?increas\\w*\\s+by\\s+(?:an\\s+additional\\s+)?(\\d+(?:\\.\\d+)?)\\s*%?\\s*/\\s*(\\d+(?:\\.\\d+)?)\\s*%?", "gi");


    while ((m = re8b.exec(t))) { const e = addStat(m[1], Math.max(parseFloat(m[2]), parseFloat(m[3])), true, "text: stat buff (max of dual)", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; }


    const re8c = new RegExp(STAT_WORDS_RE + "\\s+(?:is\\s+)?increas\\w*\\s+by\\s+(?:an\\s+additional\\s+)?(\\d+(?:\\.\\d+)?)(?![%\\d])", "gi");


    while ((m = re8c.exec(t))) { const e = addStat(m[1], parseFloat(m[2]), false, "text: flat stat buff", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; }


    const VF = "increas\\w*\\s+(?:(?:all\\s+(?:nearby\\s+)?)?party\\s+members'?|the\\s+equip\\w*\\s+character'?s)?\\s*(" + STAT_WORDS_RE + ")\\s+by\\s+(?:an\\s+additional\\s+)?(\\d+(?:\\.\\d+)?)\\s*%?(\\s*/\\s*(\\d+(?:\\.\\d+)?)\\s*%?)?";


    const re8d = new RegExp(VF, "gi");


    while ((m = re8d.exec(t))) { const e = addStat(m[2], Math.max(parseFloat(m[3]), parseFloat(m[5] || 0)), true, "text: stat buff", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; }


    const re8e = new RegExp("increas\\w*\\s+(?:(?:all\\s+(?:nearby\\s+)?)?party\\s+members'?|the\\s+equip\\w*\\s+character'?s)?\\s*(" + STAT_WORDS_RE + ")\\s+by\\s+(?:an\\s+additional\\s+)?(\\d+(?:\\.\\d+)?)(?![%\\d])", "gi");


    while ((m = re8e.exec(t))) { const e = addStat(m[2], parseFloat(m[3]), false, "text: flat stat buff", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; }


    const re9 = new RegExp(STAT_WORDS_RE + "\\s*\\+\\s*(\\d+(?:\\.\\d+)?)\\s*%?", "gi");


    while ((m = re9.exec(t))) { const e = addStat(m[1], parseFloat(m[2]), true, "text: stat buff", [m.index, m.index + m[0].length]); const sc = scopeAt(m.index, m[0]); if (sc && e) e.scope = sc; }


    const re10 = new RegExp("\\+\\s*(\\d+(?:\\.\\d+)?)\\s*%\\s*" + STAT_WORDS_RE + "\\b", "gi");


    while ((m = re10.exec(t))) addStat(m[2], parseFloat(m[1]), true, "text: stat buff", [m.index, m.index + m[0].length]);


    const re11 = /\+\s*(\d+(?:\.\d+)?)\s*(elemental\s+mastery|hp|atk|def)\b/gi;


    while ((m = re11.exec(t))) {


      const span = [m.index, m.index + m[0].length];


      if (takenSpans.some(([a, b]) => a < span[1] && span[0] < b)) continue;


      takenSpans.push(span);


      const stat = STAT_WORDS[norm(m[2])] || m[2].toLowerCase();


      out.push({ stat: stat === "em" ? "em" : stat.replace("%", ""), value: parseFloat(m[1]), note: "text: flat stat" });


    }


    // attach durations ("for Ns") to effects whose sentence contains them


    for (const seg of t.split(/(?<=[.!?])\s+/)) {


      const dm = seg.match(/for\s+(\d+(?:\.\d+)?)\s*s\b/i);


      if (!dm) continue;


      const dur = parseFloat(dm[1]);


      for (const e of out) {


        if (e.duration) continue;


        const v = e.value;


        const pctStr = (Math.round(v * 1e8) / 1e6) + "%";


        if (seg.includes(pctStr) || seg.includes(v + "%") || seg.includes(String(v))) e.duration = dur;


      }


    }


    return out;


  };





  // ---------------- models ----------------


  const effectFromDict = (d) => ({


    stat: String(d.stat), value: Number(d.value), scope: d.scope || "self",


    target: d.target ?? null, uptime: d.uptime ?? 1.0, note: d.note || "",


    duration: d.duration != null ? Number(d.duration) : 0, cap: d.cap != null ? Number(d.cap) : 0,


  });


  const weaponFromDict = (d, level) => {


    d = d || {};


    const sub = d.substat || {};


    return {


      name: String(d.name || "Unknown weapon"), base_atk: Number(d.base_atk || 0),


      substat_stat: String(sub.stat || ""), substat_value: Number(sub.value || 0),


      effects: (d.effects || []).map(effectFromDict), text: String(d.text || ""),


      refine: Number(d.refine || 1), level: Number(d.level || level || 90),


    };


  };


  const artifactPieceFromDict = (d) => {


    const main = d.main || {};


    const subs = {};


    Object.entries(d.substats || {}).forEach(([k, v]) => (subs[String(k)] = Number(v)));


    return {


      set_name: String(d.set || ""), slot: String(d.slot || "").toLowerCase(),


      main_stat: String(main.stat || ""), main_value: Number(main.value || 0), substats: subs,


    };


  };


  const artifactsFromDict = (d) => {


    d = d || {};


    const liquid = {};


    Object.entries(d.liquid || {}).forEach(([k, v]) => (liquid[String(k)] = Number(v)));


    const set_texts = {};


    Object.entries(d.set_texts || {}).forEach(([k, v]) => (set_texts[String(k)] = String(v)));


    return {


      pieces: (d.pieces || []).map(artifactPieceFromDict),


      use_kqm_standard: d.kqm_standard ?? true, liquid, set_texts,


    };


  };


  const hitFromDict = (d) => ({


    label: String(d.label || d.kit || "hit"), kit: d.kit ?? null, mult: Number(d.mult || 0),


    element: String(d.element || "physical").toLowerCase(),


    scaling: String(d.scaling || "atk").toLowerCase(),


    dmg_type: String(d.dmg_type || "other").toLowerCase(),


    reaction: d.reaction ? String(d.reaction).toLowerCase() : null,


    reaction_uptime: Number(d.reaction_uptime ?? d.uptime ?? 1.0),


    icd: !!d.icd,
    mult_state_if: d.mult_state_if ?? null,
    state_mult: d.state_mult ?? null,


  });


  const actionFromDict = (d) => ({


    name: String(d.name || "action"), time: Number(d.time || 0),


    hits: (d.hits || []).map(hitFromDict),
    state_add: d.state_add ?? null, state_consume: d.state_consume ?? null,


  });


  const characterFromDict = (d, defLevel, defTalents) => {


    const talents = d.talents || {};


    const dt = defTalents || [10, 10, 10];


    const asc = d.ascension || {};


    const rot = d.rotation || {};


    const liquid = {};


    Object.entries(d.kqm_liquid || {}).forEach(([k, v]) => (liquid[String(k)] = Number(v)));


    return {


      name: String(d.name || "Unknown"), element: String(d.element || "physical").toLowerCase(),


      level: Number(d.level ?? defLevel), base_atk: Number(d.base_atk || 0),


      base_hp: Number(d.base_hp || 0), base_def: Number(d.base_def || 0),


      ascension_stat: String(asc.stat || ""), ascension_value: Number(asc.value || 0),


      weapon: weaponFromDict(d.weapon, defLevel),


      talents: { na: Number(talents.na ?? dt[0]), skill: Number(talents.skill ?? dt[1]), burst: Number(talents.burst ?? dt[2]) },


      constellation: Number(d.constellation || 0),


      kit: d.kit || {}, kit_levels: d.kit_levels || {},


      constellations: d.constellations || [], passive_effects: d.passive_effects || [], talent_boost: d.talent_boost || {},


      kit_text: String(d.kit_text || ""),


      rotation: (rot.actions || []).map(actionFromDict), rotation_time: Number(rot.time || 0),


      buffs: (d.buffs || []).map(effectFromDict), artifacts: artifactsFromDict(d.artifacts),


      kqm_liquid: liquid,


    };


  };


  const enemyFromDict = (d) => {


    d = d || {};


    let res = d.res ?? 0.10;


    if (typeof res !== "object") res = { all: Number(res) };


    else { const r = { all: 0.10 }; Object.entries(res).forEach(([k, v]) => (r[String(k)] = Number(v))); res = r; }


    return { level: Number(d.level ?? 90), res, res_shred: Number(d.res_shred || 0), def_shred: Number(d.def_shred || 0) };


  };


  const settingsFromDict = (d) => {


    d = d || {};


    return {


      standard: String(d.standard || "kqm").toLowerCase(),


      character_level: Number(d.character_level || 90),


      default_talents: (d.default_talents || [10, 10, 10]).map(Number),


      weapon_level: Number(d.weapon_level || 90),


      enemy: enemyFromDict(d.enemy),


      min_swap_time: Number(d.min_swap_time || 0),


    };


  };





  // ---------------- stats ----------------


  const baseStats = () => {


    const s = {};


    Object.keys(GC.SUBSTAT_ROLL_AVG).forEach((k) => (s[k] = 0));


    ["hp%", "atk%", "def%", "er", "cr", "cd", "healing%", "shield%", "all_dmg%",


      "na_dmg%", "ca_dmg%", "plunge_dmg%", "skill_dmg%", "burst_dmg%",


      ...GC.ELEMENTS.map((e) => e + "_dmg%"),


      ...Object.keys(GC.TRANSFORMATIVE_COEF).map((r) => r + "_dmg%"),


      ...Object.keys(GC.TRANSFORMATIVE_COEF).map((r) => r + "_base%"),


      ...Object.keys(GC.TRANSFORMATIVE_COEF).flatMap((r) => [r + "_cr", r + "_cd"]),


      ...Object.keys(GC.LUNAR_REACTIONS).map((r) => r + "_elevation"),


      ...Object.keys(GC.LUNAR_REACTIONS).map((r) => r + "_additive"),


      ...Object.keys(GC.LUNAR_REACTIONS).map((r) => r + "_base_em"),


      ...Object.keys(GC.AMPLIFYING).map((r) => r + "_dmg%"),


      ...Object.keys(GC.ADDITIVE_COEF).map((r) => r + "_dmg%"),


      "em_from_hp",


    ].forEach((k) => (s[k] = s[k] || 0));


    s.cr = GC.BASE_CRIT_RATE; s.cd = GC.BASE_CRIT_DMG; s.er = 1.0; // base ER is 100%


    return s;


  };


  const add = (s, stat, value) => { s[stat] = (s[stat] || 0) + value; };





  GC.kqmStandardSubstats = function (liquid) {


    const subs = {};


    GC.SUBSTAT_TYPES.forEach((t) => (subs[t] = GC.KQM_FIXED_ROLLS * GC.SUBSTAT_ROLL_AVG[t]));


    const alloc = liquid && Object.keys(liquid).length ? liquid : GC.KQM_DEFAULT_LIQUID;


    const total = Object.values(alloc).reduce((a, b) => a + b, 0);


    if (total > GC.KQM_LIQUID_ROLLS + 1e-9) throw new Error(`kqm liquid allocation has ${total} rolls, KQM standard allows ${GC.KQM_LIQUID_ROLLS}`);


    Object.entries(alloc).forEach(([stat, rolls]) => {


      if (!(stat in GC.SUBSTAT_ROLL_AVG)) throw new Error(`unknown substat in kqm_liquid: ${stat}`);


      subs[stat] = (subs[stat] || 0) + rolls * GC.SUBSTAT_ROLL_AVG[stat];


    });


    return subs;


  };





  const artifactStats = (artifacts) => {


    const s = baseStats();


    artifacts.pieces.forEach((p) => {


      if (p.main_stat) add(s, p.main_stat, p.main_value);


      Object.entries(p.substats).forEach(([k, v]) => add(s, k, v));


    });


    if (artifacts.use_kqm_standard && !artifacts.pieces.some((p) => p.substats && Object.keys(p.substats).length)) {


      const subs = GC.kqmStandardSubstats(Object.keys(artifacts.liquid).length ? artifacts.liquid : null);


      Object.entries(subs).forEach(([k, v]) => add(s, k, v));


    }


    return s;


  };





  const applyEffect = (s, eff, enemyMods) => {


    const v = eff.value * eff.uptime;


    if (eff.scope === "enemy" || eff.stat.startsWith("enemy_")) {


      if (enemyMods) enemyMods[eff.stat] = (enemyMods[eff.stat] || 0) + v;


      return;


    }


    if (eff.stat === "burst_dmg_from_er") {


      add(s, "burst_dmg%", Math.min(0.75, eff.value * eff.uptime * (s.er || 0)));


      return;


    }


    add(s, eff.stat, v);


  };





  const collectSetEffects = (char, setDb) => {


    const counts = {};


    char.artifacts.pieces.forEach((p) => (counts[p.set_name] = (counts[p.set_name] || 0) + 1));


    const out = [];


    Object.entries(counts).forEach(([setName, n]) => {


      const entry = setDb[String(setName).toLowerCase()];


      if (!entry) return;


      const text = entry.text || {};


      [2, 4].forEach((req) => {


        if (n < req) return;


        let effects = (entry.effects || {})[String(req)];


        if (!effects && text) {


          const raw = typeof text === "object" ? text[String(req)] : text;


          if (raw) effects = GC.parseEffectText(raw);


        }


        (effects || []).forEach((e) => out.push(effectFromDict({ ...e, scope: e.scope || "self", note: e.note || `${setName} ${req}pc` })));


      });


    });


    return out;


  };





  const computeStats = (team, char, setDb) => {


    const enemyMods = {};


    const selfEffects = [];


    const w = char.weapon;


    if (w.substat_stat) selfEffects.push(effectFromDict({ stat: w.substat_stat, value: w.substat_value, note: w.name + " substat" }));


    const teamEffects = [];


    w.effects.forEach((e) => (e.scope === "team" ? teamEffects : selfEffects).push(e));


    (char.passive_effects || []).forEach((e) => { const ef = effectFromDict(e); (ef.scope === "team" ? teamEffects : selfEffects).push(ef); });


    collectSetEffects(char, setDb).forEach((e) => (e.scope === "team" ? teamEffects : selfEffects).push(e));


    char._teamEffects = teamEffects;


    (char.constellations || []).forEach((con, ci) => {


      if (ci + 1 <= char.constellation) (con.effects || []).forEach((e) => {


        const eff = effectFromDict({ ...e, note: e.note || `C${ci + 1} ${con.name || ""}` });


        (eff.scope === "team" ? teamEffects : selfEffects).push(eff);


      });


    });


    char.buffs.filter((b) => b.scope === "self").forEach((b) => selfEffects.push(b));


    team.characters.forEach((other) => {


      // team-scope buffs also apply to their source ("all nearby party members")


      [...(other.buffs || []), ...(other._teamEffects || [])].forEach((b) => {


        if (b.scope === "team" && (b.target == null || b.target === char.name)) {


          if (b.stat === "em_from_hp") return; // resolved in computeAllStats with the source's HP


          selfEffects.push(b);


        }


      });


    });


    GC.resonanceEffects(team.characters.map((c) => c.element)).forEach((r) => {


      if (r.scope === "enemy") { /* applied once in computeAllStats */ }


      else selfEffects.push(r);


    });


    char.buffs.filter((b) => b.scope === "enemy").forEach((b) => { enemyMods[b.stat] = (enemyMods[b.stat] || 0) + b.value * b.uptime; });





    const s = artifactStats(char.artifacts);


    // parsed "for Ns" durations -> uptime relative to the rotation length


    const rot = char.rotation_time || team.team_rotation_time || 20;


    selfEffects.forEach((e) => {


      if (e.duration && e.uptime === 1) e.uptime = Math.min(1, e.duration / rot);


    });


    selfEffects.forEach((e) => {


      if (e.scope === "enemy" || String(e.stat).startsWith("enemy_")) {


        enemyMods[e.stat] = (enemyMods[e.stat] || 0) + e.value * (e.uptime != null ? e.uptime : 1);


      } else applyEffect(s, e);


    });


    if (char.ascension_stat) add(s, char.ascension_stat, char.ascension_value);





    const baseAtkTotal = char.base_atk + char.weapon.base_atk;


    const hp = char.base_hp * (1 + (s["hp%"] || 0)) + (s.hp || 0);


    const def = char.base_def * (1 + (s["def%"] || 0)) + (s.def || 0);


    let atk = baseAtkTotal * (1 + (s["atk%"] || 0)) + (s.atk || 0);


    if (s.atk_from_hp) atk += Math.min(s.atk_from_hp * hp, 4.0 * baseAtkTotal);


    if (s.atk_from_er) atk += Math.min(s.atk_from_er * Math.max(0, (s.er || 0) - 1.0), 0.80) * baseAtkTotal;


    if (s.em_from_hp) s.em = (s.em || 0) + s.em_from_hp * hp;


    if (s.atk_from_em) atk += Math.min(s.atk_from_em * (s.em || 0), 0.80) * baseAtkTotal;


    if (s.er_from_em) s.er = (s.er || 1.0) + s.er_from_em * (s.em || 0);


    for (const base of ["em", "atk", "hp", "def"]) {


      const k = "all_dmg_from_" + base;


      if (s[k]) s["all_dmg%"] = (s["all_dmg%"] || 0) + s[k] * (base === "em" ? (s.em || 0) : base === "atk" ? atk : base === "hp" ? hp : def);


    }


    s.hp = hp; s.def = def; s.atk = atk; s.base_atk = baseAtkTotal;


    s.cr = Math.min(1, s.cr || 0);


    return [s, enemyMods];


  };





  const computeAllStats = (team, setDb) => {


    const statsMap = {};


    const enemyMods = {};


    team.characters.forEach((c) => computeStats(team, c, setDb)); // pre-pass: cache _teamEffects


    team.characters.forEach((c) => {


      const [s, em] = computeStats(team, c, setDb);


      statsMap[c.name] = s;


      Object.entries(em).forEach(([k, v]) => { enemyMods[k] = (enemyMods[k] || 0) + v; });


    });


    GC.resonanceEffects(team.characters.map((c) => c.element)).forEach((r) => {


      if (r.scope === "enemy") enemyMods[r.stat] = (enemyMods[r.stat] || 0) + r.value * r.uptime;


    });


    // team-scope derived stats (e.g. Key of Khaj-Nisut team EM from HP) resolve


    // against the SOURCE character's final HP


    team.characters.forEach((c) => {


      team.characters.forEach((other) => {


        [...(other.buffs || []), ...(other._teamEffects || [])].forEach((b) => {


          if (b.scope === "team" && b.stat === "em_from_hp" && (b.target == null || b.target === c.name)) {


            add(statsMap[c.name], "em", b.value * (b.uptime != null ? b.uptime : 1) * (statsMap[other.name].hp || 0));


          }


        });


      });


    });


    return [statsMap, enemyMods];


  };





  // ---------------- damage ----------------


  const defMultiplier = (cl, el, shred) => {


    shred = Math.max(0, Math.min(0.9, shred || 0));


    return (cl + 100) / ((cl + 100) + (el + 100) * (1 - shred));


  };


  const resMultiplier = (res, shred) => {


    const r = res - (shred || 0);


    if (r < 0) return 1 - r / 2;


    if (r < 0.75) return 1 - r;


    return 1 / (4 * r + 1);


  };


  const critExpectation = (cr, cd) => 1 + Math.max(0, Math.min(1, cr)) * Math.max(0, cd);


  const levelMult = (level) => GC.REACTION_LEVEL_MULT[level] ?? GC.REACTION_LEVEL_MULT[90];


  const amplifyingMultiplier = (reaction, elem, em, rb) =>


    GC.AMPLIFYING[reaction][elem] * (1 + GC.emBonusAmplifying(em) + (rb || 0));


  const additiveFlat = (reaction, em, level, rb) =>


    GC.ADDITIVE_COEF[reaction] * levelMult(level) * (1 + GC.emBonusAdditive(em) + (rb || 0));


  const transformativeDamage = (reaction, em, resM, level, rb, baseBonus) =>


    GC.TRANSFORMATIVE_COEF[reaction] * levelMult(level) * (1 + (baseBonus || 0))


      * (1 + GC.emBonusTransformative(em) + (rb || 0)) * resM;





  const hitDamage = (p) => { // p.baseAddEm: added to talent mult per EM


    const crit = critExpectation(p.cr, p.cd);


    let reactionMult = 1, reactionAdd = 0, total;


    if ((p.reaction && GC.LUNAR_REACTIONS[p.reaction]) || (p.emScaling && p.reaction && GC.TRANSFORMATIVE_COEF[p.reaction])) {


      // direct lunar damage (KQM lunar guide + gcsim): no DEF, no level mult, regular dmg% does not apply


      // Talent% x scaling x (1+base bonus) x (1+6*EM/(EM+2000)+RB) + additive base [Pale Hymn, after EM bracket]


      // x (1+elev) x RES


      let t = (p.scalingStat * (p.mult * (1 + (p.baseBonus || 0)) + (p.baseAddEm || 0) * p.em)


        * (1 + GC.emBonusLunar(p.em) + (p.rb || 0)) + (p.additiveBase || 0))


        * (1 + (p.elevation || 0)) * p.resM * p.uptime;


      if (p.reactionCrit) t *= critExpectation(p.reactionCrit[0], p.reactionCrit[1]);


      return { raw: p.scalingStat * p.mult, crit: 1, def: 1, res: p.resM, reaction_mult: 1, reaction_add: t, total: t };


    }


    if (p.emScaling && p.reaction && GC.TRANSFORMATIVE_COEF[p.reaction]) {


      // flat EM damage considered transformative reaction DMG:


      // scales with base bonus + reaction bonus and RES, but not EM bonus / DEF / crit


      reactionAdd = p.mult * p.em * (1 + (p.baseBonus || 0)) * (1 + (p.rb || 0)) * p.resM * p.uptime;


      if (p.reactionCrit) reactionAdd *= critExpectation(p.reactionCrit[0], p.reactionCrit[1]);


      return { raw: p.mult * p.em, crit: 1, def: 1, res: p.resM, reaction_mult: 1, reaction_add: reactionAdd, total: reactionAdd };


    }


    const raw = p.scalingStat * p.mult * (1 + p.dmgBonus);


    const body = raw * crit * p.defM * p.resM;


    if (p.reaction && GC.AMPLIFYING[p.reaction]) {


      const amp = amplifyingMultiplier(p.reaction, p.triggerElement, p.em, p.rb);


      reactionMult = (1 - p.uptime) + p.uptime * amp;


      total = body * reactionMult;


    } else if (p.reaction && GC.ADDITIVE_COEF[p.reaction]) {


      const a = additiveFlat(p.reaction, p.em, p.level, p.rb);


      reactionAdd = a * (1 + p.dmgBonus) * crit * p.defM * p.resM * p.uptime;


      total = body + reactionAdd;


    } else if (p.reaction && GC.TRANSFORMATIVE_COEF[p.reaction]) {


      let t = transformativeDamage(p.reaction, p.em, p.resM, p.level, p.rb, p.baseBonus);


      if (p.reactionCrit) t *= critExpectation(p.reactionCrit[0], p.reactionCrit[1]);


      reactionAdd = t * p.uptime;


      total = body + reactionAdd;


    } else total = body;


    return { raw, crit, def: p.defM, res: p.resM, reaction_mult: reactionMult, reaction_add: reactionAdd, total };


  };





  // ---------------- rotation ----------------


  const dmgBonus = (stats, element, dmgType) =>


    (stats["all_dmg%"] || 0) + (stats[element + "_dmg%"] || 0) + (dmgType !== "other" ? stats[dmgType + "_dmg%"] || 0 : 0);





  const talentKeyForHit = (char, hit) => {


    if (hit.kit) {


      const prefix = hit.kit.split(" ")[0].toUpperCase();


      return { NA: "na", E: "skill", Q: "burst" }[prefix] || "na";


    }


    return { na: "na", ca: "na", plunge: "na", skill: "skill", burst: "burst" }[hit.dmg_type] || "na";


  };


  const effectiveTalentLevel = (char, key) => {


    let lvl = char.talents[key] ?? 10;


    Object.entries(char.talent_boost || {}).forEach(([con, tkey]) => {


      if (char.constellation >= Number(con) && tkey === key) lvl += 3;


    });


    return Math.min(13, lvl);


  };





  const evaluateHit = (char, stats, enemy, enemyMods, hit, elementOverride, state) => {
    state = state || {};


    if (elementOverride && ["na", "ca", "plunge"].includes(hit.dmg_type)) hit = { ...hit, element: elementOverride };


    let mult;


    if (hit.kit) {


      if (!(hit.kit in char.kit)) throw new Error(`${char.name}: rotation references kit label '${hit.kit}' but parsed kit has ${Object.keys(char.kit).sort()}`);


      const prefix = hit.kit.split(" ")[0].toUpperCase();


      const label = hit.kit.includes(" ") ? hit.kit.split(" ").slice(1).join(" ") : hit.kit;


      const eff = effectiveTalentLevel(char, talentKeyForHit(char, hit));


      const levels = (char.kit_levels[prefix] || {})[label];


      const base = (levels && levels[eff - 1] > 0) ? levels[eff - 1] : char.kit[hit.kit];


      mult = base * (hit.mult || 1);


    } else mult = hit.mult;


    if (state && hit.mult_state_if) {
      const c = hit.mult_state_if, v = state[c.key] || 0;
      const ok = c.op === ">" ? v > c.value : c.op === ">=" ? v >= c.value : c.op === "<" ? v < c.value : c.op === "<=" ? v <= c.value : v === c.value;
      if (ok) mult = (mult || 1) * (c.mult || 1);
    }
    if (state && hit.state_mult) {
      const sm = hit.state_mult, v = state[sm.key] || 0;
      const pts = sm.cap != null ? Math.min(sm.cap, v) : v;
      mult = (mult || 1) * (1 + pts * (sm.per || 0));
    }


    if (!(mult > 0)) return { label: hit.label || hit.kit, mult, element: hit.element, reaction: hit.reaction, total: 0, detail: null };


    const scalingStat = { atk: stats.atk, hp: stats.hp, def: stats.def, em: stats.em || 0 }[hit.scaling];


    const db = dmgBonus(stats, hit.element, hit.dmg_type);


    const defM = defMultiplier(char.level, enemy.level, enemy.def_shred + (enemyMods.enemy_def_shred || 0));


    const baseRes = enemy.res[hit.element] ?? enemy.res.all ?? 0.10;


    const resShred = enemy.res_shred + (enemyMods.enemy_res_shred || 0) + (enemyMods["enemy_res_shred:" + hit.element] || 0);


    const resM = resMultiplier(baseRes, resShred);


    const rb = hit.reaction ? stats[GC.reactionBonusStat(hit.reaction)] || 0 : 0;


    const baseBonus = hit.reaction ? stats[GC.reactionBaseStat(hit.reaction)] || 0 : 0;


    const elevation = hit.reaction ? stats[GC.reactionElevationStat(hit.reaction)] || 0 : 0;


    const additiveBase = hit.reaction ? stats[hit.reaction + "_additive"] || 0 : 0;


    const baseAddEm = hit.reaction ? stats[GC.reactionBaseEmStat(hit.reaction)] || 0 : 0;


    let reactionCrit = null;


    if (hit.reaction) {


      const [crKey, cdKey] = GC.reactionCritStats(hit.reaction);


      reactionCrit = [Math.min(1, stats.cr + (stats[crKey] || 0)), stats.cd + (stats[cdKey] || 0)];


    }


    const cr0 = stats.cr + (hit.dmg_type === "plunge" ? (stats.plunge_cr || 0) : 0);
    const cd0 = stats.cd + (hit.dmg_type === "plunge" ? (stats.plunge_cd || 0) : 0);
    const detail = hitDamage({
      scalingStat, mult, dmgBonus: db, cr: cr0, cd: cd0, defM, resM,


      reaction: hit.reaction, uptime: hit.reaction_uptime, triggerElement: hit.element,


      em: stats.em || 0, rb, level: char.level, emScaling: hit.scaling === "em", baseBonus,


      reactionCrit, elevation, additiveBase, baseAddEm,


    });


    return { label: hit.label || hit.kit, mult, element: hit.element, reaction: hit.reaction, total: detail.total, detail };


  };





  const evaluateCharacter = (char, stats, enemy, enemyMods, actionsIn, rotTimeIn, infusion, state) => {
    state = state || {};


    const actions = [];


    let totalDamage = 0, totalTime = 0;


    const icdState = {};


    (actionsIn || char.rotation).forEach((a) => {


      const hits = [];


      let ad = 0;


      a.hits.forEach((h) => {


        const ov = (infusion && (infusion.types || []).includes(h.dmg_type)) ? infusion.element : null;


        const r = evaluateHit(char, stats, enemy, enemyMods, h, ov, state);


        if (h.icd && h.reaction && r.reaction) {


          const key = char.name + "|" + h.reaction;


          let [cnt, t0] = icdState[key] || [0, totalTime];


          if (totalTime - t0 >= 2.5) { cnt = 0; t0 = totalTime; }


          cnt += 1;


          if (cnt > 3 && r.detail) r.total -= r.detail.reaction_add; // standard ICD: 3 hits / 2.5s


          icdState[key] = [cnt, t0];


        }


        hits.push(r); ad += r.total;


      });
      if (a.state_add) for (const k of Object.keys(a.state_add)) state[k] = (state[k] || 0) + a.state_add[k];
      if (a.state_consume) for (const k of a.state_consume) state[k] = 0;


      totalDamage += ad; totalTime += a.time;


      actions.push({ name: a.name, time: a.time, damage: ad, hits });


    });


    const rotTime = rotTimeIn != null ? rotTimeIn : (char.rotation_time || totalTime);


    return { character: char.name, element: char.element, rotation_time: rotTime,


             rotation_damage: totalDamage, dps: rotTime > 0 ? totalDamage / rotTime : 0, actions };


  };





  const evaluateTeam = (team, statsMap, enemyMods) => {


    if (team.team_rotation && team.team_rotation.length) {
      const SPECIAL = new Set(["dash", "walk", "jump", "swap"]);
      const byName = {};
      team.characters.forEach((c) => { byName[c.name.toLowerCase()] = c; });
      const perChar = {};
      team.characters.forEach((c) => { perChar[c.name] = []; });
      team.team_rotation.forEach((step) => {
        const char = byName[String(step.character || "").toLowerCase()];
        if (!char) throw new Error(`team_rotation references unknown character '${step.character}'`);
        if (SPECIAL.has(String(step.action || "").toLowerCase())) return;
        const action = char.rotation.find((a) => a.name === step.action);
        if (!action) throw new Error(`${char.name}: team_rotation references unknown action '${step.action}'`);
        const cnt = Math.max(1, parseInt(step.count || 1, 10) || 1);
        for (let i = 0; i < cnt; i++) perChar[char.name].push(action);
      });
      const infusionFor = (char, action) => {
        const inf = char.kit_infusions || {};
        const keys = [action.name, ...action.hits.map((h) => h.kit).filter(Boolean)];
        for (const key of keys) {
          const prefix = String(key).split(" ")[0].toUpperCase();
          if (inf[prefix]) return inf[prefix];
        }
        return null;
      };
      const stateByChar = {};
      team.characters.forEach((c) => { stateByChar[c.name] = {}; });
      const evals = {}, evalsInf = {};
      team.characters.forEach((c) => {
        evals[c.name] = evaluateCharacter(c, statsMap[c.name], team.settings.enemy, enemyMods, perChar[c.name], null, null, stateByChar[c.name]);
        const inf = perChar[c.name].map((a) => infusionFor(c, a)).find(Boolean) || null;
        evalsInf[c.name] = inf ? evaluateCharacter(c, statsMap[c.name], team.settings.enemy, enemyMods, perChar[c.name], null, inf) : evals[c.name];
      });
      const cursors = {};
      team.characters.forEach((c) => { cursors[c.name] = 0; });
      const infState = {};
      const timeline = [];
      let start = 0, prevChar = null;
      const minSwap = team.settings.min_swap_time || 0;
      team.team_rotation.forEach((step) => {
        const char = byName[String(step.character || "").toLowerCase()];
        if (char.name !== prevChar && minSwap > 0) start += minSwap;
        prevChar = char.name;
        const count = Math.max(1, parseInt(step.count || 1, 10) || 1);
        const isSpecial = SPECIAL.has(String(step.action || "").toLowerCase());
        let ev;
        if (isSpecial) ev = { time: 0.5, damage: 0, hits: [] };
        else {
          const cnt0 = Math.max(1, parseInt(step.count || 1, 10) || 1);
          ev = evals[char.name].actions[cursors[char.name]];
          cursors[char.name] += cnt0;
        }
        if (!isSpecial) {
          const action = char.rotation.find((a) => a.name === step.action);
          const inf = action && infusionFor(char, action);
          if (inf) {
            const dur = inf.duration || 0;
            infState[char.name] = { element: inf.element, types: inf.types || [], until: dur ? start + dur : Infinity };
          }
        }
        const active = infState[char.name];
        const useInf = active && start < active.until;
        if (useInf && !isSpecial) ev = evalsInf[char.name].actions[cursors[char.name] - 1];
        const time = step.time || (isSpecial ? ev.time : ev.time * count);
        timeline.push({ start, character: char.name, action: step.action, time, damage: ev.damage * count, hits: ev.hits, count, infused: !!useInf });
        start += time;
      });
      const totalTime = team.team_rotation_time || start;


      const chars = team.characters.map((c) => {


        const ev = evals[c.name];


        return { ...ev, rotation_time: totalTime, dps: totalTime > 0 ? ev.rotation_damage / totalTime : 0 };


      });


      return { team: team.name, team_dps: chars.reduce((a, c) => a + c.dps, 0),


               characters: chars, team_rotation: { time: totalTime, steps: timeline } };


    }


    const chars = team.characters.map((c) => evaluateCharacter(c, statsMap[c.name], team.settings.enemy, enemyMods));


    return { team: team.name, team_dps: chars.reduce((a, c) => a + c.dps, 0), characters: chars };


  };





  // ---------------- loader ----------------


  GC.loadTeam = function (raw, db) {


    db = db || globalThis.GC_DATA || { characters: {}, weapons: {}, sets: {} };


    db.characters = db.characters || {}; db.weapons = db.weapons || {}; db.sets = db.sets || {};


    const settings = settingsFromDict(raw.settings);


    const chars = (raw.characters || []).map((cd) => {


      cd = { ...cd };


      const ce = db.characters[String(cd.name || "").toLowerCase()];


      if (ce) {


        cd.element = cd.element ?? ce.element;


        cd.base_atk = cd.base_atk ?? ce.base_atk;


        cd.base_hp = cd.base_hp ?? ce.base_hp;


        cd.base_def = cd.base_def ?? ce.base_def;


        cd.ascension = cd.ascension ?? ce.ascension;


        cd.kit_text = cd.kit_text ?? ce.kit_text ?? "";


        cd.kit_levels = cd.kit_levels ?? ce.kit_levels ?? {};
        cd.skill_descs = cd.skill_descs ?? ce.skill_descs ?? {};
        cd.special_states = cd.special_states ?? ce.special_states ?? [];
        cd.extra_effects = cd.extra_effects ?? ce.extra_effects ?? [];


        cd.constellations = cd.constellations ?? ce.constellations ?? [];


        cd.talent_boost = cd.talent_boost ?? ce.talent_boost ?? {};


      }


      const we = cd.weapon && db.weapons[String(cd.weapon.name || "").toLowerCase()];


      if (we && cd.weapon) {


        cd.weapon = { ...cd.weapon };


        const r = Math.min(5, Math.max(1, Number(cd.weapon.refine || 1)));


        const REFINE_MULT = [1, 1.25, 1.5, 1.75, 2];


        cd.weapon.base_atk = cd.weapon.base_atk ?? we.base_atk;


        if (we.substat && we.substat.value != null && cd.weapon.substat == null)


          cd.weapon.substat = { ...we.substat, value: we.substat.value * REFINE_MULT[r - 1] };


        if (!cd.weapon.effects && we.effects) cd.weapon.effects = we.effects;


        const rt = we.refine_text || {};


        cd.weapon.text = cd.weapon.text ?? rt[String(r)] ?? we.text ?? "";


      }


      // parse passive/constellation descriptions into effects when missing


      if (ce && cd.passives == null && ce.passives) cd.passives = ce.passives;


      if (cd.passives && cd.passive_effects == null)


        cd.passive_effects = GC.parseEffectText((cd.passives || []).map((p) => p.desc || "").join(" "));


      if (cd.constellations) cd.constellations.forEach((con) => {


        if (!con.effects && con.desc) con.effects = GC.parseEffectText(con.desc);


        else if (!con.effects) con.effects = [];


      });


      const char = characterFromDict(cd, settings.character_level, settings.default_talents);


      if (!(cd.weapon && cd.weapon.level)) char.weapon.level = settings.weapon_level;


      if (char.kit_text && !Object.keys(char.kit).length) char.kit = GC.parseKitText(char.kit_text);
      if (!char.kit_infusions || !Object.keys(char.kit_infusions).length) {
        const inf = {};
        [char.kit_text, ...(char.passives || []).map((pp) => pp.desc || ""), ...(char.constellations || []).map((cc) => cc.desc || "")]
          .forEach((src) => { Object.entries(GC.parseInfusions(src || "")).forEach(([k2, v]) => { if (!inf[k2]) inf[k2] = v; }); });
        Object.entries(char.skill_descs || {}).forEach(([prefix, desc]) => { Object.entries(GC.parseInfusions(desc || "", prefix)).forEach(([k2, v]) => { if (!inf[k2]) inf[k2] = v; }); });
        char.kit_infusions = inf;
      }
      // structured mechanics from the DB: unconditional extra_effects become buffs
      (char.extra_effects || []).forEach((ex) => {
        const val = Number(ex.value);
        if (!Number.isFinite(val) || ex.condition) return;
        const mcon = /^C(\d+)/i.exec(String(ex.source || ""));
        if (mcon && parseInt(mcon[1], 10) > (char.constellation || 0)) return;
        (char.buffs = char.buffs || []).push({
          stat: String(ex.stat || ""), value: val,
          scope: String(ex.scope || "self"),
          duration: ex.duration ? Number(ex.duration) : undefined,
          uptime: 1,
          note: (ex.source || "?") + " (db mechanics)",
        });
      });


      if (char.weapon.text && !char.weapon.effects.length)


        char.weapon.effects = GC.parseEffectText(char.weapon.text).map((e) => effectFromDict(e));


      Object.entries(char.artifacts.set_texts).forEach(([sn, text]) => {


        if (db.sets[sn.toLowerCase()]) return;


        GC.parseEffectText(text).forEach((e) => char.buffs.push(effectFromDict({ ...e, scope: "self", note: e.note || sn })));


      });


      return char;


    });


    const tr = raw.team_rotation || {};


    return { name: String(raw.name || "team"), characters: chars, settings,


             team_rotation: (tr.steps || []).map((s) => ({ character: String(s.character || ""), action: String(s.action || ""), time: Number(s.time || 0), count: Math.max(1, parseInt(s.count || 1, 10) || 1) })),


             team_rotation_time: Number(tr.time || 0) };


  };





  // ---------------- report ----------------


  const fmtPct = (x) => (x * 100).toFixed(1) + "%";


  GC.formatText = function (team, statsMap, enemyMods, result) {


    const enemy = team.settings.enemy;


    const L = [];


    L.push(`=== Team: ${team.name} (standard: ${team.settings.standard}) ===`);


    L.push(`Enemy: level ${enemy.level}, res ${JSON.stringify(enemy.res)}, res shred ${fmtPct((enemyMods.enemy_res_shred || 0) + enemy.res_shred)}, def shred ${fmtPct((enemyMods.enemy_def_shred || 0) + enemy.def_shred)}`);


    L.push("");


    team.characters.forEach((c) => {


      const s = statsMap[c.name];


      L.push(`--- ${c.name} (${c.element}, Lv${c.level}) w/ ${c.weapon.name} ---`);


      L.push(`  ATK ${s.atk.toFixed(0)} (base ${s.base_atk.toFixed(0)}) | HP ${s.hp.toFixed(0)} | DEF ${s.def.toFixed(0)}`);


      L.push(`  CR ${fmtPct(s.cr)} | CD ${fmtPct(s.cd)} | EM ${(s.em || 0).toFixed(0)} | ER ${fmtPct(s.er || 0)}`);


      const dmg = Object.entries(s).filter(([k, v]) => k.endsWith("_dmg%") && v > 0).map(([k, v]) => `${k}=${fmtPct(v)}`);


      if (dmg.length) L.push("  DMG bonuses: " + dmg.join(", "));


    });


    L.push("");


    if (result.team_rotation) {


      L.push(`=== Team rotation (${result.team_rotation.time.toFixed(1)}s) ===`);


      result.team_rotation.steps.forEach((st) => {


        L.push(`  ${st.start.toFixed(1).padStart(5)}s  ${st.character.padEnd(12)} ${st.action.padEnd(18)} ${st.time.toFixed(2)}s  ${st.damage.toFixed(0)}`);


      });


      L.push("");


      L.push("=== Rotation DPS ===");


    } else {


      L.push("=== Rotation DPS ===");


    }


    result.characters.forEach((c) => {


      L.push(`${c.character}: ${c.dps.toFixed(0)} DPS (rotation ${c.rotation_time.toFixed(1)}s, dmg/rot ${c.rotation_damage.toFixed(0)})`);


      c.actions.forEach((a) => {


        const hits = a.hits.map((h) => `${h.label} ${(h.mult * 100).toFixed(1)}%${h.reaction ? " [" + h.reaction + "]" : ""} -> ${h.total.toFixed(0)}`).join(", ");


        L.push(`    ${a.name.padEnd(18)} ${a.time.toFixed(2)}s  ${a.damage.toFixed(0)}  (${hits})`);


      });


    });


    L.push(""); L.push(`TEAM DPS: ${result.team_dps.toFixed(0)}`);


    return L.join("\n");


  };





  // Full pipeline: raw YAML object -> everything


  GC.run = function (raw, db) {


    const team = GC.loadTeam(raw, db);


    const setDb = (db || globalThis.GC_DATA || {}).sets || {};


    const [statsMap, enemyMods] = computeAllStats(team, setDb);


    const result = evaluateTeam(team, statsMap, enemyMods);


    return { team, statsMap, enemyMods, result, text: GC.formatText(team, statsMap, enemyMods, result) };


  };





  globalThis.GC = GC;


  if (typeof module !== "undefined" && module.exports) module.exports = GC;


})();


