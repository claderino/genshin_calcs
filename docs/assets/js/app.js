/* Calculator page UI wiring for genshin_calcs (uses globalThis.GC, GC_DATA, GC_EXAMPLES, jsYaml). */
(function () {
  "use strict";

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  const pct = (x) => (x * 100).toFixed(1) + "%";
  const num = (x) => Math.round(x).toLocaleString("en-US");

  function renderHtml(out) {
    const { team, statsMap, enemyMods, result } = out;
    const enemy = team.settings.enemy;
    let h = "";
    h += `<div class="gc-teamdps">TEAM DPS: <strong>${num(result.team_dps)}</strong></div>`;
    h += `<p class="gc-enemy">Enemy: level ${enemy.level}, res ${esc(JSON.stringify(enemy.res))}, ` +
      `res shred ${pct((enemyMods.enemy_res_shred || 0) + enemy.res_shred)}, ` +
      `def shred ${pct((enemyMods.enemy_def_shred || 0) + enemy.def_shred)}</p>`;
    result.characters.forEach((c) => {
      const s = statsMap[c.character];
      h += `<details class="gc-char" open><summary><span class="gc-charname">${esc(c.character)}</span> ` +
        `<span class="gc-badge">${esc(c.element)}</span> ` +
        `<strong>${num(c.dps)}</strong> DPS <span class="gc-dim">(rotation ${c.rotation_time.toFixed(1)}s, dmg/rot ${num(c.rotation_damage)})</span></summary>`;
      h += `<p class="gc-stats">${esc(c.character)} w/ ${esc(team.characters.find((t) => t.name === c.character).weapon.name)} — ` +
        `ATK <strong>${num(s.atk)}</strong> (base ${num(s.base_atk)}) | HP ${num(s.hp)} | DEF ${num(s.def)} | ` +
        `CR ${pct(s.cr)} | CD ${pct(s.cd)} | EM ${num(s.em || 0)} | ER ${pct(s.er || 0)}</p>`;
      const dmg = Object.entries(s).filter(([k, v]) => k.endsWith("_dmg%") && v > 0).map(([k, v]) => `${esc(k)}=${pct(v)}`);
      if (dmg.length) h += `<p class="gc-stats gc-dim">DMG bonuses: ${dmg.join(", ")}</p>`;
      h += `<table class="gc-table"><thead><tr><th>action</th><th>time</th><th>damage</th><th>hits</th></tr></thead><tbody>`;
      c.actions.forEach((a) => {
        const hits = a.hits.map((x) => `${esc(x.label)} ${(x.mult * 100).toFixed(1)}%${x.reaction ? " [" + esc(x.reaction) + "]" : ""} → ${num(x.total)}`).join("<br>");
        h += `<tr><td>${esc(a.name)}</td><td>${a.time.toFixed(2)}s</td><td>${num(a.damage)}</td><td>${hits}</td></tr>`;
      });
      h += "</tbody></table></details>";
    });
    return h;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const ta = document.getElementById("gc-yaml");
    const sel = document.getElementById("gc-example");
    const file = document.getElementById("gc-file");
    const btn = document.getElementById("gc-calc");
    const out = document.getElementById("gc-output");
    const rawOut = document.getElementById("gc-raw");

    const names = Object.keys(globalThis.GC_EXAMPLES || {});
    names.forEach((n) => {
      const o = document.createElement("option");
      o.value = o.textContent = n;
      sel.appendChild(o);
    });
    const loadExample = () => { ta.value = (globalThis.GC_EXAMPLES[sel.value] || {}).yaml || ""; };
    if (names.length) { sel.value = names.includes("hutao_vape") ? "hutao_vape" : names[0]; loadExample(); }
    sel.addEventListener("change", loadExample);
    file.addEventListener("change", () => {
      const f = file.files[0];
      if (!f) return;
      const r = new FileReader();
      r.onload = () => { ta.value = String(r.result); };
      r.readAsText(f);
    });

    btn.addEventListener("click", () => {
      out.innerHTML = ""; rawOut.textContent = "";
      try {
        const raw = globalThis.jsYaml.load(ta.value);
        const res = globalThis.GC.run(raw);
        out.innerHTML = renderHtml(res);
        rawOut.textContent = res.text;
      } catch (e) {
        out.innerHTML = `<p class="gc-error">Error: ${esc(e.message || String(e))}</p>`;
      }
    });
  });
})();
