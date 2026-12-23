---
layout: default
title: Calculator
---

[Home](index.md) · **[Calculator](calculator.md)** · [Usage](usage.md) · [Damage model](model.md) · [Example](examples.md) · [GitHub](https://github.com/claderino/genshin_calcs)

# Web calculator

Everything runs **in your browser** (the same engine as the CLI, ported to JS) — no install, no server. Paste a team YAML (same format as `examples/`), pick a bundled example, or load a local `.yaml` file, then hit **Calculate**.

<div class="gc-controls">
  <label>Example: <select id="gc-example"></select></label>
  <label>or load file: <input type="file" id="gc-file" accept=".yaml,.yml,.txt"></label>
  <button id="gc-calc">Calculate DPS</button>
</div>

<textarea id="gc-yaml" rows="24" spellcheck="false"></textarea>

<div id="gc-output"></div>

<details id="gc-rawdetails"><summary>Raw text report (same as the CLI prints)</summary><pre id="gc-raw"></pre></details>

<style>
  .gc-controls { display: flex; flex-wrap: wrap; gap: 1em; align-items: center; margin: 1em 0; }
  #gc-yaml { width: 100%; font-family: monospace; font-size: 12px; box-sizing: border-box; }
  #gc-calc { font-size: 16px; padding: 6px 18px; cursor: pointer; }
  .gc-teamdps { font-size: 24px; margin: 1em 0 0.2em; }
  .gc-enemy, .gc-dim { color: #666; font-size: 13px; }
  .gc-char { margin: 0.8em 0; }
  .gc-charname { font-weight: bold; font-size: 16px; }
  .gc-badge { background: #ddd; border-radius: 4px; padding: 1px 6px; font-size: 12px; }
  .gc-stats { font-size: 13px; margin: 0.3em 0; }
  .gc-table { border-collapse: collapse; margin: 0.5em 0 1em; font-size: 13px; }
  .gc-table th, .gc-table td { border: 1px solid #ccc; padding: 4px 8px; text-align: left; vertical-align: top; }
  .gc-error { color: #b00; font-weight: bold; }
  #gc-raw { background: #f6f8fa; padding: 1em; overflow-x: auto; font-size: 12px; }
</style>

<script src="https://cdn.jsdelivr.net/npm/js-yaml@4/dist/js-yaml.min.js"></script>
<script src="assets/js/data.js"></script>
<script src="assets/js/engine.js"></script>
<script src="assets/js/app.js"></script>
