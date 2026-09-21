"""Discord SpyFall Bot - Main bot implementation."""

import asyncio
import logging
import time
from typing import Any, Dict, Optional

import discord
from api_client import FastAPIClient
from cogs.game_commands import GameCommands
from cogs.timer_handler import TimerHandler
from config import Config
from discord.ext import commands
from game_manager import DiscordGameManager
from websocket_client import WebSocketManager

logging.basicConfig(
    level=getattr(logging, Config.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class SpyFallBot(commands.Bot):
    """Discord bot for SpyFall game integration."""

    def __init__(self):
        """Initialize the SpyFall bot."""
        Config.validate()

        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        intents.guild_messages = True

        super().__init__(
            command_prefix=Config.COMMAND_PREFIX,
            intents=intents,
            description="SpyFall game bot with timer integration",
        )

        self.api_client = FastAPIClient()
        self.websocket_manager = WebSocketManager()
        self.game_manager = DiscordGameManager()

        self.is_ready = False

        self.active_timers: Dict[str, Dict[str, Any]] = {}

    async def setup_hook(self):
        """Setup hook called when bot is starting up."""
        logger.info("Setting up SpyFall bot...")

        await self.api_client.start()

        try:
            health = await self.api_client.health_check()
            logger.info(f"FastAPI backend connected: {health}")
        except Exception as e:
            logger.error(f"Failed to connect to FastAPI backend: {e}")
            raise

        await self.add_cog(GameCommands(self))
        await self.add_cog(TimerHandler(self))

        logger.info("SpyFall bot setup complete")

    async def on_ready(self):
        """Called when bot is ready and connected to Discord."""
        self.is_ready = True
        logger.info(f"Bot is ready! Logged in as {self.user} (ID: {self.user.id})")
        logger.info(f"Connected to {len(self.guilds)} guilds")

        await self.change_presence(
            activity=discord.Game(name="SpyFall | !spyfall help")
        )

    async def on_command_error(
        self, ctx: commands.Context, error: commands.CommandError
    ):
        """Handle command errors."""
        if isinstance(error, commands.CommandNotFound):
            return

        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"❌ Missing required argument: `{error.param.name}`")

        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"❌ Invalid argument: {error}")

        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(
                f"⏰ Command on cooldown. Try again in {error.retry_after:.1f} seconds"
            )

        elif isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ You don't have permission to use this command")

        else:
            logger.error(f"Unhandled command error: {error}", exc_info=error)
            await ctx.send("❌ An unexpected error occurred. Please try again later.")

    async def handle_game_event(self, game_id: str, event_data: Dict[str, Any]):
        """Handle WebSocket game events from FastAPI backend.

        Args:
            game_id: The game ID
            event_data: Event data from WebSocket
        """
        try:
            session = self.game_manager.get_game_by_id(game_id)
            if not session:
                logger.warning(f"Received event for unknown game: {game_id}")
                return

            channel = self.get_channel(session.channel_id)
            if not channel:
                logger.warning(
                    f"Channel {session.channel_id} not found for game {game_id}"
                )
                return

            event_type = event_data.get("type")

            if event_type == "timer_start":
                await self._handle_timer_start(game_id, channel, event_data)

            elif event_type == "timer_warning":
                await self._handle_timer_warning(channel, event_data)

            elif event_type == "timer_expired":
                await self._handle_timer_expired(game_id, channel, event_data)

            elif event_type == "timer_end":
                await self._handle_timer_expired(game_id, channel, event_data)

            elif event_type == "game_started":
                await self._handle_game_started(channel, event_data)

            elif event_type == "player_joined":
                await self._handle_player_joined(channel, event_data)

            elif event_type == "question_asked":
                await self._handle_question_asked(channel, event_data)

            elif event_type == "question_answered":
                await self._handle_question_answered(channel, event_data)

            elif event_type == "vote_called":
                await self._handle_vote_called(channel, event_data)

            elif event_type == "vote_cast":
                await self._handle_vote_cast(channel, event_data)

            elif event_type == "votes_tallied":
                await self._handle_votes_tallied(channel, event_data)

            elif event_type == "structured_votes_tallied":
                await self._handle_structured_votes_tallied(channel, event_data)

            elif event_type == "spy_guessed":
                await self._handle_spy_guessed(channel, event_data)

            elif event_type == "spy_made_guess":
                await self._handle_spy_guessed(channel, event_data)

            elif event_type == "auto_phase_transition":
                await self._handle_auto_phase_transition(channel, event_data)

            elif event_type == "phase_transition":
                await self._handle_phase_transition(channel, event_data)

            elif event_type == "phase_changed":
                await self._handle_phase_changed(channel, event_data)

            elif event_type == "player_left":
                await self._handle_player_left(channel, event_data)

            elif event_type == "game_ended":
                await self._handle_game_ended(game_id, channel, event_data)

            elif event_type == "auto_vote_tally":
                await self._handle_auto_vote_tally(channel, event_data)

            elif event_type == "spy_timeout":
                await self._handle_spy_timeout(channel, event_data)

            elif event_type == "timeout_spy_guess":
                await self._handle_spy_timeout(channel, event_data)

            elif event_type == "vote_failed":
                await self._handle_vote_failed(channel, event_data)

            elif event_type == "vote_no_majority":
                await self._handle_vote_failed(channel, event_data)

            elif event_type == "auto_skip_turn":
                await self._handle_auto_skip_turn(channel, event_data)

            elif event_type == "turn_skipped":
                await self._handle_turn_skipped(channel, event_data)

            elif event_type == "spy_guess_skipped":
                await self._handle_spy_guess_skipped(channel, event_data)

            elif event_type == "spy_skip_guess":
                await self._handle_spy_guess_skipped(channel, event_data)

            elif event_type == "surrender":
                await self._handle_surrender(channel, event_data)

            elif event_type == "timeout_question":
                await self._handle_timeout_question(channel, event_data)

            elif event_type == "timeout_answer":
                await self._handle_timeout_answer(channel, event_data)

            elif event_type == "timer_cancelled":
                await self._handle_timer_cancelled(game_id, channel, event_data)

            else:
                logger.debug(f"Unhandled event type: {event_type}")

        except Exception as e:
            logger.error(f"Error handling game event: {e}", exc_info=e)

    def _format_player_mention(self, player_id: Optional[str], player_name: str) -> str:
        """Format a player reference as either a Discord mention or a bold name.

        Args:
            player_id: The player's ID (Discord user ID or AI player ID)
            player_name: The player's display name

        Returns:
            Formatted string - Discord mention for users, bold name for AI players
        """
        if not player_id:
            return f"**{player_name}**"

        try:
            if player_id.isdigit() and len(player_id) >= 17:
                return f"<@{player_id}>"
        except (AttributeError, TypeError):
            pass

        return f"**{player_name}**"

    async def _start_dynamic_timer(
        self,
        game_id: str,
        channel: discord.TextChannel,
        message: discord.Message,
        phase: str,
        duration: int,
        start_time: float,
        current_questioner_id: Optional[str] = None,
        current_questioner_name: Optional[str] = None,
    ):
        """Start a dynamic timer that updates every second."""
        timer_info = {
            "channel": channel,
            "message": message,
            "phase": phase,
            "duration": duration,
            "start_time": start_time,
            "current_questioner_id": current_questioner_id,
            "current_questioner_name": current_questioner_name,
            "task": None,
        }

        self.active_timers[game_id] = timer_info

        timer_info["task"] = asyncio.create_task(self._update_timer_embed(game_id))

    async def _update_timer_embed(self, game_id: str):
        """Continuously update the timer embed every second."""
        try:
            timer_info = self.active_timers.get(game_id)
            if not timer_info:
                return

            channel = timer_info["channel"]
            message = timer_info["message"]
            phase = timer_info["phase"]
            duration = timer_info["duration"]
            start_time = timer_info["start_time"]
            current_questioner_id = timer_info.get("current_questioner_id")
            current_questioner_name = timer_info.get("current_questioner_name")

            while game_id in self.active_timers:
                current_time = time.time()
                elapsed = current_time - start_time
                remaining = max(0, duration - int(elapsed))

                if remaining <= 0:
                    break

                embed = discord.Embed(
                    title="⏰ Timer Active",
                    description=f"**{phase}** phase\n⏱️ Time remaining: **{remaining}** seconds",
                    color=(
                        discord.Color.blue()
                        if remaining > 10
                        else (
                            discord.Color.orange()
                            if remaining > 5
                            else discord.Color.red()
                        )
                    ),
                )

                phase_lower = phase.lower()
                if (
                    "question" in phase_lower or "round robin" in phase_lower
                ) and current_questioner_id:
                    player_ref = self._format_player_mention(
                        current_questioner_id, current_questioner_name or "Unknown"
                    )
                    embed.add_field(
                        name="🎯 Current Turn",
                        value=f"{player_ref} should ask a question!",
                        inline=False,
                    )
                elif "question" in phase_lower and not current_questioner_id:
                    embed.add_field(
                        name="🎯 Current Turn",
                        value="Waiting for current player to ask a question...",
                        inline=False,
                    )
                elif "vote" in phase_lower or "accusation" in phase_lower:
                    embed.add_field(
                        name="🗳️ Voting Commands",
                        value="🗳️ `!vote @player` - Vote to accuse someone\n⏭️ `!vote skip` - Skip your vote\n📊 `!spyfall state` - Check voting status",
                        inline=False,
                    )
                elif "spy" in phase_lower and "guess" in phase_lower:
                    embed.add_field(
                        name="🔍 Spy Decision",
                        value="The spy should decide whether to guess the location!",
                        inline=False,
                    )

                progress_length = 20
                filled_length = int(progress_length * (duration - remaining) / duration)
                progress_bar = "█" * filled_length + "░" * (
                    progress_length - filled_length
                )
                embed.add_field(
                    name="Progress",
                    value=f"`{progress_bar}` {duration - remaining}/{duration}s",
                    inline=False,
                )

                try:
                    await message.edit(embed=embed)
                except discord.NotFound:
                    logger.info(
                        f"Timer message deleted for game {game_id}, stopping updates"
                    )
                    break
                except discord.HTTPException as e:
                    logger.warning(f"Failed to update timer for game {game_id}: {e}")

                    if "rate limited" in str(e).lower():
                        await asyncio.sleep(2)
                except Exception as e:
                    logger.error(
                        f"Unexpected error updating timer for game {game_id}: {e}"
                    )
                    break

                await asyncio.sleep(1)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error updating timer embed for game {game_id}: {e}")
        finally:
            if game_id in self.active_timers:
                del self.active_timers[game_id]

    def _stop_dynamic_timer(self, game_id: str):
        """Stop the dynamic timer for a game."""
        timer_info = self.active_timers.get(game_id)
        if timer_info and timer_info.get("task"):
            timer_info["task"].cancel()
        if game_id in self.active_timers:
            del self.active_timers[game_id]

    async def _handle_timer_start(
        self, game_id: str, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle timer start event with dynamic timer."""
        phase = event_data.get("phase", "").replace("_", " ").title()
        duration = event_data.get("duration", 0)

        current_questioner_id = None
        current_questioner_name = None

        session = self.game_manager.get_game_by_id(game_id)
        if session:
            try:
                game_state = await self.api_client.get_game_state(game_id)
                permissions = game_state.get("permissions", {})
                waiting_for = permissions.get("waiting_for", "")

                current_questioner_name = permissions.get("current_questioner")
                current_answerer_name = permissions.get("current_answerer")

                if current_questioner_name:
                    current_questioner_name = current_questioner_name

                    for player in game_state.get("players", []):
                        if player.get("name") == current_questioner_name:
                            current_questioner_id = player.get("player_id")
                            break

                if current_answerer_name:
                    current_answerer_name = current_answerer_name

                    for player in game_state.get("players", []):
                        if player.get("name") == current_answerer_name:
                            current_questioner_id = player.get("player_id")
                            current_questioner_name = current_answerer_name
                            break

            except Exception as e:
                logger.warning(f"Could not get current questioner for timer: {e}")

        self._stop_dynamic_timer(game_id)

        embed = discord.Embed(
            title="⏰ Timer Started",
            description=f"**{phase}** phase has begun!\n⏱️ Time remaining: **{duration}** seconds",
            color=discord.Color.blue(),
        )

        phase_lower = phase.lower()
        if (
            "question" in phase_lower or "round robin" in phase_lower
        ) and current_questioner_id:
            player_ref = self._format_player_mention(
                current_questioner_id, current_questioner_name or "Unknown"
            )
            embed.add_field(
                name="🎯 Current Turn",
                value=f"{player_ref} should ask a question!",
                inline=False,
            )
        elif "question" in phase_lower and not current_questioner_id:
            embed.add_field(
                name="🎯 Current Turn",
                value="Waiting for current player to ask a question...",
                inline=False,
            )
        elif "vote" in phase_lower or "accusation" in phase_lower:
            embed.add_field(
                name="🗳️ Voting Commands",
                value="🗳️ `!vote @player` - Vote to accuse someone\n⏭️ `!vote skip` - Skip your vote\n📊 `!spyfall state` - Check voting status",
                inline=False,
            )
            embed.color = discord.Color.red()
        elif "spy" in phase_lower and "guess" in phase_lower:
            embed.add_field(
                name="🔍 Spy Decision",
                value="The spy should decide whether to guess the location!",
                inline=False,
            )
            embed.color = discord.Color.purple()

        progress_bar = "░" * 20
        embed.add_field(
            name="Progress",
            value=f"`{progress_bar}` 0/{duration}s",
            inline=False,
        )

        message = await channel.send(embed=embed)

        start_time = time.time()
        await self._start_dynamic_timer(
            game_id=game_id,
            channel=channel,
            message=message,
            phase=phase,
            duration=duration,
            start_time=start_time,
            current_questioner_id=current_questioner_id,
            current_questioner_name=current_questioner_name,
        )

    async def _handle_timer_warning(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle timer warning event."""
        remaining = event_data.get("time_left", 0)
        phase = event_data.get("phase", "").replace("_", " ")

        embed = discord.Embed(
            title="⚠️ Time Warning",
            description=f"**{remaining} seconds** remaining in {phase} phase!",
            color=discord.Color.orange(),
        )
        await channel.send(embed=embed)

    async def _handle_timer_expired(
        self, game_id: str, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle timer expired event."""
        phase = event_data.get("phase", "").replace("_", " ").title()

        self._stop_dynamic_timer(game_id)

        embed = discord.Embed(
            title="⏰ Time's Up!",
            description=f"**{phase}** phase has ended.",
            color=discord.Color.red(),
        )
        await channel.send(embed=embed)

    async def _handle_game_started(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle game started event."""
        round_num = event_data.get("round", 1)
        first_questioner_id = event_data.get("first_questioner_id")
        first_questioner_name = event_data.get("first_questioner_name", "Unknown")

        embed = discord.Embed(
            title="🎮 Game Started!",
            description=f"Round {round_num} has begun!",
            color=discord.Color.green(),
        )

        if first_questioner_id:
            first_questioner_mention = self._format_player_mention(
                first_questioner_id, first_questioner_name
            )
            embed.add_field(
                name="First Questioner",
                value=f"{first_questioner_mention} starts asking questions!",
                inline=False,
            )

        await channel.send(embed=embed)

    async def _handle_player_joined(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle player joined event."""
        player_data = event_data.get("player", {})
        name = player_data.get("name", "Unknown")
        user_type = player_data.get("user_type", "")

        if user_type == "ai_user":
            embed = discord.Embed(
                title="🤖 AI Player Joined",
                description=f"**{name}** (AI) has joined the game!",
                color=discord.Color.purple(),
            )
        else:
            embed = discord.Embed(
                title="👋 Player Joined",
                description=f"**{name}** has joined the game!",
                color=discord.Color.green(),
            )

        await channel.send(embed=embed)

    async def _handle_question_asked(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle question asked event."""
        questioner_id = event_data.get("questioner_id")
        target_id = event_data.get("target_id")
        question = event_data.get("question_text")
        questioner_name = event_data.get("questioner_name", "Unknown")
        target_name = event_data.get("target_name", "Unknown")
        phase = event_data.get("phase", "").replace("_", " ").title()

        questioner_mention = self._format_player_mention(questioner_id, questioner_name)
        target_mention = self._format_player_mention(target_id, target_name)

        embed = discord.Embed(
            title="❓ Question Asked",
            description=f"{questioner_mention} asks {target_mention}:\n\n*{question}*",
            color=discord.Color.blue(),
        )

        if phase:
            embed.set_footer(text=f"Phase: {phase}")

        await channel.send(embed=embed)

    async def _handle_question_answered(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle question answered event."""
        answerer_id = event_data.get("answerer_id")
        answer = event_data.get("answer_text")
        phase = event_data.get("phase", "")
        answerer_name = event_data.get("answerer_name", "Unknown")

        answerer_mention = self._format_player_mention(answerer_id, answerer_name)

        embed = discord.Embed(
            title="💬 Answer Given",
            description=f"{answerer_mention} responds:\n\n*{answer}*",
            color=discord.Color.green(),
        )

        if phase == "call_spy_guess_location":
            embed.add_field(
                name="🎯 Spy Decision Time",
                value=(
                    "**Spy**: Use `!guess location` to guess the location\n"
                    "**Wait**: Timer will advance to vote decision phase"
                ),
                inline=False,
            )
        elif phase == "call_votes":
            embed.add_field(
                name="🗳️ Vote Decision Time",
                value=(
                    "**Anyone**: Use `!vote` to call for a vote\n"
                    "**Wait**: Timer will auto-advance to next turn"
                ),
                inline=False,
            )

        if phase:
            phase_display = phase.replace("_", " ").title()
            embed.set_footer(text=f"Phase: {phase_display}")

        await channel.send(embed=embed)

    async def _handle_vote_called(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle vote called event."""
        accused_id = event_data.get("accused_id")
        accused_name = event_data.get("accused_name", "Unknown")

        accused_mention = self._format_player_mention(accused_id, accused_name)

        embed = discord.Embed(
            title="🗳️ Vote Called!",
            description=f"A vote has been called against {accused_mention}!",
            color=discord.Color.orange(),
        )

        embed.add_field(
            name="How to Vote",
            value=(
                "Vote **YES** to accuse (think they're the spy):\n"
                "`!voteyes` or `!accuse`\n\n"
                "Vote **NO** to defend (think they're NOT the spy):\n"
                "`!voteno` or `!defend`"
            ),
            inline=False,
        )

        await channel.send(embed=embed)

    async def _handle_vote_cast(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle individual vote cast event."""
        voter_id = event_data.get("voter_id")
        voter_name = event_data.get("voter_name", "Unknown")
        target = event_data.get("target_name", "UNKNOWN")

        vote = event_data.get("vote")

        voter_mention = self._format_player_mention(voter_id, voter_name)

        if not vote and target:
            if target == "SKIP":
                embed = discord.Embed(
                    title="⏭️ Vote Recorded",
                    description=f"{voter_mention} **skipped** their vote",
                    color=discord.Color.blue(),
                )
            else:
                embed = discord.Embed(
                    title="🗳️ Vote Recorded",
                    description=f"{voter_mention} voted for **{target}**",
                    color=discord.Color.orange(),
                )
        else:
            vote = vote or "UNKNOWN"
            if vote == "YES":
                color = discord.Color.red()
                emoji = "👍"
            else:
                color = discord.Color.green()
                emoji = "👎"

            embed = discord.Embed(
                title=f"{emoji} Vote Recorded",
                description=f"{voter_mention} voted **{vote}**",
                color=color,
            )

        await channel.send(embed=embed)

    async def _handle_votes_tallied(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle votes tallied event."""
        result = event_data.get("result", {})

        majority_voted_yes = result.get("majority_voted_yes", False)
        yes_votes = result.get("yes_votes", 0)
        no_votes = result.get("no_votes", 0)
        accused_id = result.get("accused_id")
        accused_name = result.get("accused", "Unknown")

        accused_mention = self._format_player_mention(accused_id, accused_name)

        if majority_voted_yes:
            was_spy = result.get("was_spy", False)
            message = result.get("message", "")

            if was_spy:
                embed = discord.Embed(
                    title="🎉 Non-Spies Win!",
                    description=f"{accused_mention} was accused and revealed to be the SPY!",
                    color=discord.Color.green(),
                )
            else:
                embed = discord.Embed(
                    title="🕵️ Spy Wins!",
                    description=f"{accused_mention} was accused but was NOT the spy!",
                    color=discord.Color.red(),
                )

            embed.add_field(
                name="Final Vote",
                value=f"👍 YES: {yes_votes}\n👎 NO: {no_votes}",
                inline=False,
            )

            if message:
                embed.add_field(name="Result", value=message, inline=False)
        else:
            embed = discord.Embed(
                title="🤝 Vote Failed",
                description=f"Not enough YES votes to accuse {accused_mention}.\nGame continues!",
                color=discord.Color.blue(),
            )
            embed.add_field(
                name="Vote Count",
                value=f"👍 YES: {yes_votes}\n👎 NO: {no_votes}",
                inline=False,
            )

        await channel.send(embed=embed)

    async def _handle_structured_votes_tallied(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle structured edition votes tallied event."""
        result = event_data.get("result", {})
        vote_breakdown = event_data.get("vote_breakdown", {})

        majority_voted = result.get("majority_voted", False)

        votes_dict = vote_breakdown.get("votes", {})
        tally_dict = vote_breakdown.get("tally", {})

        vote_lines = []
        for voter_name, target_name in votes_dict.items():
            if target_name == "SKIP":
                vote_lines.append(f"• **{voter_name}** → ⏭️ Skip")
            else:
                vote_lines.append(f"• **{voter_name}** → **{target_name}**")

        vote_display = "\n".join(vote_lines) if vote_lines else "No votes cast"

        tally_lines = []
        for target_name, count in sorted(
            tally_dict.items(), key=lambda x: x[1], reverse=True
        ):
            tally_lines.append(f"**{target_name}**: {count} vote(s)")

        tally_display = "\n".join(tally_lines) if tally_lines else "No votes"

        if majority_voted:
            accused_id = result.get("accused_id")
            accused_name = result.get("accused", "Unknown")
            was_spy = result.get("was_spy", False)

            accused_mention = self._format_player_mention(accused_id, accused_name)

            if was_spy:
                embed = discord.Embed(
                    title="🎉 Non-Spies Win!",
                    description=f"Majority voted for {accused_mention}!\nThey were the SPY!",
                    color=discord.Color.green(),
                )
            else:
                spy_name = result.get("spy", "Unknown")
                embed = discord.Embed(
                    title="🕵️ Spy Wins!",
                    description=f"Majority voted for {accused_mention}!\nBut they were NOT the spy!\n\nThe spy was **{spy_name}**!",
                    color=discord.Color.red(),
                )

            embed.add_field(name="📊 Vote Results", value=tally_display, inline=False)
            embed.add_field(
                name="📋 Who Voted For Whom", value=vote_display, inline=False
            )

        else:
            message = result.get("message", "No majority reached. Game continues!")
            next_cycle = result.get("next_cycle")

            embed = discord.Embed(
                title="📊 Vote Results",
                description=message,
                color=discord.Color.blue(),
            )

            if tally_lines:
                embed.add_field(name="Vote Tally", value=tally_display, inline=False)

            embed.add_field(name="Who Voted For Whom", value=vote_display, inline=False)

            if next_cycle:
                embed.add_field(
                    name="Next", value=f"Continuing to Cycle {next_cycle}", inline=False
                )

        await channel.send(embed=embed)

    async def _handle_spy_guessed(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle spy guessed event."""
        result = event_data.get("result", {})
        spy_wins = result.get("spy_wins", False)
        spy_id = result.get("spy_id")
        spy_name = result.get("spy_name", "Unknown")
        correct_location = result.get("correct_location")

        spy_mention = self._format_player_mention(spy_id, spy_name)

        if spy_wins:
            embed = discord.Embed(
                title="🕵️ Spy Wins!",
                description=f"{spy_mention} correctly guessed the location: **{correct_location}**!",
                color=discord.Color.red(),
            )
        else:
            embed = discord.Embed(
                title="🎉 Non-Spies Win!",
                description=f"{spy_mention} guessed wrong! The location was **{correct_location}**.",
                color=discord.Color.green(),
            )

        await channel.send(embed=embed)

    async def _handle_auto_phase_transition(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle automatic phase transition event."""
        reason = event_data.get("reason", "timeout")
        new_phase = event_data.get("new_phase", "").replace("_", " ").title()
        new_questioner_id = event_data.get("new_questioner")

        embed = discord.Embed(
            title="⏩ Phase Transition",
            color=discord.Color.blue(),
        )

        if reason == "spy_guess_timeout":
            embed.description = (
                f"Spy decided not to guess. Moving to **{new_phase}** phase"
            )
            embed.add_field(
                name="🗳️ Vote Decision Time",
                value="**Anyone**: Use `!vote` to call for a vote\n**Wait**: Timer will auto-advance to next turn",
                inline=False,
            )
        elif reason == "no_vote_called":
            embed.description = "No vote was called. Moving to next turn."
            embed.color = discord.Color.orange()

            if new_questioner_id:
                new_questioner_mention = self._format_player_mention(
                    new_questioner_id, "Next Player"
                )
                embed.add_field(
                    name="🎯 Next Turn",
                    value=f"{new_questioner_mention} should ask a question!",
                    inline=False,
                )
        elif reason == "answer_timeout":
            embed.description = f"No answer provided. Moving to **{new_phase}** phase"
        else:
            embed.description = f"Moving to **{new_phase}** phase"

        await channel.send(embed=embed)

    async def _handle_phase_transition(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle phase transition event sent by backend after voting."""
        new_phase = event_data.get("new_phase", "").replace("_", " ").title()
        cycle = event_data.get("cycle", 1)
        current_questioner = event_data.get("current_questioner")

        embed = discord.Embed(
            title="⏩ Next Phase",
            description=f"Transitioning to **{new_phase}** phase (Cycle {cycle})",
            color=discord.Color.blue(),
        )

        if current_questioner and new_phase.lower() in [
            "round robin",
            "player question",
            "free question",
        ]:
            questioner_mention = f"**{current_questioner}**"
            embed.add_field(
                name="🎯 Current Turn",
                value=f"{questioner_mention} should ask a question!",
                inline=False,
            )

            phase_name = new_phase.lower()
            if phase_name == "round robin":
                embed.add_field(
                    name="📝 Commands",
                    value="🎯 `!ask @player your question here` - Ask the **NEXT PLAYER** in sequence\n📊 `!spyfall state` - Check game status\n\n⚠️ **Round Robin Rule:** You must ask the next player in the sequence!",
                    inline=False,
                )
            else:
                embed.add_field(
                    name="📝 Commands",
                    value="`!ask @player your question here` - Ask a question\n`!spyfall state` - Check game status",
                    inline=False,
                )
        elif new_phase.lower() == "spy guess decision":
            embed.add_field(
                name="🔍 Spy Decision Time",
                value="The spy should decide whether to guess the location!",
                inline=False,
            )
            embed.add_field(
                name="📝 Spy Commands",
                value="`!guess location name` - Guess the location (spy only)\n`!skipguess` - Skip this guess opportunity",
                inline=False,
            )
        elif new_phase.lower() == "accusation vote":
            embed = discord.Embed(
                title="🗳️ **VOTING PHASE STARTED!**",
                description="🚨 **IT'S TIME TO VOTE!** 🚨\n\nEveryone must vote for who they think is the spy!\nYou need a majority (>50%) to eliminate someone.",
                color=discord.Color.red(),
            )
            embed.add_field(
                name="📝 How to Vote",
                value="🗳️ `!vote @player` - Vote to accuse someone\n⏭️ `!vote skip` - Skip your vote\n📊 `!spyfall state` - Check who hasn't voted yet",
                inline=False,
            )
            embed.add_field(
                name="⚖️ Voting Rules",
                value="• Everyone can vote once\n• Majority decides who gets eliminated\n• If no majority, the game continues\n• Choose wisely!",
                inline=False,
            )

        await channel.send(embed=embed)

    async def _handle_phase_changed(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle phase changed event."""
        new_phase = event_data.get("new_phase", "").replace("_", " ").title()
        old_phase = event_data.get("old_phase", "").replace("_", " ").title()
        current_questioner = event_data.get("current_questioner")

        embed = discord.Embed(
            title="🔄 Phase Changed",
            description=f"Game phase changed from **{old_phase}** to **{new_phase}**",
            color=discord.Color.blue(),
        )

        if current_questioner and new_phase.lower() in [
            "round robin",
            "player question",
            "free question",
        ]:
            questioner_mention = f"**{current_questioner}**"
            embed.add_field(
                name="🎯 Current Turn",
                value=f"{questioner_mention} should ask a question!",
                inline=False,
            )

            phase_name = new_phase.lower()
            if phase_name == "round robin":
                embed.add_field(
                    name="📝 Commands",
                    value="🎯 `!ask @player your question here` - Ask the **NEXT PLAYER** in sequence\n📊 `!spyfall state` - Check game status\n\n⚠️ **Round Robin Rule:** You must ask the next player in the sequence!",
                    inline=False,
                )
            else:
                embed.add_field(
                    name="📝 Commands",
                    value="`!ask @player your question here` - Ask a question\n`!spyfall state` - Check game status",
                    inline=False,
                )
        elif new_phase.lower() == "spy guess decision":
            embed.add_field(
                name="🔍 Spy Decision Time",
                value="The spy should decide whether to guess the location!",
                inline=False,
            )
            embed.add_field(
                name="📝 Spy Commands",
                value="`!guess location name` - Guess the location (spy only)\n`!skipguess` - Skip this guess opportunity",
                inline=False,
            )
        elif new_phase.lower() == "accusation vote":
            embed.add_field(
                name="🗳️ **VOTING PHASE STARTED!**",
                value="🚨 **ALL PLAYERS MUST VOTE** 🚨\n\nVote for who you think is the spy!\nNeed majority (>50%) to eliminate someone.\n\n⚠️ Use the commands below to cast your vote:",
                inline=False,
            )
            embed.add_field(
                name="📝 Voting Commands",
                value="🗳️ `!vote @player` - Vote to accuse someone\n⏭️ `!vote skip` - Skip your vote\n📊 `!spyfall state` - Check who hasn't voted yet",
                inline=False,
            )
            embed.color = discord.Color.red()

        await channel.send(embed=embed)

    async def _handle_player_left(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle player left event."""
        player_id = event_data.get("player_id")
        player_name = event_data.get("player_name", "Unknown Player")

        player_mention = self._format_player_mention(player_id, player_name)

        embed = discord.Embed(
            title="👋 Player Left",
            description=f"{player_mention} has left the game",
            color=discord.Color.orange(),
        )

        await channel.send(embed=embed)

    async def _handle_game_ended(
        self, game_id: str, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle game ended event."""

        self._stop_dynamic_timer(game_id)

        winner = event_data.get("winning_team", "Unknown")
        spy_id = event_data.get("spy_id")
        spy_name = event_data.get("spy_name", "Unknown")
        location = event_data.get("location", "Unknown")
        reason = event_data.get("reason", "")
        message = event_data.get("message", "")

        spy_mention = self._format_player_mention(spy_id, spy_name)

        if winner == "spy":
            embed = discord.Embed(
                title="🕵️ Game Over - Spy Wins!",
                description=f"{spy_mention} was the spy and has won the game!",
                color=discord.Color.red(),
            )
        elif winner == "non_spies":
            embed = discord.Embed(
                title="🎉 Game Over - Non-Spies Win!",
                description="The non-spies have successfully identified the spy!",
                color=discord.Color.green(),
            )
        else:
            embed = discord.Embed(
                title="🏁 Game Over",
                description="The game has ended.",
                color=discord.Color.blue(),
            )

        embed.add_field(name="🕵️ Spy", value=spy_mention, inline=True)
        embed.add_field(name="📍 Location", value=location, inline=True)

        if reason:
            reason_text = reason.replace("_", " ").title()
            embed.add_field(name="📝 Reason", value=reason_text, inline=False)

        if message:
            embed.add_field(name="Result", value=message, inline=False)

        await channel.send(embed=embed)

        recap = event_data.get("recap")
        if recap:
            await self._display_game_recap(channel, recap)

    def _format_game_recap(self, recap: Dict[str, Any]) -> discord.Embed:
        """Format game recap data into a beautiful Discord embed.

        Args:
            recap: Recap dictionary from backend

        Returns:
            Discord embed with formatted recap
        """
        game_id = recap.get("game_id", "Unknown")
        round_num = recap.get("round_number", 0)
        winner = recap.get("winner", "Unknown")
        location = recap.get("location", "Unknown")
        spy_info = recap.get("spy", {})
        spy_name = (
            spy_info.get("name", "Unknown") if isinstance(spy_info, dict) else "Unknown"
        )
        spy_id = spy_info.get("player_id") if isinstance(spy_info, dict) else None

        if winner == "spy":
            color = discord.Color.red()
            title_emoji = "🕵️"
        else:
            color = discord.Color.green()
            title_emoji = "🎉"

        embed = discord.Embed(
            title=f"{title_emoji} Round {round_num} Recap",
            description=f"**Game ID:** `{game_id}`\n**Location:** {location}\n**Spy:** {self._format_player_mention(spy_id, spy_name)}",
            color=color,
        )

        stats = recap.get("statistics", {})
        if stats:
            stats_text = (
                f"❓ Questions Asked: **{stats.get('total_questions', 0)}**\n"
                f"💬 Answers Given: **{stats.get('total_answers', 0)}**\n"
                f"🔄 Cycles Completed: **{stats.get('cycles_completed', 0)}**/5\n"
                f"🗳️ Votes Held: **{stats.get('votes_held', 0)}**\n"
                f"🎯 Spy Guessed: **{'Yes' if stats.get('spy_guessed') else 'No'}**"
            )
            embed.add_field(name="📊 Game Statistics", value=stats_text, inline=False)

        round_scores = recap.get("round_scores", {})
        if round_scores:
            sorted_scores = sorted(
                round_scores.items(), key=lambda x: x[1], reverse=True
            )
            score_lines = [f"**{name}**: +{score}" for name, score in sorted_scores]
            embed.add_field(
                name="🎖️ Round Scores",
                value="\n".join(score_lines) if score_lines else "No scores",
                inline=True,
            )

        total_scores = recap.get("total_scores", {})
        if total_scores:
            sorted_totals = sorted(
                total_scores.items(), key=lambda x: x[1], reverse=True
            )
            total_lines = []
            for i, (name, score) in enumerate(sorted_totals, 1):
                medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else "  "
                total_lines.append(f"{medal} **{name}**: {score}")
            embed.add_field(
                name="🏆 Total Scores",
                value="\n".join(total_lines) if total_lines else "No scores",
                inline=True,
            )

        key_events = recap.get("key_events", [])
        if key_events:
            event_lines = []
            for event in key_events[:3]:
                event_type = event.get("type", "")
                if event_type == "spy_guess":
                    was_correct = event.get("was_correct", False)
                    result = "✅ Correct" if was_correct else "❌ Wrong"
                    event_lines.append(
                        f"🎯 Spy guessed: **{event.get('guess')}** {result}"
                    )
                elif event_type == "vote_majority":
                    was_spy = event.get("was_spy", False)
                    result = "was the spy!" if was_spy else "was innocent!"
                    event_lines.append(f"🗳️ **{event.get('accused')}** {result}")
                elif event_type == "first_question":
                    event_lines.append(
                        f"❓ First Q: **{event.get('questioner')}** → **{event.get('target')}**"
                    )

            if event_lines:
                embed.add_field(
                    name="🔑 Key Moments", value="\n".join(event_lines), inline=False
                )

        win_reason = recap.get("win_reason", "")
        if win_reason:
            embed.set_footer(text=f"Result: {win_reason}")

        return embed

    async def _display_game_recap(
        self, channel: discord.TextChannel, recap: Dict[str, Any]
    ):
        """Display a formatted game recap to the channel.

        Args:
            channel: Discord channel to send to
            recap: Recap data from backend
        """
        try:
            embed = self._format_game_recap(recap)
            await channel.send(embed=embed)
        except Exception as e:
            logger.error(f"Error displaying game recap: {e}")

            await channel.send(
                f"📊 Game recap available! Winner: {recap.get('winner', 'Unknown')}"
            )

    async def _handle_auto_vote_tally(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle automatic vote tally event (when timer expires during voting)."""
        result = event_data.get("result", {})

        accused_id = result.get("accused_id")
        accused_name = result.get("accused", "Unknown")
        yes_votes = result.get("yes_votes", 0)
        no_votes = result.get("no_votes", 0)
        majority_voted_yes = result.get("majority_voted_yes", False)

        accused_mention = self._format_player_mention(accused_id, accused_name)

        embed = discord.Embed(
            title="⏰ Automatic Vote Tally",
            description="Voting time has expired! Here are the results:",
            color=discord.Color.orange(),
        )

        embed.add_field(name="🎯 Accused", value=accused_mention, inline=False)
        embed.add_field(
            name="📊 Vote Count",
            value=f"👍 YES: {yes_votes}\n👎 NO: {no_votes}",
            inline=False,
        )

        if majority_voted_yes:
            embed.add_field(
                name="✅ Result",
                value=f"Majority voted YES! {accused_mention} is being revealed...",
                inline=False,
            )
        else:
            embed.add_field(
                name="❌ Result",
                value=f"Not enough YES votes. {accused_mention} is safe for now.",
                inline=False,
            )

        await channel.send(embed=embed)

    async def _handle_spy_timeout(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle spy timeout event (spy wins by not guessing in time)."""
        result = event_data.get("result", {})
        spy_id = result.get("spy_id")
        spy_name = result.get("spy_name", "Unknown")
        location = result.get("location", "Unknown")

        spy_mention = self._format_player_mention(spy_id, spy_name)

        embed = discord.Embed(
            title="⏰ Spy Timeout - Spy Wins!",
            description=f"{spy_mention} (the spy) chose not to guess and wins by surviving!",
            color=discord.Color.red(),
        )

        embed.add_field(name="🕵️ Spy", value=spy_mention, inline=True)
        embed.add_field(name="📍 Location", value=location, inline=True)
        embed.add_field(
            name="💡 Strategy",
            value="The spy successfully avoided revealing themselves!",
            inline=False,
        )

        await channel.send(embed=embed)

    async def _handle_vote_failed(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle vote failed event (when vote doesn't pass)."""

        embed = discord.Embed(
            title="❌ No Majority Vote ",
            description="The vote does not have majority votes to pass.",
            color=discord.Color.blue(),
        )
        await channel.send(embed=embed)

    async def _handle_auto_skip_turn(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle automatic turn skip (when player doesn't act in time)."""
        skipped_player = event_data.get("skipped_player", "Unknown")
        reason = event_data.get("reason", "timeout")

        embed = discord.Embed(
            title="⏭️ Turn Auto-Skipped",
            description=f"**{skipped_player}**'s turn was automatically skipped due to {reason}.",
            color=discord.Color.orange(),
        )

        await channel.send(embed=embed)

    async def _handle_turn_skipped(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle manual turn skip."""
        player = event_data.get("player", "Unknown")

        embed = discord.Embed(
            title="⏭️ Turn Skipped",
            description=f"**{player}** chose to skip their turn.",
            color=discord.Color.blue(),
        )

        await channel.send(embed=embed)

    async def _handle_spy_guess_skipped(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle spy guess skipped event."""

        embed = discord.Embed(
            title="⏭️ Spy Skip",
            description="🕵️ **The spy has chosen not to guess** the location this round!",
            color=discord.Color.orange(),
        )

        embed.add_field(
            name="📊 What this means",
            value="• The spy is saving their guess for later\n• They may be gathering more information\n• This could be a strategic move!",
            inline=False,
        )

        embed.add_field(
            name="⏭️ Next Phase",
            value="Moving to the **voting phase** where everyone votes for who they think is the spy!",
            inline=False,
        )

        await channel.send(embed=embed)

    async def _handle_surrender(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle player surrender event."""
        surrendering_player_name = event_data.get("surrendering_player_name", "Unknown")
        surrendering_player_id = event_data.get("surrendering_player_id", "Unknown")
        is_spy_surrendering = event_data.get("is_spy_surrendering", False)
        winner = event_data.get("winner", "Unknown")
        message = event_data.get("message", "")

        surrendering_player_mention = self._format_player_mention(
            surrendering_player_id, surrendering_player_name
        )

        if is_spy_surrendering:
            embed = discord.Embed(
                title="🏳️ Spy Surrendered!",
                description=f"{surrendering_player_mention} (the spy) has surrendered!\n\n🎉 **Non-spies WIN!**",
                color=discord.Color.green(),
            )
            embed.add_field(
                name="🕵️ Result",
                value="The spy gave up and revealed themselves!",
                inline=False,
            )
        else:
            embed = discord.Embed(
                title="🏳️ Player Surrendered!",
                description=f"{surrendering_player_mention} has surrendered!\n\n🕵️ **Spy WINS!**",
                color=discord.Color.red(),
            )
            embed.add_field(
                name="👥 Result",
                value="A non-spy player gave up, allowing the spy to win!",
                inline=False,
            )

        if message:
            embed.add_field(name="📝 Details", value=message, inline=False)

        winner_text = (
            winner.replace("_", " ").title() if winner != "Unknown" else winner
        )
        embed.add_field(name="🏆 Winner", value=f"**{winner_text}** team", inline=True)

        embed.add_field(
            name="💡 About Surrendering",
            value="Surrendering immediately ends the game and gives victory to the opposite team. Use it when you feel the situation is hopeless!",
            inline=False,
        )

        await channel.send(embed=embed)

    async def _handle_timeout_question(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle question timeout event."""
        phase = event_data.get("phase", "").replace("_", " ").title()

        embed = discord.Embed(
            title="⏰ Question Timeout",
            description=f"No question was asked during the **{phase}** phase. Moving to next turn.",
            color=discord.Color.orange(),
        )

        await channel.send(embed=embed)

    async def _handle_timeout_answer(
        self, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle answer timeout event."""
        phase = event_data.get("phase", "").replace("_", " ").title()

        embed = discord.Embed(
            title="⏰ Answer Timeout",
            description=f"No answer was provided during the **{phase}** phase. Moving to next turn.",
            color=discord.Color.orange(),
        )

        await channel.send(embed=embed)

    async def _handle_timer_cancelled(
        self, game_id: str, channel: discord.TextChannel, event_data: Dict[str, Any]
    ):
        """Handle timer cancellation event."""

        self._stop_dynamic_timer(game_id)

        reason = event_data.get("reason", "unknown")

        embed = discord.Embed(
            title="⏹️ Timer Cancelled",
            description=f"Timer was cancelled ({reason})",
            color=discord.Color.blue(),
        )

        await channel.send(embed=embed)

    async def close(self):
        """Cleanup when bot is shutting down."""
        logger.info("Shutting down SpyFall bot...")

        for game_id in list(self.active_timers.keys()):
            self._stop_dynamic_timer(game_id)
        logger.info(f"Cancelled {len(self.active_timers)} active timers")

        await self.websocket_manager.disconnect_all()

        await self.api_client.close()

        await super().close()


async def main():
    """Main function to run the bot."""
    bot = SpyFallBot()

    try:
        await bot.start(Config.DISCORD_TOKEN)
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
    except Exception as e:
        logger.error(f"Bot error: {e}", exc_info=e)
    finally:
        await bot.close()


if __name__ == "__main__":
    asyncio.run(main())
