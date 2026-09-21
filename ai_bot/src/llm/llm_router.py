"""Simplified LLM configuration system for single model selection."""

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    """Configuration for a single LLM."""

    model: str
    description: str
    temperature: float = 0.7
    max_tokens: int = 1500
    request_timeout: int = 30
    cost_per_token: float = 0.0


@dataclass
class RoutingContext:
    """Context information for LLM selection (simplified)."""

    event_type: str
    is_spy: bool
    game_phase: str = "unknown"
    confidence_level: str = "medium"
    player_count: int = 0
    turn_number: int = 0
    urgency: str = "normal"
    custom_model: Optional[str] = None


class LLMRouter:
    """Simplified LLM configuration manager - no complex routing, just model selection."""

    def __init__(self, routing_config_file: str = "config/models.yaml"):
        """Initialize the LLM configuration manager.

        Args:
            routing_config_file: Path to LLM configuration YAML file
        """
        self.routing_config_file = routing_config_file
        self.llm_configs: Dict[str, LLMConfig] = {}
        self.default_model: str = "gemma12b"
        self.id_name_mapping: Dict[str, str] = {}

        self.request_counts: Dict[str, int] = {}
        self.response_times: Dict[str, List[float]] = {}
        self.error_counts: Dict[str, int] = {}

        self.load_routing_config()

    def load_routing_config(self):
        """Load LLM configurations from YAML file."""
        try:
            with open(self.routing_config_file, "r") as f:
                config = yaml.safe_load(f)

            self.llm_configs = {}
            for name, llm_config in config.get("llm_configs", {}).items():
                self.llm_configs[name] = LLMConfig(**llm_config)

            self.default_model = config.get("default_model", "gemma12b")

            self.id_name_mapping = config.get("id_name_mapping", {})

            logger.info(
                f"Loaded LLM config with {len(self.llm_configs)} models, default: {self.default_model}"
            )

        except (OSError, ValueError, TypeError, yaml.YAMLError) as exc:
            raise ValueError(
                f"Cannot load model registry {self.routing_config_file}: {exc}"
            ) from exc

    def select_llm(self, context: RoutingContext) -> str:
        """Select LLM based on custom_model or default.

        Args:
            context: Context with optional custom_model override

        Returns:
            LLM configuration name or model path to use
        """

        if context.custom_model:
            if "/" in context.custom_model:
                logger.info(f"Using direct model path: {context.custom_model}")
                return context.custom_model

            resolved_model = self._resolve_player_id_to_model(context.custom_model)
            if resolved_model and resolved_model in self.llm_configs:
                logger.info(
                    f"Resolved player model {context.custom_model} -> {resolved_model}"
                )
                return resolved_model
            elif context.custom_model in self.llm_configs:
                return context.custom_model
            else:
                logger.warning(
                    f"Custom model {context.custom_model} not found, using default: {self.default_model}"
                )

        return self.default_model

    def _resolve_player_id_to_model(self, player_model_id: str) -> Optional[str]:
        """Resolve player ID components to proper model name.

        Longer aliases take precedence when matching player ID prefixes.

        Args:
            player_model_id: Model ID from player (e.g., "gemini_flash", "qwen30b_thinking")

        Returns:
            Resolved model name or None
        """

        if player_model_id in self.id_name_mapping:
            return self.id_name_mapping[player_model_id]

        # Try partial matching for multi-word models, sorted by length (longest first)

        sorted_prefixes = sorted(
            self.id_name_mapping.items(), key=lambda x: len(x[0]), reverse=True
        )
        for id_prefix, config_name in sorted_prefixes:
            if player_model_id.startswith(id_prefix):
                return config_name

        return player_model_id

    def get_llm_config(self, model_name: str) -> LLMConfig:
        """Get LLM configuration.

        Args:
            model_name: Name of the LLM

        Returns:
            LLM configuration
        """

        resolved_name = self._resolve_player_id_to_model(model_name) or model_name

        if resolved_name in self.llm_configs:
            return self.llm_configs[resolved_name]

        if self.default_model in self.llm_configs:
            return self.llm_configs[self.default_model]

        if self.llm_configs:
            return list(self.llm_configs.values())[0]

        raise ValueError("The model registry contains no models")

    def record_request(self, model_name: str, response_time: float, success: bool):
        """Record request metrics for performance tracking.

        Args:
            model_name: Name of the model used
            response_time: Response time in seconds
            success: Whether the request was successful
        """

        self.request_counts[model_name] = self.request_counts.get(model_name, 0) + 1

        if model_name not in self.response_times:
            self.response_times[model_name] = []
        self.response_times[model_name].append(response_time)

        if len(self.response_times[model_name]) > 100:
            self.response_times[model_name] = self.response_times[model_name][-100:]

        if not success:
            self.error_counts[model_name] = self.error_counts.get(model_name, 0) + 1

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get performance statistics for all models.

        Returns:
            Performance statistics
        """
        stats = {}

        for model_name in self.llm_configs.keys():
            request_count = self.request_counts.get(model_name, 0)
            error_count = self.error_counts.get(model_name, 0)
            response_times = self.response_times.get(model_name, [])

            stats[model_name] = {
                "requests": request_count,
                "errors": error_count,
                "error_rate": error_count / request_count if request_count > 0 else 0,
                "avg_response_time": sum(response_times) / len(response_times)
                if response_times
                else 0,
                "description": self.llm_configs[model_name].description,
            }

        return stats

    def add_custom_llm(self, name: str, model: str, description: str = "", **kwargs):
        """Add a custom LLM configuration.

        Args:
            name: Name for the LLM configuration
            model: Model identifier (e.g., for OpenRouter)
            description: Description of the model
            **kwargs: Additional configuration parameters
        """
        config = LLMConfig(model=model, description=description, **kwargs)

        self.llm_configs[name] = config
        logger.info(f"Added custom LLM: {name} -> {model}")

    def remove_llm(self, name: str):
        """Remove an LLM configuration.

        Args:
            name: Name of the LLM to remove
        """
        if name in self.llm_configs:
            del self.llm_configs[name]
            logger.info(f"Removed LLM: {name}")

    def get_available_models(self) -> Dict[str, str]:
        """Get all available models with descriptions.

        Returns:
            Dictionary mapping model names to descriptions
        """
        models = {}
        for name, config in self.llm_configs.items():
            models[name] = config.description

        return models

    def create_routing_context(
        self,
        event_type: str,
        is_spy: bool,
        custom_model: Optional[str] = None,
        **kwargs,
    ) -> RoutingContext:
        """Create a routing context for LLM selection.

        Args:
            event_type: Type of event
            is_spy: Whether player is spy
            custom_model: User-specified model override
            **kwargs: Additional context parameters

        Returns:
            Routing context
        """
        return RoutingContext(
            event_type=event_type, is_spy=is_spy, custom_model=custom_model, **kwargs
        )
