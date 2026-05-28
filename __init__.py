"""AICostAuditor — track AI API costs, token usage, and prompt quality."""

from .tracker import CostTracker
from .prompt_analyzer import PromptAnalyzer, PromptAnalysis
from .pricing import calculate_cost, get_pricing, list_supported_models
from .storage import Storage, UsageRecord

__version__ = "0.1.0"
__all__ = [
    "CostTracker",
    "PromptAnalyzer",
    "PromptAnalysis",
    "Storage",
    "UsageRecord",
    "calculate_cost",
    "get_pricing",
    "list_supported_models",
]
