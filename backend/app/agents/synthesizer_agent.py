from app.agents.base import BaseAgent
from app.agents.prompts.synthesizer_system import SYNTHESIZER_SYSTEM_PROMPT
from app.config import get_settings

_settings = get_settings()


class SynthesizerAgent(BaseAgent):
    """Final-stage agent. Takes no tools — it must reason only from the evidence it is handed,
    which forces every claim in the output report to be traceable to something a specialist or
    the skeptic actually retrieved, rather than something re-derived from the model's own
    background knowledge.
    """
    name = "synthesizer_agent"
    allowed_tools = []
    model = _settings.orchestrator_model
    system_prompt = SYNTHESIZER_SYSTEM_PROMPT
    max_internal_iterations = 1
