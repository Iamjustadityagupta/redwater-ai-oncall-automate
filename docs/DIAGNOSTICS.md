# Crash Diagnostics and repository review

## First run

[Start AEGIS](../README.md#start-here). Wait for Live API. Go to Crash Diagnostics → Try four samples → Analyze reports. Expect four synthetic reports, six matching lines and five platform/signal groups. Several matches may refer to the same incident. Switch to Use my reports before selecting your own data.

## What to provide

| Platform | Input from your own app | Checks and limits |
| --- | --- | --- |
| Windows | Text .wer or copied application error | APPCRASH, .NET exceptions, native crash codes, memory and timeout signals. No binary dump parsing. |
| macOS | Symbolicated .crash or text .ips | Apple exception markers, timeouts and Swift runtime failures. No symbol download. |
| Android | Exported .logcat, .txt or .log | ANR, Java/Kotlin exception patterns and nearby file/line references. |
| iPhone or iPad | Text .ips or .crash | Apple exception, watchdog and memory-pressure markers. Numeric-only codes and unsymbolicated frames may need manual interpretation. |

Analyze exported text on the computer running AEGIS. This dashboard does not inspect a connected phone, operating system, private app storage or firmware. It does not test for spyware. Auto-detection uses text markers. Choose a platform manually if detection is ambiguous. Supply reports from one build at a time. Review them for personal information first.

Up to 20 reports, 2 MiB per report and 4 MiB total. UTF-8 or BOM-marked UTF-16 in the browser. The local API accepts text as JSON. Each report is checked up to 50,000 lines and 16,384 characters per line. The first matching category wins per line. Up to four example locations are shown per group. JSON exports include report filenames and source references. Review these before sharing.

## Connect a failure to code

Select the files inside samples/diagnostics, compress them into a ZIP and upload it in Repository Scan. The Android example should point to Checkout.kt line 3. A source match requires one matching basename and a line in range. Confirm the build and actual call path manually. Code in uploads is never run.

Repository Scan uses the existing ZIP limits, including 5 MiB compressed, 256 KiB per source and 1,000 supported files. Use UTF-8 inside ZIPs. Crash matching covers up to 20 text logs totaling 4 MiB and ignores ordinary .json files in ZIPs. Use Crash Diagnostics for a standalone JSON crash report. Python checks use selected [Pyflakes](https://github.com/PyCQA/pyflakes) messages in addition to the existing AST checks. The bundled TypeScript compiler parses JS, JSX, TS and TSX in memory. This step does not resolve imports, type-check the entire uploaded application or run build scripts. Swift, Kotlin and Dart are indexed for frame matching. They do not receive compiler checks.

## Local model and API

Settings → Check Providers verifies whether the configured local model appears in the server inventory. MODEL LISTED alone does not prove inference. Crash Diagnostics → Ask Ollama sends up to twelve short summaries to the configured local model via the existing evidence validation gateway. No raw crash lines or filenames go into this specific model request. The model can suggest a next test, but does not edit or deploy code. Other panels have their own data sharing controls.

The existing authenticated API now accepts POST /v1/diagnostics with a platform and a files array of name/text objects. GET /v1/ai/local-inventory checks local model servers. POST /v1/repository-scan adds quality, web_syntax and, where applicable, crashes to the existing report. Use the local dashboard to avoid handling credentials manually.

## Verification

Tested on Linux with a production Next.js build, Chromium, synthetic device reports and a simulated Ollama response. No live phone access or actual Qwen inference was used in these checks. The suite exercises duplicate source names, out-of-budget uploads, authentication, grouping, Windows text decoding in the browser, JS syntax errors, undefined Python names and fallback behavior. A generic pattern match is a lead for review. A clean result cannot guarantee the absence of bugs.
