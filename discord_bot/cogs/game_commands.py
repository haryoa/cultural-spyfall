"""Game commands cog for Discord SpyFall bot."""

import logging
from typing import Optional

import discord
from discord.ext import commands

logger = logging.getLogger(__name__)


class GameCommands(commands.Cog):
    """Commands for managing SpyFall games."""

    def __init__(self, bot):
        """Initialize the cog."""
        self.bot = bot

    @commands.group(name="spyfall", aliases=["sf"], invoke_without_command=True)
    async def spyfall(self, ctx: commands.Context):
        """Main SpyFall command group."""
        embed = discord.Embed(
            title="🕵️ SpyFall Game Bot",
            description="A social deduction game where one player is the spy!",
            color=discord.Color.blue(),
        )

        embed.add_field(
            name="📖 How to Play",
            value=(
                "• All players except the spy know the location\n"
                "• Take turns asking questions to figure out who's the spy\n"
                "• Spy tries to guess the location\n"
                "• Vote to eliminate the suspected spy!\n\n"
                "**Game Modes:**\n"
                "🏗️ **Structured** (default): Round Robin + 5 voting cycles\n"
                "⚡ **Classic**: Original free-form SpyFall rules"
            ),
            inline=False,
        )

        embed.add_field(
            name="🎮 Game Commands",
            value=(
                "`!spyfall create [mode]` - Create a new game (structured/classic)\n"
                "`!spyfall join` - Join the game in this channel\n"
                "`!spyfall start` - Start the game\n"
                "`!spyfall players` - List players in the game\n"
                "`!spyfall info` - Get your game information\n"
                "`!spyfall scores` - View round and total scores\n"
                "`!spyfall recap` - View detailed recap of last round\n"
                "`!spyfall kick @user` - Kick a player (admin only)\n"
                "`!spyfall leave` - Leave the current game\n"
                "`!surrender` - Surrender the game (opposite team wins)"
            ),
            inline=False,
        )

        embed.add_field(
            name="🎯 Game Actions (Structured Edition)",
            value=(
                "`!ask @player question` - Ask a question (your turn)\n"
                "`!answer your answer` - Answer a question (when asked)\n"
                "`!guess location` - Spy guess the location (spy only)\n"
                "`!skipguess` - Spy skip guess opportunity (spy only)\n"
                "`!vote @player` - Vote for a player (voting phase)\n"
                "`!vote skip` - Skip your vote (voting phase)\n"
                "`!spyfall state` - Show current game state & permissions"
            ),
            inline=False,
        )

        await ctx.send(embed=embed)

    @spyfall.command(name="create", aliases=["new"])
    async def create_game(
        self,
        ctx: commands.Context,
        mode: str = "structured",
        game_id: Optional[str] = None,
    ):
        """Create a new SpyFall game in this channel.

        Args:
            mode: Game mode - "structured" (default) or "classic"
            game_id: Optional custom game ID
        """
        try:
            existing_game = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if existing_game:
                embed = discord.Embed(
                    title="❌ Error",
                    description=f"This channel already has an active game: `{existing_game.game_id}`",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            user_game = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if user_game:
                embed = discord.Embed(
                    title="❌ Error",
                    description=f"You're already in a game in <#{user_game.channel_id}>",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            if mode.lower() not in ["structured", "classic"]:
                embed = discord.Embed(
                    title="❌ Error",
                    description=f"Invalid game mode: `{mode}`. Use `structured` or `classic`.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            api_response = await self.bot.api_client.create_game(
                creator_id=str(ctx.author.id),
                creator_name=ctx.author.display_name,
                game_id=game_id,
                game_mode=mode.lower(),
            )

            created_game_id = api_response["game_id"]

            self.bot.game_manager.create_game(
                game_id=created_game_id,
                channel_id=ctx.channel.id,
                creator_id=ctx.author.id,
            )

            await self.bot.websocket_manager.connect_to_game(
                created_game_id, self.bot.handle_game_event
            )

            embed = discord.Embed(
                title="🎮 Game Created!",
                description=f"SpyFall game `{created_game_id}` has been created!",
                color=discord.Color.green(),
            )
            embed.add_field(name="Creator", value=ctx.author.mention, inline=True)
            embed.add_field(name="Mode", value=mode.title(), inline=True)
            embed.add_field(name="Players", value="1/8", inline=True)
            embed.add_field(
                name="Next Steps",
                value="Other players can use `!spyfall join` to join the game!",
                inline=False,
            )

            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error creating game: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to create game: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="join")
    async def join_game(self, ctx: commands.Context):
        """Join the SpyFall game in this channel."""
        try:
            can_join, reason = self.bot.game_manager.can_user_join_channel_game(
                ctx.author.id, ctx.channel.id
            )

            if not can_join:
                embed = discord.Embed(
                    title="❌ Error", description=reason, color=discord.Color.red()
                )
                await ctx.send(embed=embed)
                return

            session = self.bot.game_manager.get_game_by_channel(ctx.channel.id)

            await self.bot.api_client.add_player(
                game_id=session.game_id,
                player_id=str(ctx.author.id),
                name=ctx.author.display_name,
                user_type="discord_user",
            )

            self.bot.game_manager.add_player_to_game(session.game_id, ctx.author.id)

            game_state = await self.bot.api_client.get_game_state(session.game_id)
            player_count = len(game_state["players"])

            embed = discord.Embed(
                title="👋 Player Joined!",
                description=f"{ctx.author.mention} has joined the game!",
                color=discord.Color.green(),
            )
            embed.add_field(name="Players", value=f"{player_count}/8", inline=True)

            if player_count >= 3:
                embed.add_field(
                    name="Ready to Start",
                    value="Use `!spyfall start` to begin the game!",
                    inline=False,
                )

            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error joining game: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to join game: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="start")
    async def start_game(self, ctx: commands.Context):
        """Start the SpyFall game in this channel."""
        try:
            session = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="No active game in this channel. Use `!spyfall create` first.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            if ctx.author.id != session.creator_id:
                embed = discord.Embed(
                    title="❌ Error",
                    description="Only the game creator can start the game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            await self.bot.api_client.start_game(session.game_id)

            embed = discord.Embed(
                title="🚀 Starting Game...",
                description="The SpyFall game is beginning! Check your DMs for your role information.",
                color=discord.Color.blue(),
            )
            await ctx.send(embed=embed)

            await self._send_role_info(session.game_id)

        except Exception as e:
            logger.error(f"Error starting game: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to start game: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="players", aliases=["list"])
    async def list_players(self, ctx: commands.Context):
        """List players in the current game."""
        try:
            session = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="No active game in this channel.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            game_state = await self.bot.api_client.get_game_state(session.game_id)
            players = game_state["players"]

            embed = discord.Embed(
                title=f"👥 Players in Game `{session.game_id}`",
                color=discord.Color.blue(),
            )

            player_list = []
            for i, player in enumerate(players, 1):
                name = player["name"]
                user_type = player["user_type"]

                if user_type == "ai_user":
                    player_list.append(f"{i}. 🤖 **{name}** (AI)")
                else:
                    player_list.append(f"{i}. 👤 **{name}**")

            embed.description = "\n".join(player_list) if player_list else "No players"
            embed.add_field(name="Total", value=f"{len(players)}/8", inline=True)

            if game_state["phase"] != "not_started":
                embed.add_field(name="Status", value="🎮 Game Active", inline=True)

            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error listing players: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to list players: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="info", aliases=["status"])
    async def player_info(self, ctx: commands.Context):
        """Get your personal game information."""
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            player_info = await self.bot.api_client.get_player_info(
                session.game_id, str(ctx.author.id)
            )

            embed = discord.Embed(
                title=f"🕵️ Your Game Info - `{session.game_id}`",
                color=discord.Color.blue(),
            )

            if player_info.get("is_spy"):
                embed.color = discord.Color.red()
                embed.add_field(
                    name="🔍 Your Role", value="**You are the SPY!**", inline=False
                )

                guesses = player_info.get("available_guesses", [])
                if guesses:
                    embed.add_field(
                        name="📍 Possible Locations",
                        value="\n".join(f"• {guess}" for guess in guesses),
                        inline=False,
                    )
            else:
                embed.color = discord.Color.green()
                embed.add_field(
                    name="👤 Your Role", value="**You are NOT the spy**", inline=False
                )

                location = player_info.get("location")
                if location:
                    embed.add_field(
                        name="📍 Location", value=f"**{location}**", inline=False
                    )

            phase = player_info.get("phase", "").replace("_", " ").title()
            embed.add_field(name="🎯 Current Phase", value=phase, inline=True)

            if player_info.get("is_your_turn"):
                embed.add_field(
                    name="🎪 Your Turn",
                    value="It's your turn to ask a question!",
                    inline=True,
                )

            try:
                await ctx.author.send(embed=embed)

                await ctx.message.add_reaction("📬")
            except discord.Forbidden:
                embed.title = (
                    "🕵️ Your Game Info (sent in channel - enable DMs for privacy)"
                )
                await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error getting player info: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to get player info: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    async def _send_role_info(self, game_id: str):
        """Send role information to all players via DM."""
        try:
            game_state = await self.bot.api_client.get_game_state(game_id)

            for player in game_state["players"]:
                player_id = player["player_id"]

                if player["user_type"] == "ai_user":
                    continue

                try:
                    user = await self.bot.fetch_user(int(player_id))
                    if not user:
                        continue

                    player_info = await self.bot.api_client.get_player_info(
                        game_id, player_id
                    )

                    embed = discord.Embed(
                        title=f"🕵️ Your Role - Game `{game_id}`",
                        color=(
                            discord.Color.red()
                            if player_info.get("is_spy")
                            else discord.Color.green()
                        ),
                    )

                    if player_info.get("is_spy"):
                        embed.add_field(
                            name="🔍 You are the SPY!",
                            value=(
                                "Your goal: Figure out the topic they are discussing by asking questions, "
                                "then guess correctly!\n\n"
                                "⚠️ Be careful not to reveal you don't know the location!"
                            ),
                            inline=False,
                        )

                        guesses = player_info.get("available_guesses", [])
                        if guesses:
                            embed.add_field(
                                name="📍 Possible Guesses",
                                value="\n".join(f"• {guess}" for guess in guesses),
                                inline=False,
                            )
                    else:
                        location = player_info.get("location", "Unknown")
                        embed.add_field(
                            name="👤 You are NOT the spy",
                            value=(
                                f"The location is: **{location}**\n\n"
                                "Your goal: Ask questions to figure out who the spy is, "
                                "then vote them out!"
                            ),
                            inline=False,
                        )
                        guesses = player_info.get("available_guesses", [])
                        if guesses:
                            embed.add_field(
                                name="📍 Possible Guesses (Spy knows them)",
                                value="\n".join(f"• {guess}" for guess in guesses),
                                inline=False,
                            )

                    await user.send(embed=embed)

                except Exception as e:
                    logger.error(f"Failed to send role info to player {player_id}: {e}")

        except Exception as e:
            logger.error(f"Error sending role info: {e}")

    @commands.command(name="ask")
    async def ask_question(self, ctx: commands.Context, target: str, *, question: str):
        """Ask another player a question."""
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            game_state = await self.bot.api_client.get_game_state(session.game_id)
            current_phase = game_state.get("phase", "")

            if current_phase == "round_robin":
                players = game_state.get("players", [])
                round_robin_turn = game_state.get("round_robin_turn", 0)

                current_questioner_id = str(ctx.author.id)
                questioner_index = None
                for i, player in enumerate(players):
                    if player.get("player_id") == current_questioner_id:
                        questioner_index = i
                        break

                if questioner_index is not None:
                    # In round robin, target must be the next player in sequence
                    target_index = (questioner_index + 1) % len(players)
                    required_target = players[target_index]
                    required_target_id = required_target.get("player_id")
                    required_target_name = required_target.get("name")

                    parsed_target_id = None

                    if target.startswith("<@") and target.endswith(">"):
                        user_id = target.strip("<@!>")
                        try:
                            if self.bot.game_manager.is_user_in_game(
                                int(user_id), session.game_id
                            ):
                                parsed_target_id = user_id
                        except (ValueError, TypeError):
                            pass
                    else:
                        for player in players:
                            if (
                                player["name"].lower() == target.lower()
                                or player["name"] == target
                            ):
                                parsed_target_id = player["player_id"]
                                break

                    if parsed_target_id != required_target_id:
                        required_mention = self.bot._format_player_mention(
                            required_target_id, required_target_name
                        )
                        embed = discord.Embed(
                            title="❌ Round Robin Rule",
                            description=f"In Round Robin phase, you must ask the next player in sequence: {required_mention}",
                            color=discord.Color.orange(),
                        )
                        embed.add_field(
                            name="Correct Usage",
                            value=f"`!ask {required_target_name} your question here`",
                            inline=False,
                        )
                        embed.set_footer(text="Phase: Round Robin")
                        await ctx.send(embed=embed)
                        return

                    target_id = required_target_id
                else:
                    embed = discord.Embed(
                        title="❌ Error",
                        description="Could not determine your position in round robin sequence.",
                        color=discord.Color.red(),
                    )
                    await ctx.send(embed=embed)
                    return
            else:
                target_id = None

                if target.startswith("<@") and target.endswith(">"):
                    user_id = target.strip("<@!>")
                    try:
                        if self.bot.game_manager.is_user_in_game(
                            int(user_id), session.game_id
                        ):
                            target_id = user_id
                    except (ValueError, TypeError):
                        pass

                if not target_id:
                    for player in game_state.get("players", []):
                        if (
                            player["name"].lower() == target.lower()
                            or player["name"] == target
                        ):
                            target_id = player["player_id"]
                            break

                if not target_id:
                    embed = discord.Embed(
                        title="❌ Error",
                        description=f"Player '{target}' is not found in this game. Try using their exact name or @mention.",
                        color=discord.Color.red(),
                    )
                    await ctx.send(embed=embed)
                    return

            await self.bot.api_client.ask_question(
                game_id=session.game_id,
                questioner_id=str(ctx.author.id),
                target_id=str(target_id),
                question=question,
            )
            await ctx.message.add_reaction("❓")

        except Exception as e:
            logger.error(f"Error asking question: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to ask question: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="answer")
    async def answer_question(self, ctx: commands.Context, *, answer: str):
        """Answer a question that was asked to you."""
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            await self.bot.api_client.answer_question(
                game_id=session.game_id, answerer_id=str(ctx.author.id), answer=answer
            )

        except Exception as e:
            logger.error(f"Error answering question: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to answer question: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="vote")
    async def vote_player(self, ctx: commands.Context, target: Optional[str] = None):
        """Cast a vote during voting phase.

        Usage:
            !vote @player - Vote for a specific player
            !vote skip - Skip your vote (abstain)
        """
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            if not target:
                embed = discord.Embed(
                    title="❌ Error",
                    description="Usage: `!vote @player` or `!vote skip`",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            if target.lower() in ["skip", "abstain", "pass"]:
                await self.bot.api_client.structured_vote(
                    game_id=session.game_id,
                    voter_id=str(ctx.author.id),
                    target_player_id=None,
                )
                await ctx.message.add_reaction("⏭️")
                return

            target_player_id = None

            if target.startswith("<@") and target.endswith(">"):
                user_id = target.strip("<@!>")
                if self.bot.game_manager.is_user_in_game(int(user_id), session.game_id):
                    target_player_id = user_id
            else:
                player_name = target.strip("\"'")

                try:
                    game_state = await self.bot.api_client.get_game_state(
                        session.game_id
                    )
                    for player in game_state.get("players", []):
                        if player["name"].lower() == player_name.lower():
                            target_player_id = player["player_id"]
                            break
                except Exception as e:
                    logger.error(f"Error getting game state: {e}")

            if not target_player_id:
                embed = discord.Embed(
                    title="❌ Error",
                    description=f"Player '{target}' not found in this game. Use `!vote skip` to abstain.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            await self.bot.api_client.structured_vote(
                game_id=session.game_id,
                voter_id=str(ctx.author.id),
                target_player_id=target_player_id,
            )

            await ctx.message.add_reaction("🗳️")

        except Exception as e:
            logger.error(f"Error casting vote: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to cast vote: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="guess")
    async def spy_guess(self, ctx: commands.Context, *, location: str):
        """Spy attempts to guess the location."""
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            await self.bot.api_client.spy_guess_location(
                game_id=session.game_id, spy_id=str(ctx.author.id), guess=location
            )

        except Exception as e:
            logger.error(f"Error guessing location: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to guess location: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="skipguess", aliases=["skipspy"])
    async def skip_spy_guess(self, ctx: commands.Context):
        """Spy skips the guess phase and moves to vote decision phase."""
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            await self.bot.api_client.skip_spy_guess(
                game_id=session.game_id, player_id=str(ctx.author.id)
            )

        except Exception as e:
            logger.error(f"Error skipping spy guess: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to skip spy guess: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="skip")
    async def skip_turn(self, ctx: commands.Context):
        """Skip to the next player's turn."""
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            await self.bot.api_client.skip_turn(session.game_id)

            embed = discord.Embed(
                title="⏭️ Turn Skipped",
                description=f"{ctx.author.mention} skipped their turn.",
                color=discord.Color.blue(),
            )
            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error skipping turn: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to skip turn: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="state")
    async def game_state(self, ctx: commands.Context):
        """Show current game state and whose turn it is."""
        try:
            session = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="No active game in this channel.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            game_state = await self.bot.api_client.get_game_state(session.game_id)

            try:
                permissions = await self.bot.api_client.get_permissions(session.game_id)
            except Exception:
                permissions = None

            embed = discord.Embed(
                title=f"🎮 Game State - `{session.game_id}`", color=discord.Color.blue()
            )

            phase = game_state.get("phase", "").replace("_", " ").title()
            embed.add_field(name="Phase", value=phase, inline=True)

            cycle_number = game_state.get("cycle_number", 0)
            if cycle_number == 0:
                cycle_display = "Round Robin"
            elif cycle_number <= 5:
                cycle_display = f"Cycle {cycle_number}/5"
            else:
                cycle_display = "Final Phase"
            embed.add_field(name="Cycle", value=cycle_display, inline=True)

            current_questioner = game_state.get("current_questioner")
            if current_questioner:
                try:
                    user = self.bot.get_user(int(current_questioner))
                    if user:
                        embed.add_field(
                            name="Current Turn", value=user.mention, inline=True
                        )
                    else:
                        embed.add_field(
                            name="Current Turn", value=current_questioner, inline=True
                        )
                except ValueError:
                    embed.add_field(
                        name="Current Turn", value=current_questioner, inline=True
                    )

            timer_info = game_state.get("timer")
            if timer_info:
                remaining = timer_info.get("remaining_seconds", 0)
                if remaining > 0:
                    mins, secs = divmod(remaining, 60)
                    embed.add_field(
                        name="Time Remaining",
                        value=f"{mins:02d}:{secs:02d}",
                        inline=True,
                    )

            players = game_state.get("players", [])
            player_list = []
            for player in players:
                name = player["name"]
                if player["user_type"] == "ai_user":
                    player_list.append(f"🤖 {name}")
                else:
                    player_list.append(f"👤 {name}")

            if player_list:
                embed.add_field(
                    name=f"Players ({len(player_list)})",
                    value="\n".join(player_list),
                    inline=False,
                )

            if permissions:
                waiting_for = permissions.get("waiting_for", "")
                allowed_actions = permissions.get("allowed_actions", {})

                actions = []
                for player_id, player_actions in allowed_actions.items():
                    try:
                        user = self.bot.get_user(int(player_id))
                        user_mention = user.mention if user else player_id
                    except ValueError:
                        user_mention = player_id

                    if player_actions:
                        action_text = ", ".join(
                            f"`{action}`" for action in player_actions
                        )
                        actions.append(f"{user_mention}: {action_text}")

                if waiting_for:
                    embed.add_field(name="Waiting For", value=waiting_for, inline=False)

                if actions:
                    embed.add_field(
                        name="Who Can Act Now",
                        value="\n".join(actions) if actions else "No actions available",
                        inline=False,
                    )
            else:
                actions = []
                if phase in ["Round Robin", "Free Question"]:
                    actions.append(
                        "`!ask @player question` - Ask a question (your turn)"
                    )
                    actions.append("`!answer response` - Answer if asked")
                elif phase == "Spy Guess Decision":
                    actions.append("`!guess location` - Spy guess the location")
                    actions.append("`!skipguess` - Spy skip guess phase")
                elif phase == "Accusation Vote" or phase == "Final Vote":
                    actions.append("`!vote @player` - Vote to accuse a player")
                    actions.append("`!vote skip` - Skip your vote")
                elif phase == "Final Spy Guess":
                    actions.append("`!guess location` - Spy must guess the location")

                if actions:
                    embed.add_field(
                        name="Available Actions", value="\n".join(actions), inline=False
                    )

            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error getting game state: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to get game state: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="scores")
    async def show_scores(self, ctx: commands.Context):
        """Show current round and total scores."""
        try:
            game = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if not game:
                embed = discord.Embed(
                    title="❌ Error",
                    description="No active game in this channel.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            scores_data = await self.bot.api_client.get_scores(game.game_id)

            embed = discord.Embed(
                title="📊 Game Scores",
                color=discord.Color.blue(),
            )

            round_scores = scores_data.get("round_scores", {})
            if any(score > 0 for score in round_scores.values()):
                round_text = []
                for player, score in round_scores.items():
                    round_text.append(f"{player}: {score} pts")
                embed.add_field(
                    name="🏆 Last Round",
                    value="\n".join(round_text) or "No scores yet",
                    inline=True,
                )

            total_scores = scores_data.get("total_scores", {})
            if total_scores:
                total_text = []
                sorted_scores = sorted(
                    total_scores.items(), key=lambda x: x[1], reverse=True
                )
                for i, (player, score) in enumerate(sorted_scores):
                    emoji = (
                        "🥇" if i == 0 else "🥈" if i == 1 else "🥉" if i == 2 else "📍"
                    )
                    total_text.append(f"{emoji} {player}: {score} pts")
                embed.add_field(
                    name="🏅 Total Scores", value="\n".join(total_text), inline=True
                )

            admin = scores_data.get("admin")
            if admin:
                embed.add_field(name="👑 Admin", value=admin, inline=True)

            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error getting scores: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to get scores: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="recap")
    async def show_recap(self, ctx: commands.Context):
        """Show a detailed recap of the last completed round."""
        try:
            game = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if not game:
                embed = discord.Embed(
                    title="❌ Error",
                    description="No active game in this channel.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            try:
                recap_data = await self.bot.api_client.get_recap(game.game_id)
            except Exception:
                embed = discord.Embed(
                    title="ℹ️ No Recap Available",
                    description="No completed round to recap yet. Play a round first!",
                    color=discord.Color.blue(),
                )
                await ctx.send(embed=embed)
                return

            if recap_data.get("error"):
                embed = discord.Embed(
                    title="ℹ️ No Recap Available",
                    description=recap_data.get("error"),
                    color=discord.Color.blue(),
                )
                await ctx.send(embed=embed)
                return

            recap_embed = self.bot._format_game_recap(recap_data)
            await ctx.send(embed=recap_embed)

        except Exception as e:
            logger.error(f"Error getting recap: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to get recap: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="kick")
    async def kick_player(self, ctx: commands.Context, member: discord.Member):
        """Kick a player from the game (admin only)."""
        try:
            game = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if not game:
                embed = discord.Embed(
                    title="❌ Error",
                    description="No active game in this channel.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            result = await self.bot.api_client.kick_player(
                game_id=game.game_id,
                admin_id=str(ctx.author.id),
                target_player_id=str(member.id),
            )

            embed = discord.Embed(
                title="👢 Player Kicked",
                description=result["message"],
                color=discord.Color.orange(),
            )
            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error kicking player: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to kick player: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @spyfall.command(name="leave")
    async def leave_game(self, ctx: commands.Context):
        """Leave the current game."""
        try:
            game = self.bot.game_manager.get_game_by_channel(ctx.channel.id)
            if not game:
                embed = discord.Embed(
                    title="❌ Error",
                    description="No active game in this channel.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            result = await self.bot.api_client.leave_game(
                game_id=game.game_id, player_id=str(ctx.author.id)
            )

            embed = discord.Embed(
                title="👋 Left Game",
                description=result["message"],
                color=discord.Color.blue(),
            )

            if "new_admin" in result:
                embed.add_field(
                    name="👑 New Admin", value=result["new_admin"], inline=False
                )

            await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error leaving game: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to leave game: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="surrender", aliases=["forfeit", "giveup"])
    async def surrender_game(self, ctx: commands.Context):
        """Surrender the current game, ending it immediately with the opposite team winning."""
        try:
            session = self.bot.game_manager.get_game_by_user(ctx.author.id)
            if not session:
                embed = discord.Embed(
                    title="❌ Error",
                    description="You're not in any active game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            embed = discord.Embed(
                title="⚠️ Confirm Surrender",
                description=(
                    f"Are you sure you want to **surrender**?\n\n"
                    "🏳️ This will **immediately end the game**\n"
                    "🏆 The **opposite team will win**\n"
                    "❗ This action **cannot be undone**\n\n"
                    "React with ✅ to confirm or ❌ to cancel."
                ),
                color=discord.Color.orange(),
            )

            confirm_msg = await ctx.send(embed=embed)
            await confirm_msg.add_reaction("✅")
            await confirm_msg.add_reaction("❌")

            def check(reaction, user):
                return (
                    user == ctx.author
                    and str(reaction.emoji) in ["✅", "❌"]
                    and reaction.message.id == confirm_msg.id
                )

            try:
                reaction, user = await self.bot.wait_for(
                    "reaction_add", timeout=30.0, check=check
                )
            except:
                embed = discord.Embed(
                    title="⏰ Surrender Cancelled",
                    description="Surrender confirmation timed out.",
                    color=discord.Color.blue(),
                )
                await confirm_msg.edit(embed=embed)
                await confirm_msg.clear_reactions()
                return

            if str(reaction.emoji) == "❌":
                embed = discord.Embed(
                    title="❌ Surrender Cancelled",
                    description="Surrender cancelled. The game continues!",
                    color=discord.Color.blue(),
                )
                await confirm_msg.edit(embed=embed)
                await confirm_msg.clear_reactions()
                return

            await confirm_msg.clear_reactions()

            result = await self.bot.api_client.surrender(
                game_id=session.game_id, player_id=str(ctx.author.id)
            )

            embed = discord.Embed(
                title="🏳️ Game Surrendered",
                description=f"{ctx.author.mention} surrendered the game!",
                color=discord.Color.red(),
            )

            message = result.get("message", "")
            if message:
                embed.add_field(name="Result", value=message, inline=False)

            winner = result.get("winner", "")
            if winner:
                embed.add_field(
                    name="🏆 Winner",
                    value=f"**{winner.replace('_', ' ').title()}** team wins!",
                    inline=False,
                )

            await confirm_msg.edit(embed=embed)

        except Exception as e:
            logger.error(f"Error surrendering game: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to surrender game: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)
