# AI bot

LLM players and a Textual/Rich console for observing games and running experiments.

| Folder | Contents |
| --- | --- |
| `config/` | Three experiment categories, shared defaults, and model settings |
| `prompts/` | `en.yaml`, `id.yaml`, `zh.yaml`, and `arz.yaml` prompt templates |
| `src/autorun/` | Condition loading and sequential experiment execution |
| `src/llm/` | Model routing, prompt rendering, and response parsing |
| `src/game_manager/` | LLM player actions and game history |
| `src/api_client/` | Backend HTTP and WebSocket clients |
| `src/ui/` | Terminal interface |

## Run

Follow the [Pixi installation instructions](../README.md#install-pixi), start the backend, then run from `ai_bot/`:

```bash
pixi install
pixi run start
```

Set `OPENROUTER_API_KEY` in `ai_bot/.env`. The six research models are configured in [`config/models.yaml`](config/models.yaml). For direct OpenAI access, set `OPENAI_API_KEY` instead and use model IDs accepted by that provider. When both keys are set, OpenRouter takes precedence.

| Console command | Action |
| --- | --- |
| `create gemma12b gemma12b llama8b` | Create a three-player lobby |
| `start` | Start autonomous LLM play |
| `join GAME_ID gemma12b` | Observe a game and add an LLM player |
| `add llama8b` | Add a player before starting |
| `ai-types` | List configured models |
| `players`, `status`, `situation` | Inspect the game |
| `auth KEY` | Set the shared admin key; also loaded from `.env` |
| `assign-spy PLAYER_ID`, `assign-location Beach` | Fix roles/entities before starting |
| `autorun config/normal/en.yaml` | Run a condition's model pairings |
| `autorun-status` | Show experiment progress |
| `stop-autorun` | Stop after the current game and cancel remaining pairings |
| `help` | Show all commands |

The console is an admin/observer view and displays hidden roles. Use 3–8 players for interactive games. The model clients start playing when the game starts.

## Configuration

- `BACKEND_HOST` and `BACKEND_PORT`: backend connection, default `127.0.0.1:8000`.
- `SPYFALL_ADMIN_KEY`: same value as the backend, required for autorun and fixed assignments.
- `PROMPTS_FILE`: prompt file for interactive games; default `prompts/en.yaml`.
- `GAME_HISTORY_DIR` and `LOGS_DIR`: output folders for interactive games.

Autorun conditions select their own prompts and output folders. See [`config/README.md`](config/README.md) for category/language selection and single-matchup overrides. Set the corresponding backend entity file before launching a condition.

```bash
pixi run test
```
