import html
import json

STYLE = """body{font-family:system-ui,sans-serif;background:linear-gradient(135deg,#090F24,#101A38,#10243A);background-attachment:fixed;color:#FFFFFF;max-width:1100px;margin:auto;padding:40px}
h1{font-size:36px}h2{color:#A5A0FF}a{color:#22D3EE}section{background:#17223B;border:1px solid #2D3B59;padding:24px;border-radius:12px;margin:20px 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0B1429;padding:18px;border-radius:8px}p,li{line-height:1.65}.muted{color:#A8B6D0}
.badge{display:inline-block;background:#4F46E5;color:#FFFFFF;padding:8px 14px;border-radius:30px}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:12px;border-bottom:1px solid #2D3B59}
summary{cursor:pointer;font-weight:600;padding:8px 0}.stats{display:flex;gap:12px;flex-wrap:wrap}.stat{background:#17223B;border:1px solid #2D3B59;padding:18px 24px;border-radius:12px}.stat strong{display:block;font-size:26px}small{color:#A8B6D0}
@media(max-width:600px){body{padding:18px}h1{font-size:28px}}@media print{body{background:white}section,.stat{break-inside:avoid}}
"""


def render(incident, target):
    escape = html.escape
    sections = "".join(f"<details><summary>{escape(key.replace('_', ' ').title())}</summary><pre>{escape(json.dumps(value, indent=2))}</pre></details>"
                       for key, value in incident.items() if key not in {"id", "status"})
    recovery = incident.get('recovery', {})
    stats = (f"<div class='stats'><div class='stat'><strong>{escape(incident['status'].replace('_', ' ').title())}</strong><small>Incident status</small></div>"
             f"<div class='stat'><strong>{recovery.get('correct_responses', 0)} / {recovery.get('requests', 0)}</strong><small>Correct recovery requests</small></div>"
             f"<div class='stat'><strong>{incident.get('elapsed_seconds', 0)}s</strong><small>Demo duration</small></div></div>")
    timeline = ''.join(f"<li><b>{escape(item['stage'].replace('_', ' ').title())}.</b> {escape(item['detail'])}</li>" for item in incident.get('timeline', []))
    target.write_text("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
                      f"<title>Incident {escape(incident['id'])}</title><style>{STYLE}</style>"
                      f"<h1>On-call incident report</h1><span class='badge'>{escape(incident['status'])}</span>"
                      "<p class='muted'>Controlled local demonstration · actual HTTP requests and generated service logs</p>"
                      + stats + "<section><h2>What happened</h2><ol>" + timeline + "</ol></section>"
                      + "<section><h2>About this run</h2><p>" + escape(incident.get('mode', 'Controlled demo'))
                      + ". The test service stops when the demo finishes. The report stays available.</p></section>"
                      + "<section><h2>Technical details</h2><p>Open a section below to inspect the evidence and test results.</p>" + sections + "</section></html>", encoding="utf-8")
