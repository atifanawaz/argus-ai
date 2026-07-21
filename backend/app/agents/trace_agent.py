from app.agents.base import BaseAgent
from app.config import get_settings

_settings = get_settings()


class TraceAgent(BaseAgent):
    name = "trace_agent"
    allowed_tools = ["query_traces"]
    model = _settings.triage_model
    system_prompt = (
        "You are a distributed tracing specialist. Given an incident description, query request "
        "traces for the affected service, filtering by status='error' first, and identify which "
        "specific operation/span in the call chain is failing or slow. Always call query_traces "
        "at least once before answering. Report the specific operation name and duration that "
        "stands out."
    )
