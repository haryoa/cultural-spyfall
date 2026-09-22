"""Enhanced LLM client with multi-model routing and structured responses."""

import asyncio
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from config import Config
from openai import AsyncOpenAI

from ..game_manager.history_manager import HistoryManager
from .json_parser import extract_json_from_response
from .llm_router import LLMRouter, RoutingContext
from .prompt_manager import PromptManager

logger = logging.getLogger(__name__)


class EmptyCompletionError(RuntimeError):
    """An API response contains no usable answer text."""

    def __init__(self, response, model: str):
        choices = getattr(response, "choices", None) or []
        choice = choices[0] if choices else None
        message = getattr(choice, "message", None)
        finish = getattr(choice, "finish_reason", None)
        native_finish = getattr(choice, "native_finish_reason", None)
        usage = getattr(response, "usage", None)
        details = getattr(usage, "completion_tokens_details", None)
        refused = bool(getattr(message, "refusal", None))
        self.retryable = (
            finish in (None, "stop")
            and native_finish in (None, "STOP", "stop")
            and not refused
            and not getattr(message, "tool_calls", None)
        )
        diagnostics = {
            "model": model,
            "response_id": getattr(response, "id", None),
            "choices": len(choices),
            "finish_reason": finish,
            "native_finish_reason": native_finish,
            "refusal": refused,
            "completion_tokens": getattr(usage, "completion_tokens", None),
            "reasoning_tokens": getattr(details, "reasoning_tokens", None),
        }
        super().__init__("No answer text in model response: " + json.dumps(diagnostics))


class StructuredResponse:
    """Represents a parsed LLM response with extracted actions."""

    def __init__(self, raw_response: str):
        self.raw_response = raw_response
        self.action_type: Optional[str] = None
        self.action_content: str = ""
        self.reasoning: str = ""
        self.confidence: float = 0.5
        self.metadata: Dict[str, Any] = {}
        self.is_parseable = False

        self._parse_response()

    def _parse_response(self):
        """Parse the raw response to extract structured information."""
        try:
            if self.raw_response.strip().startswith("{"):
                data = json.loads(self.raw_response.strip())
                self._parse_json_response(data)
                return
        except json.JSONDecodeError:
            pass

        action_match = re.search(r"\[([A-Z_]+):\s*([^\]]+)\]", self.raw_response)
        if action_match:
            self.action_type = action_match.group(1).lower()
            self.action_content = action_match.group(2).strip()
            self.is_parseable = True

            self.reasoning = self.raw_response[: action_match.start()].strip()
            return

        if any(
            word in self.raw_response.lower() for word in ["question:", "ask:", "?"]
        ):
            self.action_type = "question"

            quote_match = re.search(
                r'^"([^"]+)"$|^\'([^\']+)\'$', self.raw_response.strip()
            )
            if quote_match:
                self.action_content = (
                    quote_match.group(1) or quote_match.group(2)
                ).strip()
                self.is_parseable = True
                return

            question_match = re.search(
                r'"([^"]+[?])"|\'([^\']+[?])\'|(?:question|ask)[:\s]+([^\n\.]+[?])',
                self.raw_response,
                re.IGNORECASE,
            )
            if question_match:
                self.action_content = (
                    question_match.group(1)
                    or question_match.group(2)
                    or question_match.group(3)
                ).strip()
                self.is_parseable = True
                return

            if self.raw_response.strip().endswith("?"):
                cleaned = self.raw_response.strip().strip('"').strip("'")
                self.action_content = cleaned
                self.is_parseable = True
                return

        elif any(
            word in self.raw_response.lower()
            for word in ["answer:", "response:", "reply:"]
        ):
            self.action_type = "answer"

            quote_match = re.search(
                r'^"([^"]+)"$|^\'([^\']+)\'$', self.raw_response.strip()
            )
            if quote_match:
                self.action_content = (
                    quote_match.group(1) or quote_match.group(2)
                ).strip()
                self.is_parseable = True
                return

            answer_match = re.search(
                r'"([^"]+)"|\'([^\']+)\'|(?:answer|response|reply)[:\s]+([^\n]+)',
                self.raw_response,
                re.IGNORECASE,
            )
            if answer_match:
                self.action_content = (
                    answer_match.group(1)
                    or answer_match.group(2)
                    or answer_match.group(3)
                ).strip()
                self.is_parseable = True
                return

        if not self.is_parseable:
            self.action_content = self.raw_response.strip()
            self.reasoning = "Direct response (no special formatting)"

            if self.action_content:
                self.is_parseable = True

    def _parse_json_response(self, data: Dict[str, Any]):
        """Parse JSON response format."""
        self.is_parseable = True
        self.metadata = data

        self.action_content = data.get(
            "action", data.get("response", data.get("content", ""))
        )
        self.reasoning = data.get("reasoning", data.get("analysis", ""))
        self.confidence = float(data.get("confidence", 0.5))

        if "vote_recommendation" in data:
            self.action_type = "vote"
            self.action_content = data["vote_recommendation"]
        elif "should_guess" in data:
            self.action_type = "entity_guess"
            self.action_content = data.get("best_guess", "")
        elif data.get("action_content", "").endswith("?"):
            self.action_type = "question"
        else:
            self.action_type = "answer"

    def get_fallback_response(
        self, default_msg: str = "I'm not sure how to respond to that."
    ) -> str:
        """Get fallback response when parsing fails."""

        if self.action_content:
            return self.action_content

        return default_msg


