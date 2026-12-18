# AEGIS OMEGA | 90-second walkthrough

## 0–15 seconds

Open the incident explorer. Expand checkout and its source diff.

“Ten of twenty checkout requests failed because an optional quantity was missing. AEGIS derived a one-line repair from the broken source and replayed the same inputs.”

## 15–35 seconds

Open the separate Qwen run export. Show the broken expression, candidate and metrics.

“The next handler undercounts boxes for a partial load. The deterministic rule had no match. Local Qwen produced one expression. The interpreter ran it against four contract cases, three separate replay cases and thirty shadow probes.”

## 35–50 seconds

Open the fault-injection dashboard and show its source-module table.

“We injected one optional-field bug into each of five open-source modules. The same rule restored every module AST and matched the original lookup on 35 held-out inputs. This measures one bug family.”

## 50–70 seconds

Point out the blocked patch, then the latency rollback.

“One candidate never passed its contract. Another passed replay, then got slower under injected delay. The controller restored the reference and checked ten responses.”

## 70–90 seconds

Open Approvals in a fresh local operator session. Stop at the preview.

“The reviewer sees the exact diff, replay, reference, candidate latency and authentication status. Publishing also requires bound Keploy evidence, a one-use review session, explicit approval and a fresh remote baseline check. The demo leaves GitHub untouched.”
