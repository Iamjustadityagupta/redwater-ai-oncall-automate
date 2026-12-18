// Render the actual React review component against a historical, unpublishable run.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const ts = require("typescript");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
function load(module, file) {
  const source = fs.readFileSync(file, "utf8");
  const js = ts.transpileModule(source, {compilerOptions: {
    jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2021
  }}).outputText;
  module._compile(js, file);
}
require.extensions[".ts"] = load;
require.extensions[".tsx"] = load;
const Panel = require("./approvals/panel.tsx").default;
const directory = path.join(__dirname, "../../demo/verified-runs");
let checked = 0;
for (const id of fs.readdirSync(directory)) {
  const incident = JSON.parse(fs.readFileSync(path.join(directory, id, "incident.json"), "utf8"));
  const html = renderToStaticMarkup(React.createElement(Panel, {incident, repo: "test/app", canAct:true}));
  assert.ok(html.includes("HTTP replay") && html.includes("Reference") && html.includes("Unsigned or unverified"));
  assert.ok(html.includes(incident.canary.candidate.p95_latency_ms.toFixed(2)+" ms"));
  assert.match(html, /<button[^>]*disabled=""[^>]*>Approve &amp; Open Draft PR/);
  assert.match(html, /<button[^>]*disabled=""[^>]*>Generate Draft PR Plan/);
  assert.ok(html.includes("app.py"));
  checked++;
}
assert.equal(checked, 7);
console.log("Rendered 7 review screens. Historical publication and planning controls stayed disabled.");
