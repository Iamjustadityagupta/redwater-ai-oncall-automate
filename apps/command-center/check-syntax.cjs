// Parse in memory with the installed TypeScript compiler. No project configuration,
// module resolution, imports, emitted JavaScript or execution of submitted code.
const ts = require("typescript");
const fs = require("node:fs");
const inputs = JSON.parse(fs.readFileSync(0, "utf8"));
const result = {checked: 0, skipped: 0, total: 0, findings: []};
for (const [index, [extension, text]] of inputs.entries()) {
  try {
    const source = ts.createSourceFile("input" + extension, text, ts.ScriptTarget.Latest, false);
    result.checked++;
    result.total += source.parseDiagnostics.length;
    for (const diagnostic of source.parseDiagnostics) {
      if (result.findings.length >= 100) break;
      const {line,character} = source.getLineAndCharacterOfPosition(diagnostic.start ?? 0);
      result.findings.push({index, line:line+1, column:character+1, rule:"TS"+diagnostic.code});
    }
  } catch {
    result.skipped++;
  }
}
process.stdout.write(JSON.stringify(result));
