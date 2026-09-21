# Backend

FastAPI game server. `src/game/` implements the structured game, `src/api/` provides HTTP/WebSocket endpoints, `config/` contains game settings and entity lists.

## Run

Install [Pixi](../README.md#install-pixi), then run from `backend/`:

```bash
pixi install
cp .env.example .env
pixi run start
```

The server listens on `127.0.0.1:8000`. API documentation is at `/docs`; game events use `/ws/games/{game_id}`. No database is required. Active games are in memory, so use one server worker and avoid restarting during a game.

For another port:

```bash
pixi run python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8222
```

Update the AI bot's `BACKEND_PORT` or the Discord bot's backend URLs accordingly.

## Configuration

Set these in `backend/.env` before starting:

| Variable | Purpose |
| --- | --- |
| `ENTITIES_CONFIG_FILE` | Path relative to `config/`, default `normal/en.yaml` |
| `SPYFALL_ADMIN_KEY` | Shared key for controlled role/entity assignments |
| `SPYFALL_TEST_MODE` | Short test timers; use `false` for normal runs |
| `DISABLE_GAME_HISTORY_FILES` | Set `true` to disable backend history files |

`config/normal/` has `en.yaml`, `id.yaml`, `zh.yaml`, and `arz.yaml`. `config/local_food/` and `config/local_location/` each have `id.yaml`, `zh.yaml`, and `arz.yaml`. English cultural runs reuse these lists with English prompts in the AI bot.

`config/default.yaml` sets player limits, entity pool size, timers, and history output. Histories are written to `game_history/`. General observer endpoints expose hidden game state; use this server in a trusted research environment.

## Tests

```bash
pixi run test
```
