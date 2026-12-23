/* Calculator UI: guided form <-> YAML <-> results. Uses GC, GC_FORM, GC_DATA, GC_EXAMPLES, jsYaml. */
(function () {
  "use strict";
  const F = globalThis.GC_FORM;
  const DB = () => globalThis.GC_DATA;

  let state = F.defaultState();

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (x) => (x * 100).toFixed(1) + "%";
  const num = (x) => Math.round(x).toLocaleString("en-US");
  const el = (id) => document.getElementById(id);

  // nanoka static assets (CORS-enabled) for character/weapon/artifact icons
  const NANOKA_ASSETS = "https://static.nanoka.cc/assets/gi/";
  const iconUrl = (icon) => (icon ? `${NANOKA_ASSETS}${icon}.webp` : "");
  const avatarHtml = (icon, letter, cls) =>
    `<span class="${cls}">${icon ? `<img src="${iconUrl(icon)}" crossorigin="anonymous" alt="" loading="lazy" onerror="this.remove()">` : ""}${esc(letter)}</span>`;
  const dumpYaml = (y) => (globalThis.jsYaml ? globalThis.jsYaml.dump(y) : JSON.stringify(y, null, 2));

  // ---------- state helpers ----------
  function setPath(path, value) {
    const keys = path.split(".");
    let o = state;
    for (let i = 0; i < keys.length - 1; i++) o = o[keys[i]];
    const k = keys[keys.length - 1];
    if (o[k] !== undefined && typeof o[k] === "number" && typeof value === "string" && value !== "") value = Number(value);
    o[k] = value;
  }
  const getPath = (path) => path.split(".").reduce((o, k) => (o || {})[k], state);

  // ---------- form rendering ----------
  function datalist(id, values) {
    return `<datalist id="${id}">${values.map((v) => `<option value="${esc(v)}">`).join("")}</datalist>`;
  }

  function teamSettingsHtml() {
    return `<div class="panel"><h2>Team</h2>
      <div class="team-settings">
        <label class="f">Team name<input data-path="name" value="${esc(state.name)}"></label>
        <label class="f">Enemy level<input data-path="enemy.level" type="number" value="${state.enemy.level}"></label>
        <label class="f">Enemy RES (all, %)<input data-path="enemy.res_all" type="number" step="1" value="${state.enemy.res_all * 100}"></label>
        <label class="f">RES shred (%)<input data-path="enemy.res_shred" type="number" step="1" value="${(state.enemy.res_shred || 0) * 100}"></label>
        <label class="f">DEF shred (%)<input data-path="enemy.def_shred" type="number" step="1" value="${(state.enemy.def_shred || 0) * 100}"></label>
        <label class="f">Min swap (s)<input data-path="min_swap_time" type="number" min="0" step="0.1" value="${state.min_swap_time || 0}" title="minimum seconds inserted between two different characters in the team rotation"></label>
      </div>
      <div class="calc-actions">
        <label class="f" style="min-width:200px">Example
          <select id="gc-example"></select></label>
        <label class="f" style="min-width:200px">Load .yaml file
          <input type="file" id="gc-file" accept=".yaml,.yml,.txt" style="padding:3px"></label>
        <button class="ghost small" id="gc-addchar" data-act="add-char">+ add character</button>
        <button class="ghost small" id="gc-share" title="copy share link">share link</button>
      </div>
      <details class="teamrot-box" open>
        <summary>Team rotation — node editor (one shared timeline across characters; overrides per-character rotation timing. Click a node's ▶ right port, then another node's ◀ left port, to connect flow)</summary>
        <div class="row" style="margin:8px 0">
          <label class="f" style="max-width:140px">Total time (s)<input data-path="team_rotation.time" type="number" min="0" step="0.5" value="${state.team_rotation.time || 0}"></label>
          <button class="ghost small" data-act="add-tstep">+ add node</button>
          <span style="font-size:11px;color:var(--text-dim);align-self:center">drag nodes by their header · ⠿ = drag · ▶ = flow out · ◀ = flow in</span>
        </div>
        ${rotCanvasHtml()}
      </details></div>`;
  }

  const ROT_NODE_W = 200, ROT_NODE_H = 118;
  function rotEdgesHtml() {
    const steps = state.team_rotation.steps;
    steps.forEach((st, k) => F.ensureNodeMeta(st, k));
    const byId = {}; steps.forEach((st) => (byId[st.id] = st));
    const paths = [];
    for (const st of steps) {
      const t = st.next && byId[st.next];
      if (!t) continue;
      const x1 = st.x + ROT_NODE_W, y1 = st.y + ROT_NODE_H / 2;
      const x2 = t.x, y2 = t.y + ROT_NODE_H / 2;
      const mx = (x1 + x2) / 2;
      paths.push(`<path class="rot-edge" d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" marker-end="url(#rot-arrow)"/>`);
    }
    const w = Math.max(600, ...steps.map((st) => st.x + ROT_NODE_W + 40));
    const h = Math.max(200, ...steps.map((st) => st.y + ROT_NODE_H + 40));
    return `<svg class="rot-edges" width="${w}" height="${h}" style="width:${w}px;height:${h}px">
      <defs><marker id="rot-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#8db9ff"/></marker></defs>
      ${paths.join("")}
    </svg>`;
  }

  function rotCanvasHtml() {
    const steps = state.team_rotation.steps;
    steps.forEach((st, k) => F.ensureNodeMeta(st, k));
    const h = Math.max(210, ...steps.map((st) => st.y + ROT_NODE_H + 30), 210);
    const nodes = steps.map((st, k) => {
      const ch = state.characters.find((c) => c.name === st.character);
      const acts = ch ? ch.rotation.actions.map((a) => a.name) : [];
      const col = ch ? (F.ELEMENT_COLORS[ch.element] || "#5b8def") : "#5b8def";
      const base = st.action && st.action.startsWith("h") ? st.action.slice(1) : st.action;
      const holdAlt = acts.includes("h" + base) ? "h" + base : null;
      const tapAlt = st.action && st.action.startsWith("h") && acts.includes(st.action.slice(1)) ? st.action.slice(1) : null;
      const showHold = !!(holdAlt || tapAlt);
      const actIcon = /^N/i.test(st.action || "") ? "🗡" : /^(E|hE|Q|hQ)/i.test(st.action || "") ? "✨" : /dash|walk|jump|swap/i.test(st.action || "") ? "💨" : "▶";
      const isSpecial = /^(dash|walk|jump|swap)$/i.test(st.action || "");
      return `<div class="rot-node" data-id="${esc(st.id)}" style="left:${st.x}px;top:${st.y}px;border-color:${col}">
        <div class="rot-node-head" style="background:${col}26">
          <span class="rot-node-icon" style="background:${col}">${actIcon}</span>
          <select data-path="team_rotation.steps.${k}.character" style="min-width:0;flex:1">
            ${state.characters.map((c) => `<option value="${esc(c.name)}" ${c.name === st.character ? "selected" : ""}>${esc(c.name || "?")}</option>`).join("")}
          </select>
          <span class="rot-drag" title="drag node">⠿</span>
          <button class="danger small" data-act="del-tstep" data-i="${k}" title="delete node">✕</button>
        </div>
        <div class="rot-node-body">
          <label class="f">action<input data-path="team_rotation.steps.${k}.action" list="tsacts-${k}" value="${esc(st.action)}" placeholder="E, Q, N2, CA, dash…"></label>
          <datalist id="tsacts-${k}">${[...acts, "dash", "walk", "jump", "swap"].map((a) => `<option value="${esc(a)}">`).join("")}</datalist>
          <div class="row" style="gap:6px">
            ${showHold ? `<label class="rot-hold" title="tap / hold variant"><input type="checkbox" data-act="hold-step" data-i="${k}" ${st.action && st.action.startsWith("h") ? "checked" : ""}> hold</label>` : ""}
            ${!isSpecial ? `<label class="f" style="max-width:64px">×<select data-path="team_rotation.steps.${k}.count">${[1,2,3,4,5,6,7,8,9,10].map((n) => `<option value="${n}" ${Number(st.count || 1) === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>` : ""}
            <label class="f" style="max-width:86px">time(s)<input data-path="team_rotation.steps.${k}.time" type="number" min="0" step="0.1" value="${st.time || 0}"></label>
          </div>
        </div>
        <div class="port out" data-act="port-out" data-i="${k}" title="flow out — click, then a left port">▶</div>
        <div class="port in" data-act="port-in" data-i="${k}" title="flow in">◀</div>
      </div>`;
    }).join("");
    return `<div id="gc-rot-canvas" style="height:${h}px">${rotEdgesHtml()}${nodes}
      ${steps.length === 0 ? `<div class="rot-empty">no nodes yet — click “+ add node”, pick a character and an action, then connect nodes with the ▶ / ◀ ports</div>` : ""}</div>`;
  }

  function mainsHtml(c, i) {
    return F.SLOTS.map((slot) => `
      <label class="f">${slot} set<input data-path="characters.${i}.artifacts.sets.${slot}" list="setlist" value="${esc((c.artifacts.sets && c.artifacts.sets[slot]) || c.artifacts.set || "")}" placeholder="set" style="max-width:150px"></label>
      <label class="f">${slot}
        <select data-path="characters.${i}.artifacts.mains.${slot}.stat">
          ${F.SLOT_MAINS[slot].map((s) => `<option value="${s}" ${c.artifacts.mains[slot].stat === s ? "selected" : ""}>${s}${F.MAIN_STAT_VALUE[s] != null ? " (" + (F.MAIN_STAT_VALUE[s] < 1 ? pct(F.MAIN_STAT_VALUE[s]) : F.MAIN_STAT_VALUE[s]) + ")" : ""}</option>`).join("")}
        </select></label>`).join("");
  }

  function subsHtml(c, i) {
    if (!c.artifacts.substats) c.artifacts.substats = {};
    return F.SLOTS.map((slot) => {
      const subs = (c.artifacts.substats[slot] = c.artifacts.substats[slot] || []);
      while (subs.length < 4) subs.push({ stat: "", value: 0 });
      return `<div class="sub-row"><span class="sub-slot">${slot}</span>` + subs.map((sb, k) => `
        <label class="f" style="min-width:74px;flex:0 1 90px"><select data-path="characters.${i}.artifacts.substats.${slot}.${k}.stat">${F.SUBSTAT_OPTIONS.map((o) => `<option value="${o}" ${sb.stat === o ? "selected" : ""}>${o || "—"}</option>`).join("")}</select></label>
        <label class="f" style="min-width:60px;max-width:84px"><input data-path="characters.${i}.artifacts.substats.${slot}.${k}.value" type="number" step="any" value="${sb.value}"></label>`).join("") + `</div>`;
    }).join("");
  }

  function liquidHtml(c, i) {
    return F.LIQUID_STATS.map((s) => `
      <label class="f">${s}<input data-path="characters.${i}.artifacts.liquid.${s}" type="number" min="0" step="1" value="${c.artifacts.liquid[s] || 0}"></label>`).join("");
  }

  function buffsHtml(c, i) {
    const db = DB();
    const ce = db.characters[String(c.name).toLowerCase()];
    let auto = "";
    if (ce && globalThis.GC && GC.parseEffectText) {
      const fx = [];
      (ce.passives || []).forEach((p, pi) => GC.parseEffectText(p.desc || "").forEach((e) => fx.push({ ...e, src: "A" + (pi + 1) })));
      (ce.constellations || []).forEach((con, ci) => {
        if (ci < Number(c.constellation || 0)) (con.effects && con.effects.length ? con.effects : GC.parseEffectText(con.desc || "")).forEach((e) => fx.push({ ...e, src: "C" + (ci + 1) }));
      });
      (ce.special_states || []).forEach((st) => fx.push({ src: (st.source || "?").toUpperCase(), stat: "STATE: " + st.name, value: st.duration != null ? st.duration + "s" : "", note: st.description || "", scope: "" }));
      (ce.extra_effects || []).forEach((ex) => fx.push({ src: String(ex.source || "?").toUpperCase(), stat: ex.stat, value: ex.value, note: (ex.condition || "") + (ex.duration ? " (" + ex.duration + "s)" : ""), scope: ex.scope }));
      if (fx.length) auto = `<div class="auto-fx" style="margin-bottom:6px;font-size:12px;color:var(--text-dim)">auto from kit: ${fx.map((e) => `<code title="${esc(e.note || "")}" style="margin-right:4px">${esc(e.src)} ${esc(e.stat)} ${typeof e.value === "number" ? (Math.abs(e.value) < 1 && String(e.stat).includes("%") ? (e.value * 100).toFixed(2) + "%" : e.value) : esc(e.value)}${e.scope && e.scope !== "self" ? " (" + e.scope + ")" : ""}</code>`).join("")}</div>`;
    }
    const rows = c.buffs.map((b, j) => `
      <div class="buff-row">
        <label class="f">stat<input data-path="characters.${i}.buffs.${j}.stat" list="statopts" value="${esc(b.stat)}"></label>
        <label class="f">value<input data-path="characters.${i}.buffs.${j}.value" type="number" step="any" value="${b.value}"></label>
        <label class="f">scope<select data-path="characters.${i}.buffs.${j}.scope">${F.SCOPES.map((s) => `<option ${b.scope === s ? "selected" : ""}>${s}</option>`).join("")}</select></label>
        <label class="f">target<input data-path="characters.${i}.buffs.${j}.target" value="${esc(b.target)}" placeholder="(team)"></label>
        <label class="f">uptime<input data-path="characters.${i}.buffs.${j}.uptime" type="number" step="0.05" min="0" max="1" value="${b.uptime}"></label>
        <label class="f">note<input data-path="characters.${i}.buffs.${j}.note" value="${esc(b.note)}"></label>
        <button class="danger small" data-act="del-buff" data-i="${i}" data-j="${j}">x</button>
      </div>`).join("");
    return auto + rows + `<button class="ghost small" data-act="add-buff" data-i="${i}">+ custom buff</button>`;
  }

  function hitRowHtml(c, i, a, h, j) {
    const labels = Object.keys(globalThis.GC.parseKitText(c.kit_text || ""));
    return `<tr>
      <td><input data-path="characters.${i}.rotation.actions.${a}.hits.${j}.kit" list="kitlabels-${i}" value="${esc(h.kit)}" placeholder="kit label" style="width:130px"></td>
      <td><input data-path="characters.${i}.rotation.actions.${a}.hits.${j}.mult" type="number" step="any" min="0" value="${h.mult}" style="width:64px" title="repeat count"></td>
      <td><select data-path="characters.${i}.rotation.actions.${a}.hits.${j}.element">${F.ELEMENTS.map((e) => `<option ${h.element === e ? "selected" : ""}>${e}</option>`).join("")}</select></td>
      <td><select data-path="characters.${i}.rotation.actions.${a}.hits.${j}.scaling">${["atk", "hp", "def", "em"].map((s) => `<option ${h.scaling === s ? "selected" : ""}>${s}</option>`).join("")}</select></td>
      <td><select data-path="characters.${i}.rotation.actions.${a}.hits.${j}.dmg_type">${["other", "na", "ca", "plunge", "skill", "burst"].map((s) => `<option ${h.dmg_type === s ? "selected" : ""}>${s}</option>`).join("")}</select></td>
      <td><select data-path="characters.${i}.rotation.actions.${a}.hits.${j}.reaction">${F.REACTIONS.map((r) => `<option value="${r}" ${h.reaction === r ? "selected" : ""}>${r || "-"}</option>`).join("")}</select></td>
      <td><input data-path="characters.${i}.rotation.actions.${a}.hits.${j}.reaction_uptime" type="number" step="0.05" min="0" max="1" value="${h.reaction_uptime}" style="width:60px" title="reaction uptime"></td>
      <td><button class="danger small" data-act="del-hit" data-i="${i}" data-a="${a}" data-j="${j}">x</button></td>
    </tr>`;
  }

  function actionHtml(c, i, a, ai) {
    const labels = Object.keys(globalThis.GC.parseKitText(c.kit_text || ""));
    const hits = a.hits.map((h, j) => hitRowHtml(c, i, a, h, j)).join("");
    return `<div class="action-block">
      <div class="row">
        <label class="f">action<input data-path="characters.${i}.rotation.actions.${ai}.name" value="${esc(a.name)}"></label>
        <label class="f">time (s)<input data-path="characters.${i}.rotation.actions.${ai}.time" type="number" step="0.1" min="0" value="${a.time}" style="max-width:90px"></label>
        <button class="ghost small" data-act="add-hit" data-i="${i}" data-a="${ai}">+ hit</button>
        <button class="danger small" data-act="del-action" data-i="${i}" data-a="${ai}">remove action</button>
      </div>
      <datalist id="kitlabels-${i}">${labels.map((l) => `<option value="${esc(l)}">`).join("")}</datalist>
      <div class="table-scroll"><table class="hits"><thead><tr><th>kit label</th><th>x</th><th>element</th><th>scales</th><th>type</th><th>reaction</th><th>uptime</th><th></th></tr></thead>
      <tbody>${hits}</tbody></table></div>
    </div>`;
  }

  function charCardHtml(c, i) {
    const db = DB();
    const ce = db.characters[String(c.name).toLowerCase()];
    const elem = c.element || (ce && ce.element) || "physical";
    const color = F.ELEMENT_COLORS[elem] || "#5b8def";
    const custom = ce ? "" : `
      <div class="row">
        <label class="f">element<select data-path="characters.${i}.element">${F.ELEMENTS.map((e) => `<option ${c.element === e ? "selected" : ""}>${e}</option>`).join("")}</select></label>
        <label class="f">base ATK<input data-path="characters.${i}.base_atk" type="number" value="${c.base_atk}"></label>
        <label class="f">base HP<input data-path="characters.${i}.base_hp" type="number" value="${c.base_hp}"></label>
        <label class="f">base DEF<input data-path="characters.${i}.base_def" type="number" value="${c.base_def}"></label>
        <label class="f">asc stat<input data-path="characters.${i}.ascension_stat" value="${esc(c.ascension_stat)}" placeholder="e.g. hp%"></label>
        <label class="f">asc value<input data-path="characters.${i}.ascension_value" type="number" step="any" value="${c.ascension_value}"></label>
      </div>`;
    const labels = Object.keys(globalThis.GC.parseKitText(c.kit_text || ""));
    return `
    <div class="char-card" style="--elem:${color}">
      <div class="char-head">
        ${avatarHtml(ce && ce.icon, (c.name || "?")[0] || "?", "avatar")}
        <input class="name" data-path="characters.${i}.name" list="charlist" value="${esc(c.name)}" placeholder="character name">
        <label class="f" style="max-width:70px">Lv<input data-path="characters.${i}.level" type="number" min="1" max="90" value="${c.level || 90}"></label>
        <label class="f" style="max-width:86px">constellation
          <select data-path="characters.${i}.constellation">${[0,1,2,3,4,5,6].map((n) => `<option value="${n}" ${Number(c.constellation) === n ? "selected" : ""}>C${n}</option>`).join("")}</select>
        </label>
        ${ce ? `<span class="meta">${esc(elem)}${ce.base_atk ? " · base ATK " + ce.base_atk : ""}${ce.beta ? " · <b style='color:#ffb86b'>beta</b>" : ""}</span>` : ""}
        <span class="spacer"></span>
        <span class="stat-preview" id="statprev-${i}" title="computed stats (weapon + artifacts + kit buffs)"></span>
        <button class="danger small" data-act="del-char" data-i="${i}">remove</button>
      </div>
      <div class="char-body">
        ${custom}
        <fieldset class="full"><legend>Weapon</legend>
          <div class="row">
            <label class="f iconfield">${(() => { const w = db.weapons[String(c.weapon.name).toLowerCase()]; return w && w.icon ? `<img class="mini-icon" src="${iconUrl(w.icon)}" crossorigin="anonymous" alt="" onerror="this.remove()">` : ""; })()}<input data-path="characters.${i}.weapon.name" list="weaponlist" value="${esc(c.weapon.name)}" placeholder="weapon name"></label>
            <label class="f" style="max-width:90px">refine<input data-path="characters.${i}.weapon.refine" type="number" min="1" max="5" value="${c.weapon.refine}"></label>
          </div>
        </fieldset>
        <fieldset class="full"><legend>Artifacts</legend>
          <div class="row">
            <label class="f iconfield">${(() => { const s = db.sets[String(c.artifacts.set).toLowerCase()]; return s && s.icon ? `<img class="mini-icon" src="${iconUrl(s.icon)}" crossorigin="anonymous" alt="" onerror="this.remove()">` : ""; })()}<input data-path="characters.${i}.artifacts.set" list="setlist" value="${esc(c.artifacts.set)}" placeholder="set name"></label>
            <label class="f" style="flex-direction:row;align-items:center;gap:6px"><input data-path="characters.${i}.artifacts.kqm_standard" type="checkbox" ${c.artifacts.kqm_standard ? "checked" : ""} style="width:auto"> KQM-standard substats</label>
          </div>
          <div class="mains-grid" style="margin-top:8px">${mainsHtml(c, i)}</div>
          <details style="margin-top:8px"><summary style="font-size:12px;color:var(--text-dim)">piece substats (entering any disables KQM-standard auto substats)</summary>
            <div style="margin-top:6px;display:grid;gap:6px">${subsHtml(c, i)}</div>
          </details>
          <details style="margin-top:8px"><summary style="font-size:12px;color:var(--text-dim)">liquid roll allocation (20 rolls total)</summary>
            <div class="liquid-grid" style="margin-top:6px">${liquidHtml(c, i)}</div>
          </details>
        </fieldset>
        <fieldset class="full"><legend>Kit text (paste talent descriptions)</legend>
          <textarea data-path="characters.${i}.kit_text" rows="4" placeholder="1-Hit DMG 53.1%&#10;Charged Attack DMG 135.6%">${esc(c.kit_text)}</textarea>
          <div class="kit-preview" id="kitpreview-${i}">${labels.length ? "parsed: " + labels.map((l) => `<code>${esc(l)}</code>`).join(" ") : "no multipliers parsed yet"}</div>
        </fieldset>
        <fieldset class="full"><legend>Buffs this character provides</legend>${buffsHtml(c, i)}</fieldset>
        <fieldset class="full"><legend>Rotation</legend>
          <div class="row"><label class="f" style="max-width:140px">rotation time (s)<input data-path="characters.${i}.rotation.time" type="number" step="0.5" min="0" value="${c.rotation.time}"></label>
          <button class="ghost small" data-act="add-action" data-i="${i}">+ action</button></div>
          ${c.rotation.actions.map((a, ai) => actionHtml(c, i, a, ai)).join("")}
        </fieldset>
      </div>
    </div>`;
  }

  let statPrevTimer = null;
  function updateStatPreviews() {
    try {
      const db = DB();
      const yaml = F.formStateToYaml(state, db);
      const team = globalThis.GC.loadTeam(yaml, db);
      const res = globalThis.GC.computeAllStats(team, db.sets);
      const statsMap = res[0] || res;
      state.characters.forEach((c, i) => {
        const sp = el("statprev-" + i);
        if (!sp) return;
        const st = statsMap[c.name];
        if (!st) { sp.textContent = ""; return; }
        sp.innerHTML = ["hp", "atk"].map((k) => `${k.toUpperCase()} <b>${Math.round(st[k] || 0)}</b>`).join(" · ")
          + ` · EM <b>${Math.round(st.em || 0)}</b> · ER <b>${pct(st.er || 0)}</b> · CR <b>${pct(st.cr || 0)}</b> · CD <b>${pct(st.cd || 0)}</b>`;
      });
    } catch (e) { /* preview is best-effort */ }
  }

  function render() {
    const db = DB();
    el("gc-team").innerHTML = teamSettingsHtml();
    el("gc-chars").innerHTML = state.characters.map((c, i) => charCardHtml(c, i)).join("");
    const named = (obj) => Object.entries(obj).map(([k, v]) => ({ key: k, label: ((v && v.name) || k) + (v && v.beta ? " (beta)" : "") }));
    el("gc-datalists").innerHTML =
      `<datalist id="charlist">${named(db.characters).map((c) => `<option value="${esc(c.key)}">${esc(c.label)}</option>`).join("")}</datalist>` +
      state.characters.map((c, i) => {
        const ce = db.characters[String(c.name).toLowerCase()];
        const wt = ce && ce.weapon_type;
        const ws = named(db.weapons).filter((w) => !wt || (db.weapons[w.key].weapon_type || "") === wt);
        return `<datalist id="weaponlist-${i}">${ws.map((w) => `<option value="${esc(w.key)}">${esc(w.label)}</option>`).join("")}</datalist>`;
      }).join("") +
      `<datalist id="setlist">${named(db.sets).map((s) => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join("")}</datalist>` +
      datalist("statopts", F.STAT_OPTIONS);
    // example select
    const sel = el("gc-example");
    if (!sel.options.length) {
      Object.keys(globalThis.GC_EXAMPLES || {}).forEach((n) => {
        const o = document.createElement("option"); o.value = o.textContent = n; sel.appendChild(o);
      });
    }
    syncYaml();
  }

  function syncYaml() {
    el("gc-yaml").value = dumpYaml(F.formStateToYaml(state, DB()));
  }

  // ---------- results rendering ----------
  function renderResults(out) {
    const { team, statsMap, enemyMods, result } = out;
    const enemy = team.settings.enemy;
    let h = `<div class="hero-dps"><div class="label">Team DPS</div><div class="value">${num(result.team_dps)}</div>
      <div class="sub">enemy Lv${enemy.level}, RES ${pct(enemy.res.all ?? 0.1)}${(enemyMods.enemy_res_shred || 0) ? ", shred " + pct(enemyMods.enemy_res_shred) : ""}${(enemyMods.enemy_def_shred || 0) ? ", DEF shred " + pct(enemyMods.enemy_def_shred) : ""}</div></div>`;
    result.characters.forEach((c) => {
      const s = statsMap[c.character];
      const charDef = team.characters.find((t) => t.name === c.character);
      const color = F.ELEMENT_COLORS[c.element] || "#5b8def";
      const chips = [
        `ATK <b>${num(s.atk)}</b>`, `HP <b>${num(s.hp)}</b>`, `DEF <b>${num(s.def)}</b>`,
        `CR <b>${pct(s.cr)}</b>`, `CD <b>${pct(s.cd)}</b>`, `EM <b>${num(s.em || 0)}</b>`, `ER <b>${pct(s.er || 0)}</b>`,
      ].map((x) => `<span class="chip">${x}</span>`).join("");
      const dmgChips = Object.entries(s).filter(([k, v]) => k.endsWith("_dmg%") && v > 0)
        .map(([k, v]) => `<span class="chip dmg">${esc(k)} ${pct(v)}</span>`).join("");
      const rows = c.actions.map((a) => {
        const hits = a.hits.map((x) => `<div class="hit-line"><b>${esc(x.label)}</b> ${(x.mult * 100).toFixed(1)}%${x.reaction ? ` <span class="react">[${esc(x.reaction)}]</span>` : ""} → <b>${num(x.total)}</b></div>`).join("");
        return `<tr><td>${esc(a.name)}</td><td>${a.time.toFixed(2)}s</td><td><b>${num(a.damage)}</b></td><td>${hits}</td></tr>`;
      }).join("");
      h += `<details class="result-char" style="--elem:${color}" open>
        <summary>${avatarHtml((DB().characters[String(c.character).toLowerCase()] || {}).icon, c.character[0] || "?", "avatar sm")}<span class="cname">${esc(c.character)}</span>
          <span class="meta">${esc(c.element)} · ${esc(charDef ? charDef.weapon.name : "")} · rotation ${c.rotation_time.toFixed(1)}s · dmg/rot ${num(c.rotation_damage)}</span>
          <span class="dps">${num(c.dps)} DPS</span></summary>
        <div class="result-body"><div class="chips">${chips}</div>${dmgChips ? `<div class="chips">${dmgChips}</div>` : ""}
        <table class="rot"><thead><tr><th>action</th><th>time</th><th>damage</th><th>hits</th></tr></thead><tbody>${rows}</tbody></table></div>
      </details>`;
    });
    el("gc-output").innerHTML = h;
    el("gc-raw").textContent = out.text;
  }

  // ---------- PNG report card ----------
  function buildReportCard(out) {
    const { team, statsMap, result } = out;
    const enemy = team.settings.enemy;
    const card = el("gc-report-card");
    const share = (dps) => (result.team_dps > 0 ? (dps / result.team_dps) * 100 : 0);
    const setsLine = (def) => {
      if (!def || !def.artifacts || !def.artifacts.pieces || !def.artifacts.pieces.length) return "";
      const counts = {};
      def.artifacts.pieces.forEach((p) => { counts[p.set_name] = (counts[p.set_name] || 0) + 1; });
      return Object.entries(counts)
        .map(([sn, n]) => `${esc(sn)} <b>${n}pc</b>`).join(" + ");
    };
    const mainsLine = (def) => {
      if (!def || !def.artifacts || !def.artifacts.pieces) return "";
      const m = {};
      def.artifacts.pieces.forEach((p) => { if (["sands", "goblet", "circlet"].includes(p.slot)) m[p.slot] = p.main_stat; });
      const parts = [["sands", "S"], ["goblet", "G"], ["circlet", "C"]]
        .filter(([slot]) => m[slot])
        .map(([slot, tag]) => `${tag}: <b>${esc(m[slot])}</b>`);
      return parts.join(" · ");
    };
    const rotLine = (def, c) => {
      const acts = (def && def.rotation && def.rotation.length ? def.rotation : c.actions) || [];
      const t = (c.rotation_time || (def && def.rotation_time) || acts.reduce((a, x) => a + (x.time || 0), 0));
      // group consecutive same-name actions: 6x CA 1.4s
      const parts = [];
      acts.forEach((a) => {
        const last = parts[parts.length - 1];
        if (last && last.name === a.name) { last.n++; last.time = a.time; }
        else parts.push({ name: a.name, n: 1, time: a.time });
      });
      const sum = parts.map((p) => (p.n > 1 ? `${p.n}× ${esc(p.name)} ${p.time.toFixed(1)}s` : `${esc(p.name)} ${p.time.toFixed(1)}s`)).join(" → ");
      return `⏱ <b>${t.toFixed(1)}s</b> rotation${sum ? " — " + sum : ""}`;
    };
    const teamRot = result.team_rotation || null;
    const teamRotHtml = teamRot ? `
      <div class="rep-teamrot">
        <div class="rep-teamrot-title">Team rotation — ${teamRot.time.toFixed(1)}s</div>
        ${teamRot.steps.map((st) => `<div class="rep-tstep"><span class="t">${st.start.toFixed(1)}s</span><span class="c" style="color:${F.ELEMENT_COLORS[(team.characters.find((x) => x.name === st.character) || {}).element] || "#9aa4bb"}">${esc(st.character)}</span><span class="a">${esc(st.action)}</span><span class="d">${st.time.toFixed(1)}s</span><span class="g">${num(st.damage)}</span></div>`).join("")}
      </div>` : "";
    const chars = result.characters.map((c) => {
      const s = statsMap[c.character];
      const def = team.characters.find((t) => t.name === c.character);
      const color = F.ELEMENT_COLORS[c.element] || "#5b8def";
      const stats = [
        ["ATK", num(s.atk)], ["HP", num(s.hp)], ["DEF", num(s.def)],
        ["CR", pct(s.cr)], ["CD", pct(s.cd)], ["EM", num(s.em || 0)], ["ER", pct(s.er || 0)],
      ].map(([k, v]) => `${k} <b>${v}</b>`).join("");
      const dmg = Object.entries(s).filter(([k, v]) => k.endsWith("_dmg%") && v > 0 && k === c.element + "_dmg%")
        .map(([, v]) => `${c.element} DMG <b>${pct(v)}</b>`).join("");
      const sets = setsLine(def), mains = mainsLine(def);
      const rot = teamRot ? "" : rotLine(def, c);
      return `<div class="rep-char" style="--elem:${color}">
        <div class="rep-avatar">${(DB().characters[String(c.character).toLowerCase()] || {}).icon ? `<img src="${iconUrl((DB().characters[String(c.character).toLowerCase()] || {}).icon)}" crossorigin="anonymous" alt="" onerror="this.remove()">` : ""}${esc(c.character[0] || "?")}</div>
        <div class="rep-main">
          <div class="rep-name">${esc(c.character)}<span class="cons">C${def ? def.constellation : 0}</span><span class="weap">${esc(def ? def.weapon.name : "")}</span></div>
          <div class="rep-stats">${stats}${dmg ? " · " + dmg : ""}</div>
          ${sets || mains ? `<div class="rep-sets">${[sets, mains].filter(Boolean).join(" &nbsp;·&nbsp; ")}</div>` : ""}
          ${rot ? `<div class="rep-rot">${rot}</div>` : ""}
        </div>
        <div class="rep-right">
          <div class="rep-cdps">${num(c.dps)}</div>
          <div class="rep-share"><div style="width:${share(c.dps).toFixed(1)}%"></div></div>
        </div>
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="rep-head">
        <div class="rep-title">${esc(team.name)}</div>
        <div class="rep-sub">${team.settings.standard.toUpperCase()} standard · enemy Lv${enemy.level} · RES ${pct(enemy.res.all ?? 0.1)} · ${new Date().toISOString().slice(0, 10)}</div>
        <div class="rep-dps"><span class="big">${num(result.team_dps)}</span><span class="lbl">team DPS</span></div>
      </div>
      <div class="rep-body">${chars}</div>
      ${teamRotHtml}
      <div class="rep-foot"><span>genshin_calcs · KQM-standard theorycrafting</span><span>claderino.github.io/genshin_calcs</span></div>`;
    updateStatPreviews();
}

  // ---------- events ----------
  document.addEventListener("input", (e) => {
    const p = e.target.dataset && e.target.dataset.path;
    if (!p) return;
    let v = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    if (e.target.type === "number") {
      v = v === "" ? 0 : Number(v);
      if (!Number.isFinite(v)) v = 0;  // NaN guard
    }
    setPath(p, v);
    if (p.endsWith("kit_text")) {
      const i = Number(p.split(".")[1]);
      const labels = Object.keys(globalThis.GC.parseKitText(state.characters[i].kit_text || ""));
      const pv = el("kitpreview-" + i);
      if (pv) pv.innerHTML = labels.length ? "parsed: " + labels.map((l) => `<code>${esc(l)}</code>`).join(" ") : "no multipliers parsed yet";
    }
    if (p === "enemy.res_all") setPath("enemy.res_all", (Number(e.target.value) || 0) / 100);
    clearTimeout(statPrevTimer); statPrevTimer = setTimeout(updateStatPreviews, 350);
    if (p === "enemy.res_shred") setPath("enemy.res_shred", (Number(e.target.value) || 0) / 100);
    if (p === "enemy.def_shred") setPath("enemy.def_shred", (Number(e.target.value) || 0) / 100);
  });

  // when a character name is picked from the db, autofill element/base stats/kit
  document.addEventListener("change", (e) => {
    const p = e.target.dataset && e.target.dataset.path;
    if (!p) return;
    if (/^team_rotation\.steps\.\d+\.character$/.test(p)) { render(); return; }
    const m = p.match(/^characters\.(\d+)\.name$/);
    if (!m) return;
    const i = Number(m[1]);
    const ce = globalThis.GC_DATA.characters[String(state.characters[i].name).toLowerCase()];
    if (ce) {
      const c = state.characters[i];
      c.element = ce.element || c.element;
      if (ce.base_atk) c.base_atk = ce.base_atk;
      if (ce.base_hp) c.base_hp = ce.base_hp;
      if (ce.base_def) c.base_def = ce.base_def;
      if (ce.ascension && ce.ascension.stat) { c.ascension_stat = ce.ascension.stat; c.ascension_value = ce.ascension.value; }
      if (!c.kit_text && ce.kit_text) c.kit_text = ce.kit_text;
      render();
    }
  });

  let pendingPort = null;

  // node dragging (delegated so it survives re-renders)
  document.addEventListener("mousedown", (e) => {
    const head = e.target.closest && e.target.closest(".rot-node-head");
    if (!head || e.target.closest("select,button,input")) return;
    const nodeEl = head.closest(".rot-node");
    const id = nodeEl.dataset.id;
    const st = state.team_rotation.steps.find((x) => x.id === id);
    if (!st) return;
    e.preventDefault();
    const rect = el("gc-rot-canvas").getBoundingClientRect();
    const ox = e.clientX - rect.left - st.x, oy = e.clientY - rect.top - st.y;
    const move = (ev) => {
      st.x = Math.max(0, Math.round(ev.clientX - rect.left - ox));
      st.y = Math.max(0, Math.round(ev.clientY - rect.top - oy));
      nodeEl.style.left = st.x + "px"; nodeEl.style.top = st.y + "px";
      const svg = document.querySelector("#gc-rot-canvas .rot-edges");
      if (svg) svg.outerHTML = rotEdgesHtml();
    };
    const up = () => { document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up); };
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  });

  document.addEventListener("click", (e) => {
    const act = e.target.dataset && e.target.dataset.act;
    if (!act) return;
    const i = Number(e.target.dataset.i), j = Number(e.target.dataset.j), a = Number(e.target.dataset.a);
    if (act === "add-char") { state.characters.push(F.defaultCharForm("")); render(); }
    if (act === "del-char") { state.characters.splice(i, 1); render(); }
    if (act === "add-buff") { state.characters[i].buffs.push({ stat: "", value: 0, scope: "self", target: "", uptime: 1, note: "" }); render(); }
    if (act === "del-buff") { state.characters[i].buffs.splice(j, 1); render(); }
    if (act === "add-action") { state.characters[i].rotation.actions.push({ name: "action", time: 1, hits: [] }); render(); }
    if (act === "del-action") { state.characters[i].rotation.actions.splice(a, 1); render(); }
    if (act === "add-hit") { state.characters[i].rotation.actions[a].hits.push({ kit: "", label: "", mult: 1, element: "physical", scaling: "atk", dmg_type: "other", reaction: "", reaction_uptime: 1 }); render(); }
    if (act === "del-hit") { state.characters[i].rotation.actions[a].hits.splice(j, 1); render(); }
    if (act === "add-tstep") {
      const n = state.team_rotation.steps.length;
      const st = { character: state.characters[0] ? state.characters[0].name : "", action: "", time: 0 };
      F.ensureNodeMeta(st, n);
      st.x = 16 + (n * 216) % 840; st.y = 24 + Math.floor((n * 216) / 840) * 150;
      state.team_rotation.steps.push(st);
      // auto-chain to the previous node so flow is obvious
      if (n > 0) state.team_rotation.steps[n - 1].next = st.id;
      render();
    }
    if (act === "del-tstep") {
      const removed = state.team_rotation.steps.splice(i, 1)[0];
      state.team_rotation.steps.forEach((st) => { if (st.next === removed.id) st.next = null; });
      render();
    }
    if (act === "port-out") {
      if (pendingPort === i) { pendingPort = null; }
      else { pendingPort = i; }
      document.querySelectorAll(".rot-node").forEach((n) => n.classList.toggle("linking", false));
      if (pendingPort != null) {
        const eln = document.querySelector(`.rot-node[data-id="${state.team_rotation.steps[i].id}"]`);
        if (eln) eln.classList.add("linking");
      }
    }
    if (act === "port-in") {
      if (pendingPort != null && pendingPort !== i) {
        const from = state.team_rotation.steps[pendingPort], to = state.team_rotation.steps[i];
        state.team_rotation.steps.forEach((st) => { if (st !== from && st.next === to.id) st.next = null; }); // one predecessor
        from.next = to.id;
        pendingPort = null;
        render();
      } else { pendingPort = null; document.querySelectorAll(".rot-node.linking").forEach((n) => n.classList.remove("linking")); }
    }
    if (act === "hold-step") {
      const st = state.team_rotation.steps[i];
      const ch = state.characters.find((c) => c.name === st.character);
      const acts = ch ? ch.rotation.actions.map((a) => a.name) : [];
      if (st.action && st.action.startsWith("h") && acts.includes(st.action.slice(1))) st.action = st.action.slice(1);
      else if (acts.includes("h" + st.action)) st.action = "h" + st.action;
      render();
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    const names = Object.keys(globalThis.GC_EXAMPLES || {});
    if (names.includes("hutao_vape")) {
      state = F.yamlToFormState(globalThis.GC_EXAMPLES.hutao_vape.obj, DB());
    }
    render();

    el("gc-example").addEventListener("change", (e) => {
      const ex = globalThis.GC_EXAMPLES[e.target.value];
      if (ex) { state = F.yamlToFormState(ex.obj, DB()); render(); }
    });
    el("gc-file").addEventListener("change", (e) => {
      const f = e.target.files[0]; if (!f) return;
      const r = new FileReader();
      r.onload = () => { el("gc-yaml").value = String(r.result); loadYamlIntoForm(); };
      r.readAsText(f);
    });
    el("gc-share").addEventListener("click", () => {
      const yaml = dumpYaml(F.formStateToYaml(state, DB()));
      const url = location.origin + location.pathname + "#y=" + encodeURIComponent(btoa(unescape(encodeURIComponent(yaml))));
      navigator.clipboard.writeText(url).then(() => { el("gc-share").textContent = "copied!"; setTimeout(() => el("gc-share").textContent = "share link", 1500); });
    });
    if (location.hash.startsWith("#y=")) {
      try { el("gc-yaml").value = decodeURIComponent(escape(atob(decodeURIComponent(location.hash.slice(3))))); loadYamlIntoForm(); } catch (e) {}
    }
    el("gc-load-yaml").addEventListener("click", loadYamlIntoForm);
    el("gc-import-good").addEventListener("click", () => {
      try {
        const partial = F.importGood(el("gc-good").value, DB());
        state.name = partial.name;
        state.characters = partial.characters;
        render();
        el("gc-yaml").value = dumpYaml(F.formStateToYaml(state, DB()));
      } catch (err) {
        el("gc-output").innerHTML = `<p class="gc-error">Import error: ${esc(err.message || String(err))}</p>`;
      }
    });
    el("gc-sync-yaml").addEventListener("click", syncYaml);
    el("gc-calc").addEventListener("click", () => {
      el("gc-output").innerHTML = ""; el("gc-raw").textContent = "";
      try {
        let yaml;
        const ta = el("gc-yaml").value.trim();
        if (ta && globalThis.jsYaml) { yaml = globalThis.jsYaml.load(ta); }  // pasted YAML wins
        else { yaml = F.formStateToYaml(state, DB()); el("gc-yaml").value = dumpYaml(yaml); }
        const out = globalThis.GC.run(yaml);
        renderResults(out);
        buildReportCard(out);
      } catch (err) {
        el("gc-output").innerHTML = `<p class="gc-error">Error: ${esc(err.message || String(err))}</p>`;
      }
    });
    el("gc-png").addEventListener("click", async () => {
      const card = el("gc-report-card");
      if (!card.innerHTML) { el("gc-calc").click(); }
      if (!card.innerHTML) return;
      try {
        if (!globalThis.html2canvas) {
          await new Promise((res, rej) => {
            const sc = document.createElement("script");
            sc.src = "https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js";
            sc.onload = res; sc.onerror = () => rej(new Error("html2canvas CDN unreachable"));
            document.head.appendChild(sc);
          });
        }
        const canvas = await globalThis.html2canvas(card, { scale: 2, backgroundColor: "#14171f", useCORS: true });
        const a = document.createElement("a");
        a.download = `${(state.name || "team").replace(/[^\w-]+/g, "_")}_report.png`;
        a.href = canvas.toDataURL("image/png");
        a.click();
      } catch (err) {
        el("gc-output").innerHTML = `<p class="gc-error">PNG export failed: ${esc(err.message || String(err))} (is the html2canvas CDN reachable?)</p>`;
      }
    });
  });

  function loadYamlIntoForm() {
    try {
      if (!globalThis.jsYaml) throw new Error("js-yaml library failed to load (assets/js/vendor/js-yaml.min.js)");
      const obj = globalThis.jsYaml.load(el("gc-yaml").value);
      state = F.yamlToFormState(obj, DB());
      render();
    } catch (err) {
      el("gc-output").innerHTML = `<p class="gc-error">YAML error: ${esc(err.message || String(err))}</p>`;
    }
  }
})();
