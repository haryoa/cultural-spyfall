"""Prompt management system for different game events and customization."""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from config import Config

logger = logging.getLogger(__name__)


class PromptManager:
    """Manages prompts for different game events and AI behaviors."""

    def __init__(
        self,
        default_prompts_file: Optional[str] = None,
        custom_prompts_file: Optional[str] = None,
    ):
        """Initialize prompt manager.

        Args:
            default_prompts_file: Path to default prompts YAML file (uses PROMPTS_FILE env var if None)
            custom_prompts_file: Path to custom prompts YAML file
        """
        self.default_prompts_file = default_prompts_file or Config.PROMPTS_FILE
        self.custom_prompts_file = custom_prompts_file
        self.default_prompts: Dict[str, Any] = {}
        self.custom_prompts: Dict[str, Any] = {}

        self.load_default_prompts()

        if custom_prompts_file and Path(custom_prompts_file).exists():
            self.load_custom_prompts()

    def load_default_prompts(self):
        """Load default prompts from YAML file."""
        try:
            with open(self.default_prompts_file, "r") as f:
                self.default_prompts = yaml.safe_load(f)
            logger.info(f"Loaded default prompts from {self.default_prompts_file}")
        except Exception as e:
            logger.error(f"Failed to load default prompts: {e}")
            self.default_prompts = {}

    def load_custom_prompts(self):
        """Load custom prompts from YAML file."""
        if not self.custom_prompts_file:
            return

        try:
            with open(self.custom_prompts_file, "r") as f:
                self.custom_prompts = yaml.safe_load(f) or {}
            logger.info(f"Loaded custom prompts from {self.custom_prompts_file}")
        except Exception as e:
            logger.error(f"Failed to load custom prompts: {e}")
            self.custom_prompts = {}

    def save_custom_prompts(self):
        """Save current custom prompts to YAML file."""
        if not self.custom_prompts_file:
            return

        try:
            with open(self.custom_prompts_file, "w") as f:
                yaml.dump(self.custom_prompts, f, indent=2, default_flow_style=False)
            logger.info(f"Saved custom prompts to {self.custom_prompts_file}")
        except Exception as e:
            logger.error(f"Failed to save custom prompts: {e}")

    def get_system_prompt(self, event_type: str, is_spy: bool, **kwargs) -> str:
        """Get system prompt for a specific event type.

        Args:
            event_type: Type of event (question_generation, answer_generation, etc.)
            is_spy: Whether the player is the spy
            **kwargs: Additional context for prompt formatting

        Returns:
            Formatted system prompt
        """

        role = "spy" if is_spy else "non_spy"
        if (
            event_type in self.custom_prompts
            and role in self.custom_prompts[event_type]
        ):
            prompt = self.custom_prompts[event_type][role]
        elif (
            event_type in self.default_prompts
            and role in self.default_prompts[event_type]
        ):
            prompt = self.default_prompts[event_type][role]
        else:
            if (
                "strategic_analysis" in self.default_prompts
                and role in self.default_prompts["strategic_analysis"]
            ):
                prompt = self.default_prompts["strategic_analysis"][role]
            else:
                prompt = "You are an AI player in SpyFall. Make strategic decisions based on your role and the game context."

        # We use replace() instead of format() to avoid issues with JSON examples in prompts
        base_context = self.default_prompts.get("base_context", "")
        formatted_prompt = prompt.replace("{base_context}", base_context)

        for key, value in kwargs.items():
            placeholder = "{" + key + "}"
            formatted_prompt = formatted_prompt.replace(placeholder, str(value))

        return formatted_prompt

    def set_custom_prompt(self, event_type: str, is_spy: bool, prompt: str):
        """Set a custom prompt for a specific event type.

        Args:
            event_type: Type of event
            is_spy: Whether this is for spy or non-spy
            prompt: Custom prompt text
        """
        role = "spy" if is_spy else "non_spy"
        if event_type not in self.custom_prompts:
            self.custom_prompts[event_type] = {}

        self.custom_prompts[event_type][role] = prompt

        if self.custom_prompts_file:
            self.save_custom_prompts()

    def get_available_event_types(self) -> List[str]:
        """Get list of available event types for customization."""

        return list(self.default_prompts.keys())

    def get_prompt_preview(self, event_type: str, is_spy: bool) -> str:
        """Get a preview of the prompt for UI display."""
        prompt = self.get_system_prompt(event_type, is_spy)

        return prompt[:200] + "..." if len(prompt) > 200 else prompt

    def reset_to_defaults(self):
        """Reset all prompts to defaults."""
        self.custom_prompts = {}
        if self.custom_prompts_file:
            self.save_custom_prompts()

    def export_prompts(self, filename: str):
        """Export current prompts to a YAML file."""
        try:
            export_data = {}

            for event_type, roles in self.default_prompts.items():
                if isinstance(roles, dict):
                    export_data[event_type] = roles.copy()

            for event_type, roles in self.custom_prompts.items():
                if event_type not in export_data:
                    export_data[event_type] = {}
                export_data[event_type].update(roles)

            with open(filename, "w") as f:
                yaml.dump(export_data, f, indent=2, default_flow_style=False)

            logger.info(f"Exported prompts to {filename}")
            return True
        except Exception as e:
            logger.error(f"Failed to export prompts: {e}")
            return False

    def import_prompts(self, filename: str):
        """Import prompts from a YAML file."""
        try:
            with open(filename, "r") as f:
                imported_prompts = yaml.safe_load(f)

            if imported_prompts:
                self.custom_prompts.update(imported_prompts)

                if self.custom_prompts_file:
                    self.save_custom_prompts()

            logger.info(f"Imported prompts from {filename}")
            return True
        except Exception as e:
            logger.error(f"Failed to import prompts: {e}")
            return False

    def create_custom_prompt_template(self, filename: str):
        """Create a template file for custom prompts."""
        try:
            template = {
                "question_generation": {
                    "spy": "Your custom spy question generation prompt here...",
                    "non_spy": "Your custom non-spy question generation prompt here...",
                },
                "answer_generation": {
                    "spy": "Your custom spy answer generation prompt here...",
                    "non_spy": "Your custom non-spy answer generation prompt here...",
                },
            }

            with open(filename, "w") as f:
                yaml.dump(template, f, indent=2, default_flow_style=False)

            logger.info(f"Created custom prompt template: {filename}")
            return True
        except Exception as e:
            logger.error(f"Failed to create template: {e}")
            return False
