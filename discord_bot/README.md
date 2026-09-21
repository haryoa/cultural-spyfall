# Discord bot

Optional Discord interface for human games. `bot.py` starts the bot, `cogs/` contains commands and timer notifications, and the API/WebSocket clients connect to the backend.

## Setup

Create a Discord bot application, enable **Message Content Intent**, and invite it with the `bot` scope. Allow View Channel, Send Messages, Read Message History, Embed Links, and Add Reactions. Players should allow DMs for private role information.

Install [Pixi](../README.md#install-pixi), then run from `discord_bot/`:

```bash
pixi install
cp .env.example .env
```

Set `DISCORD_TOKEN` in `.env`. Set `FASTAPI_BASE_URL=http://127.0.0.1:8000` and `FASTAPI_WS_URL=ws://127.0.0.1:8000` to match the backend. Start the backend, then:

```bash
pixi run start
```

## Play

The creator runs `!spyfall create`. Other players run `!spyfall join`; the creator then runs `!spyfall start`. Games require 3–8 players.

**Targeting players:** For a human player, type `@` and select their Discord mention: `!ask @Alex your question` or `!vote @Alex`. For an AI bot (LLM player), use its exact display name in double quotes (`"`): `!ask "EXACT PLAYER NAME" your question` or `!vote "EXACT PLAYER NAME"`. Copy the AI player's name from `!spyfall players`; keep the quotes around names containing spaces.

| Command | Action |
| --- | --- |
| `!spyfall` | Show available commands |
| `!spyfall create`, `!spyfall join`, `!spyfall start` | Create, join, or start a game |
| `!spyfall players`, `!spyfall info` | Show players or your private role information |
| `!ask @player question`, `!answer text` | Ask or answer during your turn |
| `!vote @player`, `!vote skip` | Accuse a player or abstain during voting |
| `!guess entity`, `!skipguess` | Guess or skip when acting as spy |
| `!spyfall state`, `!spyfall scores`, `!spyfall recap` | Inspect progress and results |
| `!spyfall leave`, `!spyfall kick @player` | Leave or remove a player when permitted |
| `!surrender` | Surrender the game |

Use the separate AI console to add LLM players: `join GAME_ID gemma12b` joins an existing game and adds a player. Follow the phase prompts; turn permissions and timers are managed by the backend.

## Tests

```bash
pixi run test
```
