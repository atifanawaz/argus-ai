from app.agents.base import BaseAgent
from app.agents.prompts.skeptic_system import SKEPTIC_SYSTEM_PROMPT
from app.config import get_settings

_settings = get_settings()


class SkepticAgent(BaseAgent):
    """Adversarial agent that attempts to falsify the working hypothesis before it is reported.

    This is the guardrail against the most common multi-agent failure mode: agents converging
    on a plausible-sounding but ungrounded narrative because nothing in the loop is incentivized
    to disagree. Giving this agent the SAME tools as the specialists (not just their text
    summaries) is deliberate — it can independently re-verify claims rather than only critiquing
    prose.
    """
    name = "skeptic_agent"
    allowed_tools = ["query_logs", "query_metrics", "query_traces"]
    model = _settings.skeptic_model
    system_prompt = SKEPTIC_SYSTEM_PROMPT
    max_internal_iterations = 8
