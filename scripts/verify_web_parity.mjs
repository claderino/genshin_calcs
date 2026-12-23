// Parity check: run the JS web engine (docs/assets/js) on the bundled examples
// and compare team DPS against the Python CLI output.
// Usage: node scripts/verify_web_parity.mjs
import { readFileSync } from "fs";
import { execFileSync } from "child_process";

eval(readFileSync("docs/assets/js/data.js", "utf8"));
eval(readFileSync("docs/assets/js/engine.js", "utf8"));

const GC = globalThis.GC;
let failed = 0;
for (const [name, ex] of Object.entries(globalThis.GC_EXAMPLES)) {
  const js = GC.run(ex.obj);
  const pyOut = execFileSync("python", ["-m", "genshin_calcs", "calc", `examples/${name}.yaml`, "--json"], { encoding: "utf8" });
  const py = JSON.parse(pyOut);
  const diff = Math.abs(js.result.team_dps - py.team_dps);
  const ok = diff < 1e-6;
  if (!ok) failed++;
  console.log(`${ok ? "OK  " : "FAIL"} ${name}: web=${js.result.team_dps.toFixed(6)} python=${py.team_dps.toFixed(6)}`);
}
process.exit(failed ? 1 : 0);
