from dataclasses import asdict, dataclass
from typing import Literal, Optional


@dataclass
class TraceStep:
    step: Literal["Reason", "Act", "Observe"]
    title: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class AgentResponse:
    output: str
    trace: list[TraceStep]
    history: list[dict]
    copy_url: Optional[str] = None
    orchestration: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "output": self.output,
            "trace": [step.to_dict() for step in self.trace],
            "history": self.history,
            "copy_url": self.copy_url,
            "orchestration": self.orchestration,
        }
