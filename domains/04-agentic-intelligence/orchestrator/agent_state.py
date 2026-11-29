from dataclasses import dataclass, field
@dataclass
class AgentState:
    incident_id: str
    results: dict = field(default_factory=dict)
