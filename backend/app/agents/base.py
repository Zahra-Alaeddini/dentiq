"""
Core multi-agent contract.

Every medical specialty (dental today; ophthalmology, cardiology, ... later)
is implemented as a class inheriting from SpecialistAgent. The rest of the
platform (API routes, task queue, DB, frontend shell) never needs to know
the specifics of a given specialty — it only talks to this interface.

Adding a new specialist = add a new package under app/agents/<specialty>/
implementing this class + register it in app/agents/registry.py.
No changes to core API, DB schema, or frontend shell are required.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

Language = Literal["fa", "en", "ar"]
InputType = Literal["text", "image", "audio"]


@dataclass
class AgentInput:
    """Normalized input handed to any specialist agent."""
    language: Language
    text: str | None = None
    image_path: str | None = None   # local/temp path to a downloaded image
    image_data_url: str | None = None  # optional base64 data URL from client
    audio_transcript: str | None = None  # already transcribed by STT service
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    """Normalized structured result every specialist agent must return."""
    condition_probable: str
    stage_estimate: str
    urgency: Literal["routine", "soon", "urgent_24h", "emergency"]
    confidence: float
    recommended_action: str
    differential: list[str]
    disclaimer: str
    response_language: Language
    raw: dict[str, Any]  # full raw JSON, kept for audit/debugging


class SpecialistAgent(ABC):
    """Common interface every medical specialist agent must implement."""

    specialty_key: str
    supported_inputs: list[InputType] = ["text"]

    @abstractmethod
    async def analyze(self, agent_input: AgentInput) -> AgentResult:
        """Run the full reasoning pipeline and return a structured result."""
        raise NotImplementedError

    @abstractmethod
    def get_system_prompt(self, language: Language) -> str:
        """Return the specialty's system prompt localized to `language`."""
        raise NotImplementedError

    def supports(self, input_type: InputType) -> bool:
        return input_type in self.supported_inputs
