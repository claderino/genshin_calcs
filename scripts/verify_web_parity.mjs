// Parity check for the web build:
//  1. JS engine (docs/assets/js/engine.js) vs Python CLI on every bundled example
//  2. Form round-trip: YAML -> form state -> YAML -> JS engine must give the same team DPS
// Usage: node scripts/verify_web_parity.mjs
import { readFileSync } from "fs";
import { execFileSync } from "child_process";

eval(readFileSync("docs/assets/js/data.js", "utf8"));
eval(readFileSync("docs/assets/js/engine.js", "utf8"));
eval(readFileSync("docs/assets/js/form.js", "utf8"));

const GC = globalThis.GC;
const F = globalThis.GC_FORM;
const DB = globalThis.GC_DATA;
let failed = 0;

for (const [name, ex] of Object.entries(globalThis.GC_EXAMPLES)) {
  const direct = GC.run(ex.obj);
  const py = JSON.parse(execFileSync("python", ["-m", "genshin_calcs", "calc", `examples/${name}.yaml`, "--json"], { encoding: "utf8" }));
  const ok1 = Math.abs(direct.result.team_dps - py.team_dps) < 1e-6;
  if (!ok1) failed++;
  console.log(`${ok1 ? "OK  " : "FAIL"} engine   ${name}: web=${direct.result.team_dps.toFixed(6)} python=${py.team_dps.toFixed(6)}`);

  // form round-trip
  const st = F.yamlToFormState(ex.obj, DB);
  const y2 = F.formStateToYaml(st, DB);
  const rt = GC.run(y2);
  const ok2 = Math.abs(rt.result.team_dps - direct.result.team_dps) < 1e-6;
  if (!ok2) failed++;
  console.log(`${ok2 ? "OK  " : "FAIL"} form-rt  ${name}: roundtrip=${rt.result.team_dps.toFixed(6)} direct=${direct.result.team_dps.toFixed(6)}`);
}
process.exit(failed ? 1 : 0);
