"""Application-wide exception hierarchy.

Distinct exception types let API handlers and callers respond with correct
HTTP status codes and let the agent loop distinguish recoverable errors
(retry) from terminal ones (abort investigation).
"""


class ArgusError(Exception):
    """Base class for all Argus application errors."""


class AgentError(ArgusError):
    """Base class for errors raised inside the agent subsystem."""


class GuardrailViolation(AgentError):
    """Raised when an agent loop exceeds a configured safety budget.

    This is a *terminal* error for an investigation step but is caught and
    surfaced as a structured, partial result — it must never crash the
    orchestrator process.
    """

    def __init__(self, reason: str, budget_name: str, limit: float, observed: float):
        self.reason = reason
        self.budget_name = budget_name
        self.limit = limit
        self.observed = observed
        super().__init__(f"Guardrail violated [{budget_name}]: {reason} (limit={limit}, observed={observed})")


class ToolExecutionError(AgentError):
    """Raised when a tool call fails. Recoverable — the agent should be told and may retry."""

    def __init__(self, tool_name: str, message: str):
        self.tool_name = tool_name
        super().__init__(f"Tool '{tool_name}' failed: {message}")


class LLMProviderError(AgentError):
    """Raised when the underlying LLM API call fails after retries are exhausted."""


class InvestigationNotFoundError(ArgusError):
    """Raised when an investigation ID does not exist."""


class InvalidStateTransition(ArgusError):
    """Raised when the investigation state machine is asked to make an illegal transition."""

    def __init__(self, current_state: str, attempted_state: str):
        super().__init__(f"Cannot transition from '{current_state}' to '{attempted_state}'")
