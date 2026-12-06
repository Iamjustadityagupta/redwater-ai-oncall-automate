"""Optional read-only MCP host bridge. Install SDK explicitly; no remote actions."""
import json
import re
from pathlib import Path
from oncall.hackdays import ROOT

def incident_summary(run_id):
    """Return the ID and status of a local AEGIS incident."""
    if not re.fullmatch(r'[a-f0-9]{12}',run_id): raise ValueError('Invalid run ID')
    path=ROOT/'runs'/run_id/'incident.json'
    if not path.is_file() or not path.resolve().is_relative_to(ROOT/'runs'): raise ValueError('Not found')
    with path.open('rb') as f: raw=f.read(2_000_001)
    if len(raw)>2_000_000: raise ValueError('Report too large')
    data=json.loads(raw)
    return {'incident_id':run_id,'status':data.get('status') if data.get('status') in ('RESOLVED','ESCALATED','ROLLED_BACK','INCONCLUSIVE') else 'IN_PROGRESS_OR_UNKNOWN','authority':'READ_ONLY'}

def main():
    from mcp.server.mcpserver import MCPServer as FastMCP
    mcp=FastMCP('Aegis read-only')
    mcp.tool()(incident_summary)
    mcp.run(transport='stdio')

if __name__=='__main__': main()