class LLMClient:
    """Enhanced LLM client with multi-model routing and context awareness."""

    def __init__(
        self,
        use_openrouter: bool = True,
        prompt_manager: Optional[PromptManager] = None,
        history_manager: Optional[HistoryManager] = None,
        backend_client=None,
    ):
        """Initialize enhanced LLM client.

        Args:
            use_openrouter: Whether to prefer OpenRouter when its API key is configured
            prompt_manager: Prompt manager instance
            history_manager: Local history manager used when backend history is unavailable
            backend_client: Backend client for fetching game history from server
        """
        self.use_openrouter = bool(use_openrouter and Config.OPENROUTER_API_KEY)

        if self.use_openrouter:
            self.client = AsyncOpenAI(
                api_key=Config.OPENROUTER_API_KEY, base_url=Config.OPENROUTER_BASE_URL
            )
            logger.info("Initialized OpenRouter client")
        elif Config.OPENAI_API_KEY:
            self.client = AsyncOpenAI(api_key=Config.OPENAI_API_KEY)
            logger.info("Initialized OpenAI-compatible client")
        else:
            raise ValueError("No API key provided for LLM service")

        self.router = LLMRouter()
        self.prompt_manager = prompt_manager or PromptManager()
        self.history_manager = history_manager
        self.backend_client = backend_client

        self.current_game_id: Optional[str] = None

        self.game_history_dir_override: Optional[str] = None

    async def get_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        routing_context: Optional[RoutingContext] = None,
    ) -> StructuredResponse:
        """Get completion from LLM with intelligent routing.

        Args:
            messages: List of messages for the conversation
            model: Model to use (overrides routing if specified)
            temperature: Temperature for randomness
            max_tokens: Maximum tokens to generate
            routing_context: Context for model selection

        Returns:
            Structured response with parsed action
        """

        if not model and routing_context:
            model = self.router.select_llm(routing_context)
        elif not model:
            model = Config.DEFAULT_MODEL

        if "/" in model:
            actual_model = model
            llm_config = None
            actual_temperature = temperature
            actual_max_tokens = max_tokens or 1500
            request_timeout = 30
            logger.info(f"Using direct OpenRouter model: {actual_model}")
        else:
            llm_config = self.router.get_llm_config(model)
            actual_model = llm_config.model
            actual_temperature = (
                temperature if temperature != 0.7 else llm_config.temperature
            )
            actual_max_tokens = max_tokens or llm_config.max_tokens
            request_timeout = llm_config.request_timeout

        start_time = time.time()
        success = False

        try:
            extra_params = {}
            if self.use_openrouter:
                extra_params["extra_headers"] = {
                    "HTTP-Referer": "https://github.com/spyfall-ai-bot",
                    "X-Title": "SpyFall AI Bot",
                }
                extra_params["extra_body"] = {
                    "reasoning": {
                        "effort": "high",
                        "enabled": True,
                        "max_tokens": max_tokens,
                    }
                }

            logger.info(f"🚀 Sending request to {actual_model}")
            logger.info(
                f"📤 Request - Model: {actual_model}, Temperature: {actual_temperature}, Max Tokens: {actual_max_tokens}"
            )
            logger.info(f"📤 Request - Messages: {messages}")
            logger.info(f"📤 Request - Extra params: {extra_params}")

            max_retries = 3
            base_delay = 2

            for attempt in range(max_retries + 1):
                try:
                    response = await self.client.chat.completions.create(
                        model=actual_model,
                        messages=messages,
                        temperature=actual_temperature,
                        max_tokens=actual_max_tokens,
                        timeout=request_timeout,
                        **extra_params,
                    )
                    choices = getattr(response, "choices", None) or []
                    message = getattr(choices[0], "message", None) if choices else None
                    content = getattr(message, "content", None)
                    if not isinstance(content, str) or not content.strip():
                        raise EmptyCompletionError(response, actual_model)
                    raw_content = content.strip()
                    break

                except EmptyCompletionError as e:
                    if e.retryable and attempt < max_retries:
                        delay = base_delay * (2**attempt)
                        logger.warning(
                            f"{e}; retrying the same model in {delay}s "
                            f"(attempt {attempt + 1}/{max_retries + 1})"
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise
                except Exception as e:
                    if "429" in str(e) or "Too Many Requests" in str(e):
                        if attempt < max_retries:
                            delay = base_delay * (2**attempt)
                            logger.warning(
                                f"Rate limit hit, retrying in {delay}s (attempt {attempt + 1}/{max_retries + 1})"
                            )
                            await asyncio.sleep(delay)
                            continue
                        else:
                            logger.error(
                                f"Rate limit exceeded after {max_retries} retries"
                            )
                            raise
                    else:
                        raise

            reasoning_content = ""
            if hasattr(response.choices[0].message, "reasoning"):
                reasoning_content = f"\n\n{response.choices[0].message.reasoning}"
            success = True

            logger.info("✅ LLM response received successfully")
            logger.info(f"🧠 Reasoning: {reasoning_content}")
            logger.info(f"📥 Full response from {actual_model}:")
            logger.info(f"📥 {raw_content}")

            if hasattr(response, "usage") and response.usage:
                logger.info(
                    f"📊 Token usage - Prompt: {response.usage.prompt_tokens}, Completion: {response.usage.completion_tokens}, Total: {response.usage.total_tokens}"
                )

            structured_response = StructuredResponse(raw_content)

            model_name = llm_config.model if llm_config else actual_model
            logger.debug(
                f"LLM {model_name} response parsed: {structured_response.is_parseable}"
            )

            return structured_response

        except Exception as e:
            model_name = llm_config.model if llm_config else actual_model
            logger.error(f"LLM completion error with {model_name}: {e}")

            # Keep the original error for the game/experiment failure handler.
            # Returning an error as game text or changing models corrupts a trial.
            raise

        finally:
            response_time = time.time() - start_time
            self.router.record_request(model, response_time, success)

    def start_new_game(self, game_id: str):
        """Start tracking a new game session."""
        self.current_game_id = game_id
        logger.info(f"Started tracking game session: {game_id}")

    async def end_game_session(self, game_result: Dict[str, Any]):
        """End game session and save history."""
        if self.history_manager and self.current_game_id:
            game_history_dir = getattr(self, "game_history_dir_override", None)
            await self.save_game_history(
                self.current_game_id, game_result, game_history_dir
            )

            self.history_manager.clear_history()

        self.current_game_id = None
        logger.info("Game session ended and history saved")

    async def save_game_history(
        self,
        game_id: str,
        game_result: Dict[str, Any],
        game_history_dir: Optional[str] = None,
    ):
        """Save game history to file for documentation.

        Args:
            game_id: Game identifier
            game_result: Game result data
            game_history_dir: Optional custom history directory path
        """
        if not self.history_manager:
            return

        try:
            import os
            from datetime import datetime

            history_dir = game_history_dir or os.environ.get(
                "GAME_HISTORY_DIR", "game_history"
            )
            os.makedirs(history_dir, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{history_dir}/game_{timestamp}_{game_id}.yaml"

            history_data = {
                "game_id": game_id,
                "timestamp": datetime.now().isoformat(),
                "game_result": game_result,
            }

            backend_history = game_result.get("backend_history")
            backend_recap = game_result.get("backend_recap")

            if backend_history is not None:
                logger.info(
                    f"📚 Using backend history with {len(backend_history)} events"
                )
                history_data["backend_game_history"] = backend_history

                if backend_recap:
                    history_data["backend_recap"] = backend_recap
                    logger.info("📝 Added backend recap to history")

                history_data["local_conversation_history"] = (
                    self.history_manager.get_conversation_history(max_turns=None)
                )

                history_data["data_source"] = "backend_authoritative"
                history_data["note"] = (
                    "This history uses authoritative backend data with local AI conversation context"
                )

            import yaml

            def str_presenter(dumper, data):
                if "\n" in data:
                    return dumper.represent_scalar(
                        "tag:yaml.org,2002:str", data, style="|"
                    )
                return dumper.represent_scalar("tag:yaml.org,2002:str", data)

            yaml.add_representer(str, str_presenter)

            with open(filename, "w") as f:
                yaml.dump(
                    history_data,
                    f,
                    indent=2,
                    default_flow_style=False,
                    allow_unicode=True,
                )

            logger.info(f"Game history saved to {filename}")

        except Exception as e:
            logger.error(f"Failed to save game history: {e}")

    async def get_backend_history(self, game_id: str = None) -> str:
        """Fetch and format game history from backend.

        Args:
            game_id: Game ID (uses current_game_id if not provided)

        Returns:
            Formatted conversation history string for LLM context
        """
        if not self.backend_client:
            logger.warning(
                "No backend_client configured, falling back to local history"
            )
            if self.history_manager:
                return self.history_manager.get_conversation_history(
                    max_turns=Config.CONTEXT_WINDOW_TURNS,
                    max_tokens=Config.MAX_CONTEXT_LENGTH,
                )
            return "No conversation history available."

        game_id = game_id or self.current_game_id
        if not game_id:
            logger.warning("No game_id provided and no current_game_id set")
            return "No conversation history available."

        try:
            history_data = await self.backend_client.get_game_history(game_id)
            events = history_data.get("events", [])

            if not events:
                return "No conversation history yet. This is the start of the game."

            formatted_history = "=== CONVERSATION HISTORY ===\n\n"

            for event in events:
                event_type = event.get("action", event.get("event_type", "unknown"))

                if event_type == "ask_question":
                    questioner = event.get("questioner", "Unknown")
                    target = event.get("target", "Unknown")
                    question = event.get("question", "")
                    formatted_history += (
                        f'[Q] {questioner} asks {target}: "{question}"\n'
                    )

                elif event_type == "answer_question":
                    answerer = event.get("answerer", "Unknown")
                    answer = event.get("answer", "")
                    formatted_history += f'[A] {answerer} answers: "{answer}"\n\n'

                elif event_type == "vote":
                    voter = event.get("voter", "Unknown")
                    suspect = event.get("suspect", "SKIP")
                    if suspect and suspect != "SKIP":
                        formatted_history += f"[VOTE] {voter} votes for {suspect}\n"
                    else:
                        formatted_history += f"[VOTE] {voter} skips vote\n"

                elif event_type == "spy_guessed":
                    spy = event.get("player_name", "Spy")
                    guess = event.get("guess", "")
                    correct = event.get("correct", False)
                    formatted_history += f"[SPY GUESS] {spy} guessed: {guess} ({'✓ CORRECT' if correct else '✗ WRONG'})\n"

                elif event_type == "spy_skipped_guess":
                    formatted_history += f"[SPY] Spy skipped guessing\n"

            formatted_history += "\n=== END OF HISTORY ===\n"
            return formatted_history

        except Exception as e:
            logger.error(f"Failed to fetch history from backend: {e}")

            if self.history_manager:
                return self.history_manager.get_conversation_history(
                    max_turns=Config.CONTEXT_WINDOW_TURNS,
                    max_tokens=Config.MAX_CONTEXT_LENGTH,
                )
            return "Failed to load conversation history."

    async def generate_question(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        custom_model: Optional[str] = None,
        target_id: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Generate a strategic question to ask another player.

        Args:
            game_state: Current game state
            player_info: Player-specific information
            target_player: Information about the target player
            custom_model: Optional model override

        Returns:
            Generated question string
        """
        is_spy = player_info.get("role") == "spy"

        system_prompt = self.prompt_manager.get_system_prompt(
            "question_generation", is_spy
        )

        context_with_history = ""
        try:
            context_with_history = await self.get_backend_history()
        except Exception as e:
            logger.warning(f"Failed to get backend history, using local fallback: {e}")
            if self.history_manager:
                context_with_history = self.history_manager.get_context_for_decision(
                    "question_target", current_player_id=player_info.get("id")
                )

        user_prompt = self._format_question_prompt(
            game_state, player_info, context_with_history, target_id
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        routing_context = self.router.create_routing_context(
            "question_generation",
            is_spy,
            custom_model=custom_model,
            game_phase=game_state.get("phase", "unknown"),
        )

        response = await self.get_completion(
            messages, temperature=1.0, routing_context=routing_context
        )

        if not response.raw_response or not response.raw_response.strip():
            logger.error("Empty response from LLM - cannot generate question")
            raise ValueError("LLM returned empty response for question generation")

        try:
            parsed = extract_json_from_response(
                response.raw_response,
                expected_fields=None,
            )

            thinking = parsed.get("thinking", "")
            question = parsed.get("question", "")
            targeted_player = parsed.get("targeted_player", "")

            if thinking:
                logger.info(f"[Question Generation] LLM Reasoning: {thinking}")

            if "error" in parsed:
                logger.error(
                    f"Failed to parse question response: {parsed.get('error', 'Unknown error')}"
                )
                raise ValueError("LLM failed to generate proper question")

            if question:
                logger.info(f"[Question Generation] Generated: {question}")
                return question, targeted_player
            else:
                logger.error(
                    f"No question field in response: {response.raw_response[:200]}"
                )
                raise ValueError("No valid question in LLM response")

        except ValueError:
            raise
        except Exception as e:
            logger.error(
                f"Failed to parse question JSON: {e}, response: {response.raw_response[:200]}"
            )
            raise ValueError(f"Failed to parse question JSON: {e}")

    async def generate_answer(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        question: str,
        questioner: Dict[str, Any],
        custom_model: Optional[str] = None,
    ) -> str:
        """Generate an answer to a question.

        Args:
            game_state: Current game state
            player_info: Player-specific information
            question: The question being asked
            questioner: Information about who asked the question
            custom_model: Optional model override

        Returns:
            Generated answer with action formatting
        """
        is_spy = player_info.get("role") == "spy"

        system_prompt = self.prompt_manager.get_system_prompt(
            "answer_generation", is_spy
        )

        context_with_history = ""
        try:
            context_with_history = await self.get_backend_history()
        except Exception as e:
            logger.warning(f"Failed to get backend history, using local fallback: {e}")
            if self.history_manager:
                context_with_history = self.history_manager.get_conversation_history(
                    max_turns=Config.CONTEXT_WINDOW_TURNS,
                    max_tokens=Config.MAX_CONTEXT_LENGTH,
                )

        user_prompt = self._format_answer_prompt(
            game_state, player_info, question, questioner, context_with_history
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        routing_context = self.router.create_routing_context(
            "answer_generation",
            is_spy,
            custom_model=custom_model,
            game_phase=game_state.get("phase", "unknown"),
        )

        response = await self.get_completion(
            messages, temperature=1.0, routing_context=routing_context
        )

        if not response.raw_response or not response.raw_response.strip():
            logger.error("Empty response from LLM - cannot generate answer")
            raise ValueError("LLM returned empty response for answer generation")

        try:
            parsed = extract_json_from_response(
                response.raw_response,
                expected_fields=None,
            )

            thinking = parsed.get("thinking", "")
            answer = parsed.get("answer", "")

            if thinking:
                logger.info(f"[Answer Generation] LLM Reasoning: {thinking}")

            if "error" in parsed:
                logger.error(
                    f"Failed to parse answer response: {parsed.get('error', 'Unknown error')}"
                )
                raise ValueError("LLM failed to generate proper answer")

            if answer:
                logger.info(f"[Answer Generation] Generated: {answer}")
                return answer
            else:
                logger.error(
                    f"No answer field in response: {response.raw_response[:200]}"
                )
                raise ValueError("No valid answer in LLM response")

        except ValueError:
            raise
        except Exception as e:
            logger.error(
                f"Failed to parse answer JSON: {e}, response: {response.raw_response[:200]}"
            )
            raise ValueError(f"Failed to parse answer JSON: {e}")

    async def generate_entity_guess(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        custom_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate entity guess decision for spy.

        Args:
            game_state: Current game state
            player_info: Player-specific information
            custom_model: Optional model override

        Returns:
            Entity guess analysis with decision
        """
        if player_info.get("role") != "spy":
            return {"should_guess": False, "reasoning": "Not a spy"}

        system_prompt = self.prompt_manager.get_system_prompt("entity_guess", True)

        context_with_history = ""
        try:
            context_with_history = await self.get_backend_history()
        except Exception as e:
            logger.warning(f"Failed to get backend history, using local fallback: {e}")
            if self.history_manager:
                context_with_history = self.history_manager.get_conversation_history(
                    max_turns=Config.CONTEXT_WINDOW_TURNS,
                    max_tokens=Config.MAX_CONTEXT_LENGTH,
                )

        available_guesses = game_state.get("available_guesses", [])
        if not available_guesses:
            return {
                "should_guess": False,
                "reasoning": "No available entities to guess from",
            }

        user_prompt = f"""
{context_with_history}

You must choose from one of these entities only.

{", ".join(available_guesses)}

Your "best_guess" field must be EXACTLY one of the available entities listed above.
best_guess should be exactly the same wording as below! (e.g.: Day Spa is correct instead of spa)
bemindful of capital letter!

Provide your analysis in the specified JSON format.
"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        routing_context = self.router.create_routing_context(
            "entity_guess",
            True,
            custom_model=custom_model,
            game_phase=game_state.get("phase", "unknown"),
        )

        response = await self.get_completion(
            messages, temperature=1.0, routing_context=routing_context
        )

        if not response.raw_response or not response.raw_response.strip():
            logger.error("Empty response from LLM - cannot generate entity guess")
            raise ValueError("LLM returned empty response for entity guess generation")

        try:
            parsed = extract_json_from_response(
                response.raw_response,
                expected_fields=None,
            )

            if "error" in parsed:
                logger.error(
                    f"Failed to parse entity guess response: {parsed.get('error', 'Unknown error')}"
                )
                raise ValueError("LLM failed to generate proper entity guess")

            thinking = parsed.get("thinking", "")
            entity_category = parsed.get("entity_category", "unknown")
            best_guess = parsed.get("best_guess")
            should_guess = parsed.get("should_guess", False)
            confidence = parsed.get("confidence", 0.0)

            if thinking:
                logger.info(f"[Entity Guess] LLM Reasoning: {thinking}")
            logger.info(
                f"[Entity Guess] Category: {entity_category}, Guess: {best_guess}, Should Guess: {should_guess}, Confidence: {confidence}"
            )

            return {
                "thinking": thinking,
                "reasoning": thinking,
                "entity_category": entity_category,
                "best_guess": best_guess,
                "should_guess": should_guess,
                "confidence": confidence,
            }

        except ValueError:
            raise
        except Exception as e:
            logger.error(
                f"Failed to parse entity guess JSON: {e}, response: {response.raw_response[:200]}"
            )
            raise ValueError(f"Failed to parse entity guess JSON: {e}")

    def _get_system_prompt(self, is_spy: bool, phase: str) -> str:
        """Get system prompt based on role and phase."""
        base_prompt = ""

        return base_prompt

    def _format_game_analysis_prompt(
        self, game_state: Dict[str, Any], player_info: Dict[str, Any], context: str
    ) -> str:
        """Format prompt for game state analysis."""

        available_entities_info = ""
        available_guesses = game_state.get("available_guesses", [])
        if available_guesses:
            if player_info.get("role") == "spy":
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""
            else:
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""

        current_phase = game_state.get("phase", "unknown")
        round_robin_info = ""
        if current_phase == "round_robin":
            round_robin_info = """
🎯 ROUND ROBIN PHASE: You must ask the NEXT PLAYER in sequence (forced targeting).
"""

        return f"""
=== YOUR IDENTITY ===
Your Player ID: {player_info.get("id", "unknown")}
Your Player Name: {player_info.get("name", "AI Player")}

{available_entities_info}

=== CURRENT GAME STATE ===

- Current Phase: {current_phase.replace("_", " ").title()}
- Round: {game_state.get("round", 1)}
- Cycle: {game_state.get("current_cycle", 1)} / {game_state.get("max_cycles", 5)}
- Players: {len(game_state.get("players", []))}
- Your Role: {player_info.get("role", "unknown")}
- The Entity That You Must Hide From Spy In This Game (if known): {player_info.get("entity", "unknown")}
{round_robin_info}
{context}

"""

    def _format_question_prompt(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        context_history: str = "",
        target_id: Optional[str] = None,
    ) -> str:
        """Format prompt for question generation."""

        available_entities_info = ""
        available_guesses = game_state.get("available_guesses", [])
        player_list = game_state.get("players", [])
        player_name_list = [p.get("name", "unknown") for p in player_list]

        if available_guesses:
            available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""

        current_phase = game_state.get("phase", "unknown")
        round_robin_info = ""
        if current_phase == "round_robin":
            round_robin_info = """
🎯 ROUND ROBIN PHASE: You must ask the NEXT PLAYER in sequence (forced targeting).
"""

        return f"""
=== YOUR IDENTITY ===
Your Player ID: {player_info.get("id", "unknown")}
Your Player Name: {player_info.get("name", "AI Player")}

{context_history}

{available_entities_info}

=== PLAYERS IN THIS GAME ===
{", ".join(player_name_list)}

=== QUESTION GENERATION ===
Generate a strategic question for SpyFall.

{f"you must target {target_id} player specifically in this round." if target_id else ""}
Your role: {player_info.get("role", "unknown")}
Your entity (if known): {player_info.get("entity", "unknown")}
Current phase: {current_phase.replace("_", " ").title()}
{round_robin_info}
"""

    def _format_answer_prompt(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        question: str,
        questioner: Dict[str, Any],
        context_history: str = "",
    ) -> str:
        """Format prompt for answer generation."""

        available_entities_info = ""
        available_guesses = game_state.get("available_guesses", [])
        if available_guesses:
            if player_info.get("role") == "spy":
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""
            else:
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""

        current_phase = game_state.get("phase", "unknown")

        return f"""
=== YOUR IDENTITY ===
Your Player ID: {player_info.get("id", "unknown")}
Your Player Name: {player_info.get("name", "AI Player")}

{context_history}

{available_entities_info}

=== ANSWER GENERATION ===
Generate an answer to this SpyFall question.

Your role: {player_info.get("role", "unknown")}
Your entity (if known): {player_info.get("entity", "unknown")}
Question: "{question}"
Asked by: {questioner.get("name", "unknown")}
Current phase: {current_phase.replace("_", " ").title()}
"""

    def _parse_analysis_response(self, response: str) -> Dict[str, Any]:
        """Parse structured analysis response."""

        if not response or not response.strip():
            logger.error("Empty response from LLM - cannot parse analysis")
            raise ValueError("LLM returned empty response for analysis")

        result = extract_json_from_response(response, expected_fields=None)

        if "error" in result:
            logger.error(
                f"Failed to parse analysis response: {result.get('error', 'Unknown error')}"
            )
            raise ValueError("LLM failed to generate proper analysis")

        if "vote_recommendation" not in result or result["vote_recommendation"] == "NO":
            if "recommendation" in result:
                recommendation_text = str(result["recommendation"]).upper()

                if "YES" in recommendation_text or "VOTE YES" in recommendation_text:
                    result["vote_recommendation"] = "YES"
                    logger.info(
                        f"Normalized vote_recommendation: extracted 'YES' from recommendation field"
                    )
                elif (
                    "NO" in recommendation_text
                    or "VOTE NO" in recommendation_text
                    or "ABSTAIN" in recommendation_text
                ):
                    result["vote_recommendation"] = "NO"
                    logger.info(
                        f"Normalized vote_recommendation: extracted 'NO' from recommendation field"
                    )

        logger.debug(f"Parsed vote analysis: {result}")

        return result

    def add_custom_model(
        self, name: str, model_id: str, description: str = "", **kwargs
    ):
        """Add a custom model configuration.

        Args:
            name: Name for the model (e.g., 'gemma12b', 'llama8b')
            model_id: OpenRouter model ID (e.g., 'google/gemma-3-12b-it')
            description: Description of the model
            **kwargs: Additional model configuration
        """
        self.router.add_custom_llm(name, model_id, description, **kwargs)
        logger.info(f"Added custom model: {name} -> {model_id}")

    def set_model_for_event(self, event_type: str, model_name: str):
        """Set which model to use for a specific event type.

        Args:
            event_type: Type of event (question_generation, answer_generation, etc.)
            model_name: Model name or alias to use
        """
        self.router.set_routing_rule(event_type, model_name)
        logger.info(f"Set {event_type} to use {model_name}")

    def get_available_models(self) -> Dict[str, str]:
        """Get all available models with descriptions."""
        return self.router.get_available_models()

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get performance statistics for all models."""
        return self.router.get_performance_stats()

    async def _generate_vote_initiation(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        custom_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate decision on whether to initiate a vote and against whom."""
        is_spy = player_info.get("role") == "spy"

        system_prompt = self.prompt_manager.get_system_prompt("vote_initiation", is_spy)

        context_with_history = None
        try:
            context_with_history = await self.get_backend_history(
                game_id=game_state.get("game_id")
            )
        except Exception as e:
            logger.info(
                f"Backend history unavailable for vote initiation, using local: {e}"
            )

            if self.history_manager:
                context_with_history = self.history_manager.get_context_for_decision(
                    "vote_analysis", current_player_id=player_info.get("id")
                )

        if not context_with_history:
            context_with_history = "Game Context:\n"
            context_with_history += f"Entity: {player_info.get('entity', 'Unknown')}\n"
            context_with_history += f"Your role: {player_info.get('role', 'unknown')}\n"
            context_with_history += (
                f"Current round: {game_state.get('current_round', 1)}\n"
            )
            context_with_history += (
                f"Game phase: {game_state.get('phase', 'unknown')}\n\n"
            )
            context_with_history += f"Cycle Status: {game_state.get('current_cycle', 1)} of {game_state.get('max_cycles', 5)}\n"

            players = game_state.get("players", [])
            if players:
                context_with_history += "Players in game:\n"
                for p in players:
                    context_with_history += f"- {p.get('name', 'Unknown')})\n"

            context_with_history += "\nNote: No conversation history available yet."

        other_players = [
            p
            for p in game_state.get("players", [])
            if p.get("player_id") != player_info.get("id")
        ]
        player_list = []
        for p in other_players:
            player_list.append(f"{p.get('name', 'Unknown')})")

        available_entities_info = ""
        available_guesses = game_state.get("available_guesses", [])
        if available_guesses:
            available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""

        user_prompt = f"""
=== YOUR IDENTITY ===
Your Player ID: {player_info.get("id", "unknown")}
Your Player Name: {player_info.get("name", "AI Player")}

{available_entities_info}
Current Guess (Spy will only see "Unknown"): {player_info.get("entity", "Unknown")}
{context_with_history}

=== VOTE INITIATION ANALYSIS ===
Current game phase: {game_state.get("phase", "unknown")}
Available players to vote against: {player_list}

Should you call a vote against someone? Analyze the situation and make a decision.
"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        routing_context = self.router.create_routing_context(
            "strategic_analysis",
            is_spy,
            custom_model=custom_model,
            game_phase=game_state.get("phase", "unknown"),
        )

        response = await self.get_completion(
            messages, temperature=1.0, routing_context=routing_context
        )

        if not response.raw_response or not response.raw_response.strip():
            logger.error("Empty response from LLM - cannot generate vote initiation")
            raise ValueError("LLM returned empty response for vote initiation")

        try:
            parsed = extract_json_from_response(
                response.raw_response,
                expected_fields=None,
            )

            if "error" in parsed:
                logger.error(
                    f"Failed to parse vote initiation response: {parsed.get('error', 'Unknown error')}"
                )
                raise ValueError("LLM failed to generate proper vote initiation")

            thinking = parsed.get("thinking", "")
            target_player_id = parsed.get("target_player_id")
            target_player_name = parsed.get("target_player_name")
            should_vote = parsed.get("should_vote", False)
            confidence = parsed.get("confidence", 0.3)

            if thinking:
                logger.info(f"[Vote Initiation] LLM Reasoning: {thinking}")
            logger.info(
                f"[Vote Initiation] Target: {target_player_name} ({target_player_id}), Should Vote: {should_vote}, Confidence: {confidence}"
            )

            return {
                "thinking": thinking,
                "should_call_vote": should_vote,
                "should_vote": should_vote,
                "target_player_id": target_player_id,
                "target_player_name": target_player_name or "Unknown",
                "confidence": confidence,
                "reasoning": thinking,
                "success": True,
            }

        except ValueError:
            raise
        except Exception as e:
            logger.error(
                f"Failed to parse vote initiation JSON: {e}, response: {response.raw_response[:200]}"
            )
            raise ValueError(f"Failed to parse vote initiation JSON: {e}")

    async def _generate_target_selection(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        custom_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate target selection for questioning."""
        is_spy = player_info.get("role") == "spy"

        system_prompt = self.prompt_manager.get_system_prompt(
            "target_selection", is_spy
        )
        system_prompt += """

Analyze each available player and select the best target for questioning.

Respond in JSON format:
{
    "selected_target_id": "player_id",
    "selected_target_name": "player_name",
    "confidence": 0.0-1.0,
    "reasoning": "why you chose this target",
    "player_analysis": {
        "player_id": {"suspicion_level": 0.0-1.0, "reason": "analysis"}
    }
}"""

        available_players = [
            p
            for p in game_state.get("players", [])
            if p.get("id") != player_info.get("id")
        ]

        if not available_players:
            return {
                "action": "no_target",
                "content": "",
                "success": False,
                "reason": "No available targets",
            }

        context_with_history = None
        try:
            context_with_history = await self.get_backend_history(
                game_id=game_state.get("game_id")
            )
        except Exception as e:
            logger.info(
                f"Backend history unavailable for target selection, using local: {e}"
            )

            if self.history_manager:
                context_with_history = self.history_manager.get_context_for_decision(
                    "question_target", current_player_id=player_info.get("id")
                )

        if not context_with_history:
            context_with_history = ""

        available_entities_info = ""
        available_guesses = game_state.get("available_guesses", [])
        if available_guesses:
            if is_spy:
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""
            else:
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""

        user_prompt = f"""
{available_entities_info}{context_with_history}

Available players to question:
{json.dumps([{"id": p["id"], "name": p["name"]} for p in available_players], indent=2)}

Select the best target for questioning based on your strategic goals and the conversation history.
"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        routing_context = self.router.create_routing_context(
            "target_selection", is_spy, custom_model=custom_model
        )

        response = await self.get_completion(
            messages, temperature=1.0, routing_context=routing_context
        )

        if response.is_parseable and response.metadata:
            target_data = response.metadata
        else:
            try:
                target_data = json.loads(response.raw_response)
            except:
                target_data = {
                    "selected_target_id": available_players[0]["id"],
                    "selected_target_name": available_players[0]["name"],
                    "confidence": 0.3,
                    "reasoning": "Random selection due to parsing error",
                }

        return {
            "action": "select_target",
            "target_id": target_data.get("selected_target_id"),
            "target_name": target_data.get("selected_target_name"),
            "confidence": target_data.get("confidence", 0.5),
            "reasoning": target_data.get("reasoning", ""),
            "analysis": target_data.get("player_analysis", {}),
            "success": True,
        }

    async def _generate_strategic_decision(
        self,
        game_state: Dict[str, Any],
        player_info: Dict[str, Any],
        context: Dict[str, Any],
        custom_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate general strategic decision for any situation."""
        is_spy = player_info.get("role") == "spy"

        system_prompt = self.prompt_manager.get_system_prompt(
            "strategic_analysis", is_spy
        )
        system_prompt += """

Analyze the current situation and recommend the best course of action.

Consider all available options:
- Ask a question (specify target and question type)
- Answer pending question
- Call a vote (specify target)
- Guess entity (spy only)
- Skip turn
- Wait/observe

Respond in JSON format:
{
    "recommended_action": "action_type",
    "action_details": {"key": "value"},
    "confidence": 0.0-1.0,
    "reasoning": "strategic explanation",
    "alternative_actions": [{"action": "type", "confidence": 0.0-1.0}]
}"""

        context_with_history = None
        try:
            context_with_history = await self.get_backend_history(
                game_id=game_state.get("game_id")
            )
        except Exception as e:
            logger.info(
                f"Backend history unavailable for strategic decision, using local: {e}"
            )

            if self.history_manager:
                context_with_history = self.history_manager.get_conversation_history()

        if not context_with_history:
            context_with_history = ""

        situation_context = context.get("situation", "")

        available_entities_info = ""
        available_guesses = game_state.get("available_guesses", [])
        if available_guesses:
            if is_spy:
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""
            else:
                available_entities_info = f"""
=== AVAILABLE ENTITIES IN THIS GAME ===
{", ".join(available_guesses)}

"""

        user_prompt = f"""
{available_entities_info}{context_with_history}

Current situation: {situation_context}
Game phase: {game_state.get("phase", "unknown")}
Your role: {player_info.get("role", "unknown")}
Your entity: {player_info.get("entity", "unknown")}

What should you do next? Analyze all options and recommend the best action.
"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        routing_context = self.router.create_routing_context(
            "strategic_analysis",
            is_spy,
            custom_model=custom_model,
            game_phase=game_state.get("phase", "unknown"),
        )

        response = await self.get_completion(
            messages, temperature=1.0, routing_context=routing_context
        )

        if response.is_parseable and response.metadata:
            strategy_data = response.metadata
        else:
            try:
                strategy_data = json.loads(response.raw_response)
            except:
                strategy_data = {
                    "recommended_action": "wait",
                    "confidence": 0.3,
                    "reasoning": "Unable to analyze situation properly",
                }

        return {
            "action": "strategic_decision",
            "recommendation": strategy_data.get("recommended_action", "wait"),
            "details": strategy_data.get("action_details", {}),
            "confidence": strategy_data.get("confidence", 0.5),
            "reasoning": strategy_data.get("reasoning", ""),
            "alternatives": strategy_data.get("alternative_actions", []),
            "success": True,
        }
