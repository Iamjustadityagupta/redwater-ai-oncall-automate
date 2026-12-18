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


// A live proof must be shown separately from a legacy or stale result.
const Proof = require("./recovery-proof/panel.tsx").default;
const renderProof = (incident,proofCheck) => renderToStaticMarkup(
  React.createElement(Proof, {incident,proofCheck,canVerify:true})
);
const signed = {id:"checkout", proof_integrity:{valid:true, authenticated:true}};
assert.match(renderProof(signed, null), /HMAC-SHA256 verified/);
assert.match(renderProof({id:"history",proof_integrity:{valid:true}},null), /without an authenticated signature/);
assert.match(renderProof(null,null), /Manifest verification pending/);
const failed = {incidentId:signed.id, integrity:{valid:false,authenticated:false}};
assert.match(renderProof(signed,failed), /Manifest verification failed/);
assert.doesNotMatch(renderProof(signed,failed), /HMAC-SHA256 verified/);
assert.match(renderProof(signed,{...failed, incidentId:"different"}), /HMAC-SHA256 verified/);
console.log("Recovery Proof distinguishes authenticated, historical, pending, failed and unrelated checks.");
