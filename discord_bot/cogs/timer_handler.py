"""Timer handler cog for Discord SpyFall bot."""

import asyncio
import logging

import discord
from discord.ext import commands

logger = logging.getLogger(__name__)


class TimerHandler(commands.Cog):
    """Handles timer-related events and commands."""

    def __init__(self, bot):
        """Initialize exithe cog."""
        self.bot = bot

    @commands.command(name="callvote", aliases=["startvote"])
    async def call_vote(self, ctx: commands.Context):
        """Call for a vote to eliminate the spy."""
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

            await self.bot.api_client.call_vote(session.game_id)

            await ctx.message.add_reaction("✅")

        except Exception as e:
            logger.error(f"Error calling vote: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to call vote: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="tally", aliases=["countvotes"])
    async def tally_votes(self, ctx: commands.Context):
        """Tally the votes and determine the result."""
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

            await self.bot.api_client.tally_votes(session.game_id)

            await ctx.message.add_reaction("✅")

        except Exception as e:
            logger.error(f"Error tallying votes: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to tally votes: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)

    @commands.command(name="end", aliases=["quit", "stop"])
    async def end_game(self, ctx: commands.Context):
        """End the current game (creator only)."""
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

            if ctx.author.id != session.creator_id:
                embed = discord.Embed(
                    title="❌ Error",
                    description="Only the game creator can end the game.",
                    color=discord.Color.red(),
                )
                await ctx.send(embed=embed)
                return

            embed = discord.Embed(
                title="⚠️ Confirm Game Deletion",
                description="Are you sure you want to end this game? This cannot be undone.",
                color=discord.Color.orange(),
            )

            message = await ctx.send(embed=embed)
            await message.add_reaction("✅")
            await message.add_reaction("❌")

            def check(reaction, user):
                return (
                    user == ctx.author
                    and reaction.message.id == message.id
                    and str(reaction.emoji) in ["✅", "❌"]
                )

            try:
                reaction, user = await self.bot.wait_for(
                    "reaction_add", timeout=30.0, check=check
                )

                if str(reaction.emoji) == "✅":
                    await self.bot.api_client.delete_game(session.game_id)

                    await self.bot.websocket_manager.disconnect_from_game(
                        session.game_id
                    )

                    self.bot.game_manager.delete_game(session.game_id)

                    embed = discord.Embed(
                        title="🏁 Game Ended",
                        description=f"Game `{session.game_id}` has been ended.",
                        color=discord.Color.green(),
                    )
                    await message.edit(embed=embed)
                    await message.clear_reactions()
                else:
                    embed = discord.Embed(
                        title="❌ Cancelled",
                        description="Game deletion cancelled.",
                        color=discord.Color.blue(),
                    )
                    await message.edit(embed=embed)
                    await message.clear_reactions()

            except asyncio.TimeoutError:
                embed = discord.Embed(
                    title="⏰ Timeout",
                    description="Game deletion cancelled due to timeout.",
                    color=discord.Color.grey(),
                )
                await message.edit(embed=embed)
                await message.clear_reactions()

        except Exception as e:
            logger.error(f"Error ending game: {e}")
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to end game: {str(e)}",
                color=discord.Color.red(),
            )
            await ctx.send(embed=embed)
