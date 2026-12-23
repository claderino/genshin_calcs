---
layout: default
title: Calculator
---
<link rel="icon" type="image/svg+xml" href="favicon.svg">

# Calculator

Fill in the form (or paste/load a team YAML below) and hit **Calculate DPS**. Everything runs in your browser — the same engine as the CLI, using KQM-standard stats by default.

<div class="calc-layout">
  <div>
    <div id="gc-team"></div>
    <div id="gc-chars"></div>
    <div id="gc-datalists"></div>
    <details class="yaml-box panel">
      <summary>Advanced: raw team YAML (two-way synced with the form)</summary>
      <div class="calc-actions" style="margin-top:10px">
        <button class="ghost small" id="gc-load-yaml">Load YAML into form</button>
        <button class="ghost small" id="gc-sync-yaml">Update YAML from form</button>
      </div>
      <textarea id="gc-yaml" spellcheck="false"></textarea>
    </details>
    <details class="yaml-box panel" style="margin-top:10px">
      <summary>Import from GOOD JSON (akasha / celestia.cv / enka export paste)</summary>
      <div class="calc-actions" style="margin-top:10px">
        <button class="ghost small" id="gc-import-good">Import JSON into form</button>
      </div>
      <textarea id="gc-good" spellcheck="false" placeholder='{"format":"GOOD","characters":[...]}' style="min-height:90px"></textarea>
    </details>
  </div>
  <div>
    <div class="panel">
      <div class="calc-actions">
        <button id="gc-calc">Calculate DPS</button>
        <button class="ghost" id="gc-png">Download report PNG</button>
      </div>
      <div id="gc-output"></div>
      <details><summary style="cursor:pointer;color:var(--text-dim);font-size:13px;margin-top:10px">Raw text report (same as the CLI prints)</summary>
        <pre id="gc-raw"></pre></details>
    </div>
  </div>
</div>

<script defer src="assets/js/vendor/js-yaml.min.js"></script>
<div id="gc-report-card"></div>

<script defer src="assets/js/data.js"></script>
<script defer src="assets/js/engine.js"></script>
<script defer src="assets/js/form.js"></script>
<script defer src="assets/js/app.js"></script>
