"""Terminal-style Textual application for AI SpyFall Bot."""

import asyncio
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import yaml
from config import Config
from textual import on
from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Footer, Header, Input, RichLog, Static

from src.autorun.autorun_manager import AutorunManager
from src.autorun.config_loader import AutorunConfig, load_autorun_configs
from src.game_manager.ai_game_manager import AIGameManager

logger = logging.getLogger(__name__)


class TerminalGameScreen(Screen):
    """Main terminal-style game screen."""

    CSS_PATH = "terminal_app.tcss"

    def __init__(self, game_manager: AIGameManager):
        """Initialize the terminal screen."""
        super().__init__()
        self.game_manager = game_manager
        self.game_manager.set_ui_callback(self.handle_game_event)
        self._autorun_task: Optional[asyncio.Task] = None
        self.ai_types = {}
        self.admin_key: Optional[str] = os.getenv("SPYFALL_ADMIN_KEY")

        self.autorun_manager = AutorunManager(
            game_manager=self.game_manager, ui_callback=self.handle_autorun_event
        )

    def compose(self) -> ComposeResult:
        """Compose the main screen."""
        yield Header(icon="")

        with Container(id="main-container"):
            with Horizontal(id="row-1", classes="row"):
                with Vertical(classes="panel-wrapper"):
                    yield Static("Game Status", classes="panel-title")
                    with Vertical(id="game-status-panel", classes="panel-content"):
                        yield Static("Status: Not connected", id="connection-status")
                        yield Static("Game ID: None", id="game-id-info")
                        yield Static("Players: 0/8", id="player-count")
                        yield Static("Phase: Not Started", id="current-phase")
                        yield Static("Turn: None", id="current-turn")
                        yield Static("Role: Unknown", id="role-info")
                        yield Static("Location: Unknown", id="location-info")

                with Vertical(classes="panel-wrapper"):
                    yield Static("Players in Game", classes="panel-title")
                    yield RichLog(
                        id="player-list-log",
                        auto_scroll=False,
                        max_lines=10,
                        markup=True,
                        highlight=False,
                    )

            with Horizontal(id="row-2", classes="row"):
                with Vertical(classes="panel-wrapper full-width"):
                    yield Static(
                        "Command input",
                        classes="panel-title highlight",
                    )
                    yield Input(
                        placeholder="Type command (try 'help' or 'create 3')...",
                        id="command-input",
                        classes="command-input-box",
                    )
                    yield Static(
                        "create | join | start | players | status | ai-types | autorun | help — type 'help' for all commands",
                        id="command-status",
                    )

            with Horizontal(id="row-3", classes="row"):
                with Vertical(classes="panel-wrapper full-width"):
                    yield Static("Game Log", classes="panel-title")
                    yield RichLog(
                        id="game-log",
                        auto_scroll=True,
                        max_lines=20,
                        markup=True,
                        highlight=False,
                    )

            with Horizontal(id="row-4", classes="row"):
                with Vertical(classes="panel-wrapper full-width"):
                    yield Static(
                        "Quick Help - All Available Commands", classes="panel-title"
                    )
                    yield RichLog(
                        id="help-log",
                        auto_scroll=False,
                        max_lines=30,
                        markup=True,
                        highlight=False,
                    )

        yield Footer()

    def on_mount(self) -> None:
        """Called when screen is mounted."""
        self.log_message("AI SpyFall Bot started!")
        self.log_message(f"Admin Mode: {Config.AI_PLAYER_NAME}")
        self.log_message("You are the game admin/observer - all players are AI")

        self.load_ai_types()

        try:
            self.setup_help()
        except Exception as e:
            logger.error(f"Failed to setup help on mount: {e}")

        self.update_game_status()

    @on(Input.Submitted, "#command-input")
    async def on_command_submitted(self, event: Input.Submitted) -> None:
        """Handle command input."""
        command = event.value.strip()
        if command:
            event.input.value = ""

            self.log_message(
                "> auth [redacted]"
                if command.split()[0].lower() == "auth"
                else f"> {command}"
            )

            await self.process_command(command)

    def load_ai_types(self) -> None:
        """Load AI types from YAML config."""
        try:
            yaml_path = os.path.join(
                os.path.dirname(__file__), "..", "..", "config", "models.yaml"
            )
            with open(yaml_path, "r") as file:
                config = yaml.safe_load(file)

            llm_configs = config.get("llm_configs", {})
            for key, data in llm_configs.items():
                if isinstance(data, dict):
                    description = data.get("description", key)
                    self.ai_types[key] = (
                        description.split(" - ")[0]
                        if " - " in description
                        else description
                    )

        except Exception as e:
            logger.error(f"Failed to load AI types: {e}")
            self.ai_types = {}

    def setup_help(self) -> None:
        """Set up the help panel with available commands."""
        try:
            help_log = self.query_one("#help-log", RichLog)

            help_text = [
                "[bold yellow]ALL AVAILABLE COMMANDS[/bold yellow]",
                "",
                "[bold green]━━━ GAME MANAGEMENT ━━━[/bold green]",
                "[bold]create[/bold] [ai_types...]     Create new AI-only game",
                "[bold]join[/bold] <game_id> [types]  Join existing game + add AI players",
                "[bold]start[/bold]                  Start the current game",
                "[bold]add[/bold] <ai_type>          Add single AI player to current game",
                "",
                "[bold blue]━━━ INFORMATION & STATUS ━━━[/bold blue]",
                "[bold]status[/bold]                 Show detailed game status",
                "[bold]current[/bold]                Show current game ID",
                "[bold]players[/bold]                List all players in game",
                "[bold]ai-types[/bold]               Show available AI bot types",
                "[bold]situation[/bold]              Show current game situation",
                "[bold]logs[/bold]                   Show recent debug logs",
                "",
                "[bold red]━━━ ADMIN COMMANDS ━━━[/bold red]",
                "[bold]auth[/bold] <admin_key>       Set admin authentication key",
                "[bold]assign-spy[/bold] [player]    Assign or clear spy (requires auth)",
                "[bold]assign-location[/bold] [loc]  Assign or clear location (requires auth)",
                "",
                "[bold cyan]━━━ AUTORUN COMMANDS ━━━[/bold cyan]",
                "[bold]autorun[/bold] <yaml_path> [config2] [config3] ...    Start automated game sequence from config(s)",
                "[bold]stop-autorun[/bold]           Stop autorun after current game",
                "[bold]autorun-status[/bold]         Show current autorun progress",
                "",
                "[bold magenta]━━━  UTILITY ━━━[/bold magenta]",
                "[bold]help[/bold]                   Show this help panel",
                "[bold]clear[/bold]                  Clear the game log",
                "",
                "[bold yellow]QUICK START: create 3 → start → watch![/bold yellow]",
                "[bold cyan]AUTORUN: autorun config/normal/en.yaml → watch multiple games![/bold cyan]",
                "[bold red] Use 'auth <key>' before admin commands![/bold red]",
            ]

            help_log.clear()
            for line in help_text:
                help_log.write(line)

        except Exception as e:
            logger.error(f"Failed to setup help: {e}")

            try:
                help_log = self.query_one("#help-log", RichLog)
                help_log.clear()
                help_log.write("ALL 15 COMMANDS:")
                help_log.write("create, join, start, add")
                help_log.write("status, current, players, ai-types, situation, logs")
                help_log.write("auth, assign-spy, assign-location, help, clear")
                logger.info("Fallback help displayed")
            except Exception as fallback_error:
                logger.error(f"Even fallback help failed: {fallback_error}")

    async def process_command(self, command: str) -> None:
        """Process a command."""
        try:
            parts = command.split()
            if not parts:
                return

            cmd = parts[0].lower()
            args = parts[1:]

            if cmd == "create":
                if not args:
                    await self.cmd_create_game()
                elif len(args) == 1 and args[0].isdigit():
                    num_ai = int(args[0])
                    await self.cmd_create_game(num_ai=num_ai)
                else:
                    await self.cmd_create_game(ai_types=args)

            elif cmd == "join":
                if not args:
                    self.log_message("Usage: join <game_id> [ai_types...]")
                    self.log_message("   Examples:")
                    self.log_message("     join abc123 gemma12b llama8b qwen8b")
                    self.log_message("     join xyz789 3  (joins with 3 random AI)")
                    return

                game_id = args[0]
                ai_args = args[1:]

                if not ai_args:
                    self.log_message(f"Must specify AI players to add")
                    self.log_message("   Usage: join <game_id> <ai_types...>")
                    self.log_message("   Example: join abc123 gemma12b llama8b")
                elif len(ai_args) == 1 and ai_args[0].isdigit():
                    num_ai = int(ai_args[0])
                    await self.cmd_join_game(game_id, num_ai=num_ai)
                else:
                    await self.cmd_join_game(game_id, ai_types=ai_args)

            elif cmd == "start":
                await self.cmd_start_game()

            elif cmd == "status":
                self.cmd_show_status()

            elif cmd == "current":
                self.cmd_show_current_game()

            elif cmd == "situation":
                self.log_current_situation()

            elif cmd == "logs":
                self.cmd_show_recent_logs()

            elif cmd == "add":
                ai_type = args[0] if args else "gemma12b"
                await self.cmd_add_ai_player(ai_type)

            elif cmd == "players":
                self.cmd_list_players()

            elif cmd == "ai-types":
                self.cmd_list_ai_types()

            elif cmd == "help":
                self.log_message("Refreshing help panel...")
                self.setup_help()
                self.log_message("Help updated - check Quick Help section below")
                self.log_message("All 15 commands should now be visible")

                await asyncio.sleep(0.1)
                self.refresh()

            elif cmd == "clear":
                game_log = self.query_one("#game-log", RichLog)
                game_log.clear()
                self.log_message("Game log cleared")

            elif cmd == "assign-spy":
                await self.cmd_assign_spy(args)

            elif cmd == "assign-location":
                await self.cmd_assign_location(args)

            elif cmd == "auth":
                self.cmd_set_auth_key(args)

            elif cmd == "autorun":
                if not args:
                    self.log_message(
                        "Usage: autorun <yaml_config_path> [config2] [config3] ..."
                    )
                    self.log_message("   Example: autorun config/autorun_test.yaml")
                    self.log_message(
                        "   Example: autorun config/test1.yaml config/test2.yaml config/test3.yaml"
                    )
                    return
                await self.cmd_autorun(args)

            elif cmd == "stop-autorun":
                self.cmd_stop_autorun()

            elif cmd == "autorun-status":
                self.cmd_autorun_status()

            else:
                self.log_message(
                    f"Unknown command: {cmd}. Type 'help' for available commands."
                )

        except Exception as e:
            self.log_message(f"Command error: {e}")

    async def cmd_create_game(self, num_ai: int = 0, ai_types: list = None) -> None:
        """Create a new game."""
        try:
            if self.game_manager.is_in_game:
                current_game_id = self.game_manager.game_id
                self.log_message(f" WARNING: Already in game {current_game_id}!")
                self.log_message(f" Creating a new game will leave the current one.")
                self.log_message(
                    f" To add more players to current game, use: add <ai_type>"
                )
                self.log_message(
                    f" Are you sure you want to create a new game? (This will proceed)"
                )

            if ai_types:
                invalid_types = [
                    ai_type for ai_type in ai_types if ai_type not in self.ai_types
                ]
                if invalid_types:
                    self.log_message(f"Invalid AI types: {', '.join(invalid_types)}")
                    self.log_message("Use 'ai-types' to see available types")
                    return

                self.log_message(
                    f"Creating NEW game with specific AI types: {', '.join(ai_types)}"
                )
                game_id = await self.game_manager.create_game_with_types(ai_types)
            else:
                if num_ai == 0:
                    num_ai = 3
                self.log_message(
                    f"Creating NEW game with {num_ai} random AI players..."
                )
                game_id = await self.game_manager.create_game(num_ai_players=num_ai)

            self.log_message(f"Created game: {game_id}")
            self.log_message(f"You are now managing game: {game_id}")

            await asyncio.sleep(0.1)
            self.update_game_status()
        except Exception as e:
            self.log_message(f"Failed to create game: {e}")

    async def cmd_join_game(
        self, game_id: str, num_ai: int = 0, ai_types: list = None
    ) -> None:
        """Join an existing game and add AI players."""
        try:
            if self.game_manager.is_in_game:
                current_game_id = self.game_manager.game_id
                self.log_message(f" WARNING: Already in game {current_game_id}!")
                self.log_message(f" Joining a new game will leave the current one.")
                self.log_message(f" This will proceed to join game {game_id}")

            if ai_types:
                invalid_types = [
                    ai_type for ai_type in ai_types if ai_type not in self.ai_types
                ]
                if invalid_types:
                    self.log_message(f"Invalid AI types: {', '.join(invalid_types)}")
                    self.log_message("Use 'ai-types' to see available types")
                    return

                self.log_message(
                    f"Joining game {game_id} with AI types: {', '.join(ai_types)}"
                )
                await self.game_manager.join_game_with_ai_players(game_id, ai_types)
            else:
                if num_ai == 0:
                    num_ai = 3

                ai_type_list = list(self.ai_types)
                selected_types = []
                for i in range(num_ai):
                    selected_types.append(ai_type_list[i % len(ai_type_list)])

                self.log_message(
                    f"Joining game {game_id} with {num_ai} random AI players..."
                )
                self.log_message(f"   Selected types: {', '.join(selected_types)}")
                await self.game_manager.join_game_with_ai_players(
                    game_id, selected_types
                )

            self.log_message(f"Joined game: {game_id}")
            self.log_message(f"You are now observing game: {game_id}")
            self.log_message(f"Added AI players who will play automatically")
            self.log_message(f"Use 'start' to begin the game when ready")

            await asyncio.sleep(0.1)
            self.update_game_status()
        except Exception as e:
            self.log_message(f"Failed to join game: {e}")

    async def cmd_start_game(self) -> None:
        """Start the current game."""
        try:
            if not self.game_manager.is_in_game:
                self.log_message(
                    "Not in a game. Use 'create' or 'join <game_id>' first."
                )
                return

            self.log_message("Starting game...")
            await self.game_manager.start_game()
            self.log_message("Game started!")
            self.log_message("AI players will now play automatically...")

            await asyncio.sleep(0.2)
            self.update_game_status()
        except Exception as e:
            self.log_message(f"Failed to start game: {e}")

    def cmd_show_status(self) -> None:
        """Show detailed game status."""
        if not self.game_manager.is_in_game:
            self.log_message("Status: Not in a game")
            return

        game_state = self.game_manager.game_state

        status_lines = [
            f"Game Status:",
            f"  Game ID: {self.game_manager.game_id}",
            f"  Phase: {self.game_manager.current_phase.replace('_', ' ').title()}",
            f"  Players: {len(game_state.get('players', []))}/8",
            f"  Round: {game_state.get('round', 'N/A')}",
            f"  Role: {self.game_manager.my_role}",
            f"  Location: {self.game_manager.my_location}",
        ]

        current_questioner = game_state.get("current_questioner")
        if current_questioner:
            players = game_state.get("players", [])
            questioner_name = current_questioner
            for player in players:
                if player.get("player_id") == current_questioner:
                    questioner_name = player.get("name", current_questioner)
                    break
            status_lines.append(f"  Current Turn: {questioner_name}")

        location = game_state.get("location")
        if location:
            status_lines.append(f"  Game Location: {location}")

        for line in status_lines:
            self.log_message(line)

    def cmd_show_current_game(self) -> None:
        """Show current game ID."""
        if not self.game_manager.is_in_game:
            self.log_message("Not currently in any game")
            self.log_message("Use 'create' to start a new game")
            return

        game_id = self.game_manager.game_id
        game_state = self.game_manager.game_state

        if game_state:
            num_players = len(game_state.get("players", []))
            phase = self.game_manager.current_phase.replace("_", " ").title()
            self.log_message(f"Current game: {game_id}")
            self.log_message(f"   Players: {num_players}/8")
            self.log_message(f"   Phase: {phase}")
        else:
            self.log_message(f"Current game: {game_id}")
            self.log_message("   Status: Connecting...")

    def cmd_show_recent_logs(self) -> None:
        """Show recent debug logs from file."""
        try:
            import os

            log_file = "ai_bot.log"
            if os.path.exists(log_file):
                self.log_message("Recent debug logs (last 10 lines):")
                with open(log_file, "r") as f:
                    lines = f.readlines()
                    recent_lines = lines[-10:] if len(lines) > 10 else lines
                    for line in recent_lines:
                        clean_line = line.strip()
                        if " - INFO - " in clean_line:
                            msg = clean_line.split(" - INFO - ")[-1]
                            self.log_message(f"{msg}")
                        elif " - WARNING - " in clean_line:
                            msg = clean_line.split(" - WARNING - ")[-1]
                            self.log_message(f" {msg}")
                        elif " - ERROR - " in clean_line:
                            msg = clean_line.split(" - ERROR - ")[-1]
                            self.log_message(f"{msg}")
            else:
                self.log_message("No log file found")
        except Exception as e:
            self.log_message(f"Failed to read logs: {e}")

    async def cmd_add_ai_player(self, ai_type: str) -> None:
        """Add an AI player."""
        try:
            if not self.game_manager.is_in_game:
                self.log_message("Not in a game. Create or join a game first.")
                return

            if ai_type not in self.ai_types:
                self.log_message(
                    f"Unknown AI type: {ai_type}. Use 'ai-types' to see available types."
                )
                return

            self.log_message(f"Adding {self.ai_types[ai_type]}...")
            await self.game_manager.add_single_ai_player(ai_type=ai_type)
            self.log_message("AI player added!")

            await asyncio.sleep(0.1)
            self.update_game_status()
        except Exception as e:
            self.log_message(f"Failed to add AI player: {e}")

    def cmd_list_players(self) -> None:
        """List all players in the game."""
        if not self.game_manager.game_state:
            self.log_message("No game state available")
            return

        players = self.game_manager.game_state.get("players", [])
        if not players:
            self.log_message("No players in game")
            return

        self.log_message("Players:")
        for i, player in enumerate(players, 1):
            name = player.get("name", "Unknown")
            user_type = player.get("user_type", "unknown")
            player_id = player.get("player_id", "")

            model_type = self.extract_model_type(player_id)
            self.log_message(f"   {i}. {name} ({model_type}) - {user_type}")

    def cmd_list_ai_types(self) -> None:
        """List available AI types."""
        if not self.ai_types:
            self.log_message("No AI types available")
            return

        self.log_message("Available AI types:")
        for ai_type, description in self.ai_types.items():
            self.log_message(f"  • {ai_type} - {description}")

    async def cmd_assign_spy(self, args: list) -> None:
        """Admin command: Assign or clear spy assignment."""
        try:
            if not self.admin_key:
                self.log_message("Admin key required! Use: auth <your_admin_key>")
                self.log_message("Example: auth secret123")
                return

            if not self.game_manager.is_in_game:
                self.log_message("Not in a game. Create or join a game first.")
                return

            if not args:
                self.log_message("Clearing spy assignment...")
                await self.game_manager.assign_spy(None, self.admin_key)
                self.log_message("Spy assignment cleared")
            else:
                player_name = " ".join(args)
                player_id = self.find_player_id(player_name)

                if not player_id:
                    self.log_message(f"Player not found: {player_name}")
                    self.log_message("Use 'players' to see available players")
                    return

                player_actual_name = self.get_player_name(player_id)
                self.log_message(f"Assigning {player_actual_name} as spy...")
                await self.game_manager.assign_spy(player_id, self.admin_key)
                self.log_message(f"{player_actual_name} is now the spy!")

        except Exception as e:
            self.log_message(f"Failed to assign spy: {e}")

    async def cmd_assign_location(self, args: list) -> None:
        """Admin command: Assign or clear location."""
        try:
            if not self.admin_key:
                self.log_message("Admin key required! Use: auth <your_admin_key>")
                self.log_message("Example: auth secret123")
                return

            if not self.game_manager.is_in_game:
                self.log_message("Not in a game. Create or join a game first.")
                return

            if not args:
                self.log_message("Clearing location assignment...")
                await self.game_manager.assign_location(None, self.admin_key)
                self.log_message("Location assignment cleared")
            else:
                location = " ".join(args)
                self.log_message(f"Assigning location: {location}")
                await self.game_manager.assign_location(location, self.admin_key)
                self.log_message(f"Location set to: {location}")

        except Exception as e:
            self.log_message(f"Failed to assign location: {e}")

    def cmd_set_auth_key(self, args: list) -> None:
        """Set admin authentication key."""
        if not args:
            self.log_message("Usage: auth <admin_key>")
            self.log_message("Example: auth your_secret_admin_key")
            return

        key = " ".join(args)
        self.admin_key = key
        self.log_message("Admin key set successfully!")
        self.log_message("You can now use admin commands: assign-spy, assign-location")

    async def cmd_autorun(self, yaml_paths: List[str]) -> None:
        """Validate conditions and schedule their model matchups."""
        if self._autorun_task and not self._autorun_task.done():
            self.log_message("Autorun is already running; use stop-autorun first")
            return
        try:
            configs = [cfg for path in yaml_paths for cfg in load_autorun_configs(path)]
            if not configs:
                raise ValueError("Provide at least one condition YAML")
            games = sum(len(cfg.assigned_locations) for cfg in configs)
            self.log_message(f"Loaded {len(configs)} matchups, {games} scheduled games")
            self.log_message("Use stop-autorun to stop after the current game")
            self.autorun_manager.should_stop = False
            self._autorun_task = asyncio.create_task(
                self._run_sequential_autorun(configs)
            )
        except (OSError, ValueError, yaml.YAMLError) as exc:
            self.log_message(f"Invalid experiment configuration: {exc}")

    async def _run_sequential_autorun(self, configs: List[AutorunConfig]) -> None:
        """Run validated matchups in order, respecting stops between games."""
        processed = 0
        for index, config in enumerate(configs, 1):
            if self.autorun_manager.should_stop:
                break
            self.log_message(f"Matchup {index}/{len(configs)}: {config.name}")
            try:
                await self.autorun_manager.start_autorun(config)
                processed += 1
            except Exception as exc:
                self.log_message(f"Matchup failed: {exc}")
                logger.exception("Autorun failed for %s", config.name)
            if index < len(configs) and not self.autorun_manager.should_stop:
                await asyncio.sleep(3)
        self.log_message(
            f"Autorun finished: processed {processed}/{len(configs)} matchups"
        )

    def cmd_stop_autorun(self) -> None:
        """Stop the current game sequence and all queued matchups."""
        if not self._autorun_task or self._autorun_task.done():
            self.log_message("Autorun is not currently running")
            return
        self.autorun_manager.should_stop = True
        self.log_message("Stopping autorun after the current game...")

    def cmd_autorun_status(self) -> None:
        """Show autorun status."""
        status = self.autorun_manager.get_status()

        if not status["running"]:
            self.log_message("Autorun Status: Not Running")
            return

        self.log_message("Autorun Status:")
        self.log_message(
            f"   Current Game: {status['current_game']}/{status['total_games']}"
        )
        self.log_message(f"   Location: {status['current_location']}")
        self.log_message(f"   Completed: {status['completed']}")
        self.log_message(f"   Skipped: {status['skipped']}")
        self.log_message(f"   Elapsed: {status['elapsed_seconds']:.1f}s")

    def handle_autorun_event(self, event_type: str, data: Any) -> None:
        """Handle autorun events."""
        try:
            if event_type == "autorun_started":
                self.log_message("=" * 60)
                self.log_message("AUTORUN STARTED")
                self.log_message(f"   Total locations: {data['total_locations']}")
                self.log_message(f"   Players: {', '.join(data['players'])}")
                self.log_message(f"   Spy index: {data['spy_idx']}")
                self.log_message("=" * 60)

            elif event_type == "autorun_game_starting":
                self.log_message("")
                self.log_message("=" * 60)
                self.log_message(
                    f"Starting Game {data['game_number']}/{data['total_games']}"
                )
                self.log_message(f"Location: {data['location']}")
                self.log_message("=" * 60)

            elif event_type == "autorun_buffer":
                self.log_message(
                    f"Waiting {data['seconds']} seconds before next game..."
                )

            elif event_type == "autorun_game_error":
                self.log_message(
                    f"Game error for location '{data['location']}': {data['error']}"
                )
                self.log_message("Skipping to next location...")

            elif event_type == "autorun_complete":
                self.log_message("")
                self.log_message("=" * 60)
                self.log_message("AUTORUN COMPLETE!")
                self.log_message(f"   Games completed: {data['completed']}")
                self.log_message(f"   Games skipped: {data['skipped']}")
                self.log_message(f"   Total duration: {data['duration_seconds']:.1f}s")
                self.log_message("=" * 60)

            elif event_type == "autorun_stopped":
                self.log_message("")
                self.log_message("Autorun stopped by user")
                self.log_message(
                    f"   Completed: {data['completed']}, Skipped: {data['skipped']}"
                )

            elif event_type == "autorun_error":
                self.log_message(f"Autorun error: {data['error']}")

        except Exception as e:
            logger.error(f"Error handling autorun event: {e}")

    def extract_model_type(self, player_id: str) -> str:
        """Resolve model aliases from generated player IDs."""
        for alias in sorted(self.ai_types, key=len, reverse=True):
            if player_id.startswith(alias + "_"):
                return alias
        return "ai"

    def find_player_id(self, player_name: str) -> Optional[str]:
        """Find a player ID by name or partial name match."""
        if not self.game_manager.game_state:
            return None

        players = self.game_manager.game_state.get("players", [])
        player_name = player_name.lower()

        for player in players:
            if player.get("name", "").lower() == player_name:
                return player.get("player_id")

        for player in players:
            if player_name in player.get("name", "").lower():
                return player.get("player_id")

        return None

    def handle_game_event(self, event_type: str, data: Any) -> None:
        """Handle game events from the game manager."""
        try:
            if event_type == "joined_game":
                self.update_game_status()
                self.log_message(f"Joined game {data['game_id']}")

            elif event_type == "game_state_updated":
                self.update_game_status()

            elif event_type == "game_event":
                self.handle_websocket_event(data)

        except Exception as e:
            logger.error(f"Error handling game event: {e}")

    def handle_websocket_event(self, event_data: Dict[str, Any]) -> None:
        """Handle WebSocket events for display."""
        event_type = event_data.get("type", "unknown")
        timestamp = datetime.now().strftime("%H:%M:%S")

        if event_type == "spy_skip_guess":
            phase = event_data.get("phase", "next phase")
            phase_display = phase.replace("_", " ").title()
            self.log_message(f"[{timestamp}] Spy skipped location guess")
            self.log_message(f"[{timestamp}] Moving to {phase_display}")
        if event_type == "question_asked":
            questioner = event_data.get("questioner_name", "Unknown")
            target = event_data.get("target_name", "Unknown")
            question = event_data.get("question_text", "")
            self.log_message(f"[{timestamp}] {questioner} asks {target}: {question}")

        elif event_type == "question_answered":
            answerer = event_data.get("answerer_name", "Unknown")
            answer = event_data.get("answer_text", "")
            self.log_message(f"[{timestamp}] {answerer}: {answer}")

        elif event_type == "timer_start":
            phase = event_data.get("phase", "unknown")
            duration = event_data.get("duration", 0)
            phase_display = phase.replace("_", " ").title()
            self.log_message(
                f"[{timestamp}] Phase: {phase_display} (Duration: {duration}s)"
            )

        elif event_type == "timer_warning":
            phase = event_data.get("phase", "unknown")
            time_left = event_data.get("time_left", 0)
            phase_display = phase.replace("_", " ").title()
            self.log_message(
                f"[{timestamp}] Warning: {time_left}s left in {phase_display} phase"
            )

        elif event_type == "vote_called":
            caller = event_data.get("caller", "Unknown")
            accused = event_data.get("accused", "Unknown")
            reason = event_data.get("reason", "")
            self.log_message(f"[{timestamp}] {caller} calls vote against {accused}!")
            if reason:
                self.log_message(f"[{timestamp}] Reason: {reason}")
            self.log_message(f"[{timestamp}] All players must vote now...")

        elif event_type == "vote_cast":
            voter = event_data.get("voter_name", "Unknown")

            target = event_data.get("target_name", "UNKNOWN")
            cycle = event_data.get("cycle", "")
            cycle_info = f" (Cycle {cycle})" if cycle else ""
            self.log_message(f"[{timestamp}] {voter} voted for {target}{cycle_info}")

            logger.debug(f"Vote event data: {event_data}")

        elif event_type == "round_started":
            round_num = event_data.get("round", 1)
            location = event_data.get("location", "Unknown")
            self.log_message(f"[{timestamp}] Round {round_num} started!")
            self.log_message(f"[{timestamp}] Location: {location}")

        elif event_type == "game_started":
            round_num = event_data.get("round", 1)
            location = event_data.get("location", "Unknown Location")
            self.log_message(f"[{timestamp}] Game started! Round {round_num}")
            self.log_message(f"[{timestamp}] Location: {location}")
            self.log_current_situation()

        elif event_type == "turn_changed":
            current_questioner = event_data.get("current_questioner")
            if current_questioner:
                questioner_name = self.get_player_name(current_questioner)
                self.log_message(f"[{timestamp}] Turn passed to {questioner_name}")

        elif event_type == "spy_guessed":
            result_data = event_data.get("result", {})
            spy_wins = result_data.get("spy_wins", False)
            message = result_data.get("message", "")
            spy_name = result_data.get("spy", "Unknown Spy")
            correct_location = result_data.get("correct_location", "Unknown")

            if spy_wins:
                self.log_message(f"[{timestamp}] SPY GUESS SUCCESS!")
                self.log_message(
                    f"[{timestamp}] {spy_name} correctly guessed: {correct_location}"
                )
                self.log_message(f"[{timestamp}] The spy wins!")
            else:
                self.log_message(f"[{timestamp}] SPY GUESS FAILED!")
                self.log_message(f"[{timestamp}] {message}")
                self.log_message(f"[{timestamp}] Non-spies win!")

        elif event_type == "spy_guess_skipped":
            phase = event_data.get("phase", "next phase")
            phase_display = phase.replace("_", " ").title()
            self.log_message(f"[{timestamp}] Spy skipped location guess")
            self.log_message(f"[{timestamp}] Moving to {phase_display}")

        elif event_type == "game_ended":
            winner = event_data.get("winning_team", "Unknown")
            reason = event_data.get("message", "")
            self.log_message(f"[{timestamp}] Game ended! Winner: {winner}")
            if reason:
                self.log_message(f"[{timestamp}] Reason: {reason}")

        elif event_type == "spy_made_guess":
            correct_location = event_data.get("correct_location")
            spy_guess = event_data.get("guess", "Unknown")
            is_correct = correct_location == spy_guess
            result = "Correct!" if is_correct else "Wrong!"
            self.log_message(
                f"[{timestamp}] Spy guesses location: {spy_guess} - {result}"
            )

        elif event_type == "timer_warning":
            phase = event_data.get("phase", "unknown")
            remaining = event_data.get("remaining_time", 0)
            phase_display = phase.replace("_", " ").title()
            self.log_message(
                f"[{timestamp}] Warning: {remaining}s remaining in {phase_display}"
            )

        elif event_type == "timer_end":
            phase = event_data.get("phase", "unknown")
            phase_display = phase.replace("_", " ").title()
            self.log_message(
                f"[{timestamp}] Time's up for {phase_display}! Moving to next phase..."
            )

        elif event_type == "timer_cancelled":
            phase = event_data.get("phase", "unknown")
            phase_display = phase.replace("_", " ").title()
            self.log_message(f"[{timestamp}] Ongoing Timer cancelled")

        elif event_type == "turn_skipped":
            player = event_data.get("player", "Unknown")
            reason = event_data.get("reason", "timeout")
            self.log_message(f"[{timestamp}] {player}'s turn skipped ({reason})")

        elif event_type == "auto_skip_turn":
            self.log_message(f"[{timestamp}] Turn automatically skipped due to timeout")

        elif event_type == "vote_no_majority":
            self.log_message(f"[{timestamp}] No majority reached in vote")
            self.log_message(f"[{timestamp}] Next cycle: {event_data.get('cycle', -1)}")
        elif event_type == "structured_votes_tallied":
            result = event_data.get("results") or event_data.get("result", {})
            vote_breakdown = event_data.get("vote_breakdown", {})
            self.log_message(f"[{timestamp}] Structured votes tallied:")
            for target, votes in vote_breakdown.items():
                self.log_message(f"   • {target}: {votes} votes")

        elif event_type == "vote_failed":
            reason = event_data.get("reason", "Not enough votes")
            self.log_message(f"[{timestamp}] Vote failed: {reason}")

        else:
            if event_type != "heartbeat":
                self.log_message(f"[{timestamp}] {event_type}")

        self.update_game_status()

    def get_player_name(self, player_id: str) -> str:
        """Get player name from player ID."""
        if not self.game_manager.game_state:
            return player_id

        players = self.game_manager.game_state.get("players", [])
        for player in players:
            if player.get("player_id") == player_id:
                return player.get("name", player_id)
        return player_id

    def log_current_situation(self) -> None:
        """Log the current game situation."""
        if not self.game_manager.game_state:
            return

        game_state = self.game_manager.game_state
        phase = game_state.get("phase", "unknown")
        timestamp = datetime.now().strftime("%H:%M:%S")

        if phase == "waiting_for_players":
            players_count = len(game_state.get("players", []))
            self.log_message(
                f"[{timestamp}] Waiting for players ({players_count}/3 minimum)"
            )

        elif phase == "player_question":
            current_questioner = game_state.get("current_questioner")
            if current_questioner:
                questioner_name = self.get_player_name(current_questioner)
                round_num = game_state.get("round", 1)
                self.log_message(
                    f"[{timestamp}] Round {round_num}: {questioner_name}'s turn to ask"
                )

        elif phase == "voting":
            self.log_message(f"[{timestamp}] Voting in progress...")

        elif phase == "game_over":
            winner = game_state.get("winner", "Unknown")
            self.log_message(f"[{timestamp}] Game over - Winner: {winner}")

        else:
            phase_display = phase.replace("_", " ").title()
            self.log_message(f"[{timestamp}] Current phase: {phase_display}")

    def update_game_status(self) -> None:
        """Update all status displays."""
        try:
            connection_widget = self.query_one("#connection-status", Static)
            if self.game_manager.is_in_game:
                connection_widget.update("Status: Connected")
            else:
                connection_widget.update("Status: Not connected")

            game_id_widget = self.query_one("#game-id-info", Static)
            game_id = self.game_manager.game_id or "None"
            game_id_widget.update(f"Game ID: {game_id}")

            player_count_widget = self.query_one("#player-count", Static)
            if self.game_manager.game_state:
                num_players = len(self.game_manager.game_state.get("players", []))
                player_count_widget.update(f"Players: {num_players}/8")
            else:
                player_count_widget.update("Players: 0/8")

            phase_widget = self.query_one("#current-phase", Static)
            turn_widget = self.query_one("#current-turn", Static)

            if self.game_manager.game_state:
                phase = self.game_manager.current_phase
                game_state = self.game_manager.game_state

                if phase == "waiting_for_players":
                    players_count = len(game_state.get("players", []))
                    phase_widget.update(
                        f"Phase: Waiting for players ({players_count}/3)"
                    )
                    turn_widget.update("Turn: Game not started")

                elif phase == "player_question":
                    round_num = game_state.get("round", 1)
                    phase_widget.update(f"Phase: Round {round_num} - Questions")

                    current_questioner = game_state.get("current_questioner")
                    if current_questioner:
                        questioner_name = self.get_player_name(current_questioner)
                        ai_type = self.extract_model_type(current_questioner)
                        turn_widget.update(
                            f"Turn: {questioner_name} ({ai_type}) asking"
                        )
                    else:
                        turn_widget.update("Turn: Waiting for questioner")

                elif phase == "voting":
                    phase_widget.update("Phase: Voting in progress")
                    accused = game_state.get("accused_player")
                    if accused:
                        accused_name = self.get_player_name(accused)
                        turn_widget.update(f"Voting: Against {accused_name}")
                    else:
                        turn_widget.update("Voting: In progress")

                elif phase == "game_over":
                    winner = game_state.get("winner", "Unknown")
                    phase_widget.update("Phase: Game Over")
                    turn_widget.update(f"Winner: {winner}")

                else:
                    phase_display = phase.replace("_", " ").title()
                    phase_widget.update(f"Phase: {phase_display}")

                    current_questioner = game_state.get("current_questioner")
                    if current_questioner:
                        questioner_name = self.get_player_name(current_questioner)
                        turn_widget.update(f"Turn: {questioner_name}")
                    else:
                        turn_widget.update("Turn: None")
            else:
                phase_widget.update("Phase: Not Started")
                turn_widget.update("Turn: None")

            role_widget = self.query_one("#role-info", Static)
            location_widget = self.query_one("#location-info", Static)

            role = self.game_manager.my_role
            location = self.game_manager.my_location

            role_widget.update(f"Role: {role}")
            location_widget.update(f"Location: {location}")

            self.update_player_list_panel()

        except Exception as e:
            logger.error(f"Failed to update game status: {e}")

    def update_player_list_panel(self) -> None:
        """Update the player list panel with current players and roles."""
        try:
            player_list_log = self.query_one("#player-list-log", RichLog)
            player_list_log.clear()

            if not self.game_manager.game_state:
                player_list_log.write("[dim]No game state available[/dim]")
                return

            players = self.game_manager.game_state.get("players", [])
            if not players:
                player_list_log.write("[dim]No players in game yet[/dim]")
                return

            spy_id = self.game_manager.game_state.get("spy_id")
            location = self.game_manager.game_state.get("location")
            current_questioner = self.game_manager.game_state.get("current_questioner")
            phase = self.game_manager.current_phase

            if location:
                player_list_log.write(f"[bold cyan]Location: {location}[/bold cyan]")
                player_list_log.write("")

            if spy_id:
                player_list_log.write("[bold yellow]ROLES REVEALED:[/bold yellow]")
            else:
                player_list_log.write("[dim]Game not started yet - roles unknown[/dim]")
            player_list_log.write("")

            for i, player in enumerate(players, 1):
                player_id = player.get("player_id", "")
                name = player.get("name", "Unknown")

                model_type = self.extract_model_type(player_id)
                model_type = model_type.upper()[:8]

                role_str = ""
                role_icon = ""
                if spy_id:
                    if player_id == spy_id:
                        role_str = " [bold red on black] SPY [/bold red on black]"
                        role_icon = "[red][/red]"
                    else:
                        role_str = " [bold green]Civilian[/bold green]"
                        role_icon = "[green][/green]"

                turn_indicator = ""
                if current_questioner == player_id and phase in [
                    "player_question",
                    "player_answer",
                ]:
                    turn_indicator = "[yellow]▶[/yellow] "

                player_line = f"{turn_indicator}{role_icon} [bold]{name}[/bold] [dim]({model_type})[/dim]{role_str}"
                player_list_log.write(player_line)

            player_list_log.write("")
            player_list_log.write(f"[dim]Total: {len(players)} players[/dim]")

        except Exception as e:
            logger.error(f"Failed to update player list panel: {e}")

    def log_message(self, message: str) -> None:
        """Add a message to the game log."""
        try:
            from rich.markup import escape

            log_widget = self.query_one("#game-log", RichLog)
            # Escape Rich markup to prevent parsing issues with brackets
            escaped_message = escape(message)
            log_widget.write(escaped_message)
        except Exception as e:
            logger.error(f"Failed to log message: {e}")


class AISpyFallTerminalApp(App):
    """Main terminal-style Textual application."""

    TITLE = "Multicultural Spyfall"
    SUB_TITLE = "LLM social deduction · Research console"

    def __init__(self):
        """Initialize the application."""
        super().__init__()
        self.game_manager = AIGameManager()

    async def on_mount(self) -> None:
        """Called when app is mounted."""

        await self.game_manager.start()

        await self.push_screen(TerminalGameScreen(self.game_manager))

    async def on_unmount(self) -> None:
        """Called when app is unmounted."""

        await self.game_manager.stop()


async def run_terminal_app():
    """Run the Terminal Textual application."""
    app = AISpyFallTerminalApp()
    await app.run_async()


if __name__ == "__main__":
    asyncio.run(run_terminal_app())
