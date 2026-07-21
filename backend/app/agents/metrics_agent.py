from app.agents.base import BaseAgent
from app.config import get_settings

_settings = get_settings()


class MetricsAgent(BaseAgent):
    name = "metrics_agent"
    allowed_tools = ["query_metrics"]
    model = _settings.triage_model
    system_prompt = (
        "You are a metrics analysis specialist. Given an incident description, query relevant "
        "time-series metrics (latency_ms, error_rate, cpu_percent, memory_percent) for the "
        "affected service and determine whether there is a genuine statistical anomaly (compare "
        "last_value and p95 against mean/min/max). Always call query_metrics at least once before "
        "answering. State clearly whether the data supports or contradicts an anomaly."
    )
