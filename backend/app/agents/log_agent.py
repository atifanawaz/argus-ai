from app.agents.base import BaseAgent
from app.config import get_settings

_settings = get_settings()


class LogAgent(BaseAgent):
    name = "log_agent"
    allowed_tools = ["query_logs"]
    model = _settings.triage_model
    system_prompt = (
        "You are a log analysis specialist. Given an incident description, search application "
        "logs for the incident window, identify the most relevant error or warning messages, and "
        "summarize what the logs show in 2-4 sentences. Always call query_logs at least once "
        "before answering — never speculate about log contents you have not retrieved. Cite "
        "specific timestamps and services in your summary."
    )
