"""
Token-to-cost accounting.

Every LLM call in Argus is metered. This is what lets `GuardrailMonitor`
enforce a real dollar budget per investigation, and what lets the eval
dashboard report cost-per-correct-diagnosis as a first-class metric —
a number that matters a great deal more in production than raw accuracy.

Prices are per-million-tokens, in USD, and are intentionally kept in one
place so they can be updated without touching call sites.
"""
from dataclasses import dataclass

# USD per 1M tokens. Update if provider pricing changes.
_PRICE_TABLE = {
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5-20251001": {"input": 0.80, "output": 4.00},
    "claude-opus-4-8": {"input": 15.00, "output": 75.00},
}

_DEFAULT_PRICE = {"input": 3.00, "output": 15.00}


@dataclass(frozen=True)
class TokenUsage:
    model: str
    input_tokens: int
    output_tokens: int

    @property
    def cost_usd(self) -> float:
        price = _PRICE_TABLE.get(self.model, _DEFAULT_PRICE)
        input_cost = (self.input_tokens / 1_000_000) * price["input"]
        output_cost = (self.output_tokens / 1_000_000) * price["output"]
        return round(input_cost + output_cost, 6)


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    return TokenUsage(model=model, input_tokens=input_tokens, output_tokens=output_tokens).cost_usd
