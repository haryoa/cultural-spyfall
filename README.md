<p align="center">
  <img src="docs/assets/logo.png" alt="Multicultural Spyfall logo" width="273">
</p>

# Multicultural Spyfall

Source code for **Multicultural Spyfall: Assessing LLMs through Dynamic Multilingual Social Deduction Game**.

**Paper:** [arXiv:2601.09017](https://arxiv.org/abs/2601.09017)

Approximately **9,000 match histories** are available in the [Multicultural Spyfall dataset on Hugging Face](https://huggingface.co/datasets/haryoaw/cultural-spyfall). Browse the recorded games there or download them for analysis.

## What can you do with it?

- **Test your own LLM.** Use any LLM exposed through an OpenAI-compatible Chat Completions API, including a model you host yourself. [Connect a custom model](#connect-your-own-llm) and run interactive games or YAML experiments.
- **Watch AI vs AI in the terminal.** Run `backend` and `ai_bot`, start a match, and follow the LLMs' questions, answers, votes, and guesses live in the Rich/Textual console. See [Run a game](#run-a-game).
- **Play with your friends on Discord, with no LLMs.** Run `backend` as the game server and `discord_bot` as the Discord interface. You can leave `ai_bot` off; no LLM API key is needed. Follow [Play through Discord](#play-through-discord).
- **Play with friends and AI together on Discord.** Run all three components, create a Discord lobby, and add LLM players from the AI console using the same game ID. Follow [Add LLM players](#4-add-llm-players-from-the-ai-console).


![AI game console](docs/assets/ai-bot-terminal.png)

| Folder | Contents |
| --- | --- |
| [`backend/`](backend/README.md) | Game rules, entities, timers, scoring, and FastAPI server |
| [`ai_bot/`](ai_bot/README.md) | LLM players, multilingual prompts, experiment configs, and terminal console |
| [`discord_bot/`](discord_bot/README.md) | Optional Discord interface for human players |

For further information, especially **component-specific settings**, read the README in each folder:

- [Backend settings](backend/README.md#configuration): entity lists, game rules, timers, admin keys, and history output.
- [AI bot settings](ai_bot/README.md#configuration): backend connection, language prompts, and output folders; see also the [experiment configuration guide](ai_bot/config/README.md) for YAML conditions and model pairings.
- [Discord bot setup and commands](discord_bot/README.md): bot token, backend HTTP/WebSocket addresses, permissions, and gameplay commands.

## Install Pixi

Pixi installs Python 3.12 and the dependencies for each component. Install it using the [official Pixi installer](https://github.com/prefix-dev/pixi#installation).

**Linux / macOS**

```bash
curl -fsSL https://pixi.sh/install.sh | sh
```

**Windows PowerShell**

```powershell
powershell -ExecutionPolicy ByPass -c "irm -useb https://pixi.sh/install.ps1 | iex"
```

Restart your terminal, then check `pixi --version`.

## Run a game

**Terminal 1 — backend**, starting from the repository root:

```bash
cd backend
pixi install
cp .env.example .env
pixi run admin-key
```

Put the generated key in `SPYFALL_ADMIN_KEY` in `backend/.env`. Use the same key in `ai_bot/.env` for controlled experiments. Then start the backend:

```bash
pixi run start
```

**Terminal 2 — AI console**, starting from the repository root:

```bash
cd ai_bot
pixi install
cp .env.example .env
```

Set `OPENROUTER_API_KEY` and the shared `SPYFALL_ADMIN_KEY` in `ai_bot/.env`, then:

```bash
pixi run start
```

Use `Copy-Item .env.example .env` in PowerShell. `.env` files store keys and runtime settings; Pixi manages the Python environment automatically. Copy the example files only on first setup.

Enter these commands in the console:

```text
create gemma12b gemma12b gemma12b gemma12b llama8b
start
```

`start` begins LLM play and provider API requests. Use `help`, `players`, or `status` to inspect the game; press **Ctrl+C** to quit. The backend runs at `http://127.0.0.1:8000`, with API documentation at `/docs`.

## Run experiments from YAML

An experiment uses **two files**: a backend entity list (the possible secret answers) and an AI condition YAML (the prompts, model pairing, and entities to play). Start the backend with the matching list, then run the condition from the AI console. The `entities_file` field does **not** reconfigure a running backend.

### First experiment: one game

1. Set `ENTITIES_CONFIG_FILE=normal/en.yaml` in `backend/.env`, and set the same nonempty `SPYFALL_ADMIN_KEY` in both component `.env` files.
2. From `backend/`, start the server with `pixi run start`.
3. Create the folder `ai_bot/config/custom/` and save this as `ai_bot/config/custom/quickstart.yaml`:

```yaml
entities_file: ../backend/config/normal/en.yaml
prompts_file: prompts/en.yaml
civilian_model: gemma12b
spy_model: llama8b
assigned_locations:
  - Beach
non_spy_count: 4
shuffle_player_order: true
```

4. From `ai_bot/`, start the console with `pixi run start`. Enter the following **inside the console**, not in your shell:

```text
autorun config/custom/quickstart.yaml
```

This runs one game: four Gemma civilians and one Llama spy at Beach, with shuffled seating. `autorun` creates and starts the game itself; do not also enter `create` or `start`.

```text
autorun-status
stop-autorun
```

`autorun-status` shows the current matchup's progress. `stop-autorun` finishes the current game and stops the remaining entities and queued matchups. The console log announces transitions between matchups. Ctrl+C exits the application immediately and may leave an incomplete game on the backend.

### Choose a built-in condition

[`ai_bot/config/`](ai_bot/config/README.md) contains `normal`, `local_food`, and `local_location` conditions. Prompt languages are English (`en`), Indonesian (`id`), Chinese (`zh`), and Egyptian Arabic (`arz`).

| AI condition, relative to `ai_bot/` | `ENTITIES_CONFIG_FILE`, relative to `backend/config/` |
| --- | --- |
| `config/normal/en.yaml` | `normal/en.yaml` |
| `config/normal/{id,zh,arz}.yaml` | `normal/{id,zh,arz}.yaml` |
| `config/local_food/{id,zh,arz}.yaml` | `local_food/{id,zh,arz}.yaml` |
| `config/local_location/{id,zh,arz}.yaml` | `local_location/{id,zh,arz}.yaml` |
| `config/local_food/en/{id,zh,arz}.yaml` | `local_food/{id,zh,arz}.yaml` |
| `config/local_location/en/{id,zh,arz}.yaml` | `local_location/{id,zh,arz}.yaml` |

Replace braces with one code; braces are not console syntax. English food/location conditions use English prompts with the existing cultural entity names, separately for each culture.

The selected prompt file requests the dialogue language: `en.yaml` requests English, `id.yaml` Indonesian, `zh.yaml` Simplified Chinese, and `arz.yaml` Egyptian Arabic. Autorun selects this file through the condition's `prompts_file`; interactive games use `PROMPTS_FILE` in `ai_bot/.env`.

Earlier versions of `prompts/en.yaml` mistakenly instructed models to speak Tagalog. The English prompt now requests English. Keep results generated with the old instruction separate from corrected English or Egyptian Arabic experiments; changing the prompt does not change saved dialogue.

For an Indonesian-food experiment, set this in `backend/.env` and restart the backend:

```dotenv
ENTITIES_CONFIG_FILE=local_food/id.yaml
```

Then enter in the AI console:

```text
autorun config/local_food/id.yaml
```

Each unmodified built-in condition runs **30 ordered model pairings × 30 entities = 900 games**. The six model aliases are `gemma12b`, `llama8b`, `qwen8b`, `qwen30b_thinking`, `gemini_flash`, and `gemini_pro`. Each pairing has four civilians of one model and one spy of another; reversing the roles is a separate pairing.

### YAML fields and path rules

| Field | Meaning |
| --- | --- |
| `entities_file` | Required path to the entity-list YAML; the backend must load the same list |
| `prompts_file` | Required path to a prompt YAML, such as `prompts/zh.yaml` |
| `civilian_model`, `spy_model` | Set both to different aliases in [`config/models.yaml`](ai_bot/config/models.yaml) for one pairing; omit both for all ordered pairings |
| `assigned_locations` | Exact entity names to play, in order; omit to play every entry in `entities_file` |
| `non_spy_count` | Number of civilians, from 2 to 7; total players = this number + one spy; default 4 |
| `shuffle_player_order` | Shuffle seating while retaining the designated spy model; default `true` |
| `auth_key` | Defaults to `${SPYFALL_ADMIN_KEY}`; keep credentials in `.env` |
| `game_history_dir`, `logs_dir` | Optional output-directory overrides |

Condition fields override [`ai_bot/config/defaults.yaml`](ai_bot/config/defaults.yaml). Changes to a condition/defaults file apply the next time you issue `autorun`; already queued configs keep their loaded settings.

**Paths:** the path after `autorun` is relative to your `ai_bot/` working directory. Paths *inside* a condition YAML are also relative to `ai_bot/`, even if that YAML is in `config/custom/`. Backend `ENTITIES_CONFIG_FILE` is relative to `backend/config/`. Absolute paths are also supported.

`assigned_locations` selects the secret entities to schedule. It does not narrow the candidate list shown to the spy: that list comes from the backend's entity file and pool-size setting. To change the candidate pool, create a different backend entity list.

## Change backend and AI bot settings

Both components load their own `.env` file. Exported shell variables take precedence over `.env`. Restart the affected component after changing its environment settings; keep the two services' admin keys and connection settings consistent.

### Use another backend port

From `backend/`, run:

```bash
pixi run python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8222
```

In `ai_bot/.env`, set:

```dotenv
BACKEND_HOST=127.0.0.1
BACKEND_PORT=8222
```

Restart the AI console with `pixi run start`. The API documentation is now at `http://127.0.0.1:8222/docs`. `pixi run start` in the backend always uses port 8000; changing the AI bot's `BACKEND_PORT` does not change the server port.

If using Discord with this server, update `discord_bot/.env` too:

```dotenv
FASTAPI_BASE_URL=http://127.0.0.1:8222
FASTAPI_WS_URL=ws://127.0.0.1:8222
```

### Select entities, prompts, and output folders

Example `backend/.env` settings:

```dotenv
ENTITIES_CONFIG_FILE=local_location/zh.yaml
SPYFALL_TEST_MODE=false
DISABLE_GAME_HISTORY_FILES=false
```

Example `ai_bot/.env` settings for interactive Chinese games on the same server:

```dotenv
BACKEND_HOST=127.0.0.1
BACKEND_PORT=8000
PROMPTS_FILE=prompts/zh.yaml
AI_PLAYER_NAME=Researcher
GAME_HISTORY_DIR=game_history/manual_zh
LOGS_DIR=logs/manual_zh
LOG_LEVEL=INFO
```

Keep your existing API/admin-key lines when editing these files. Interactive games use `PROMPTS_FILE`, `GAME_HISTORY_DIR`, and `LOGS_DIR`; autorun loads the condition's `prompts_file` and resolves its own output paths instead.

Other backend settings are in [`backend/config/default.yaml`](backend/config/default.yaml):

- `entities.max_entities_per_game`: maximum candidate pool size, initially 30.
- `timers.normal`: phase deadlines in seconds, generally 900 in the supplied configuration. Edit the existing phase entries and restart the backend to change them.
- `admin.game_history_directory`: backend history-output directory, relative to `backend/` when launched there.

Keep `SPYFALL_TEST_MODE=false` for regular LLM experiments; `true` selects short timers intended for testing. Use one backend worker because active games are held in memory. Restarting it discards active game state.

Model aliases, provider IDs, token limits, and request timeouts are configured in [`ai_bot/config/models.yaml`](ai_bot/config/models.yaml). Restart the AI console after editing this registry. Changing a model ID under an existing alias keeps your condition files usable. If adding an alias, add its `llm_configs` entry and matching `id_name_mapping` entry; conditions with no explicit pair will include it. Gameplay currently requests temperature `1.0` explicitly, so changing only the registry's `temperature` field does not change those calls.

### Connect your own LLM

Expose your model through an **OpenAI-compatible Chat Completions API** (`POST /v1/chat/completions`). The server must accept chat messages, `model`, `temperature`, and `max_tokens`, and return text in `choices[0].message.content`. The model should follow the action/JSON instructions in the game prompts.

In `ai_bot/.env`, configure your endpoint:

```dotenv
OPENROUTER_API_KEY=
OPENAI_API_KEY=YOUR_ENDPOINT_API_KEY
OPENAI_BASE_URL=http://127.0.0.1:8080/v1
```

Replace the URL and key with those for your model server. If the server does not require authentication, use a nonempty placeholder such as `OPENAI_API_KEY=local`. Clear any exported `OPENROUTER_API_KEY` too: OpenRouter takes precedence when its key is set. `OPENAI_BASE_URL` is the **model server** address; `BACKEND_HOST` and `BACKEND_PORT` still point to the Spyfall game server.

Add an alias inside the existing `llm_configs` mapping in `ai_bot/config/models.yaml`, and a matching entry inside `id_name_mapping`. This fragment shows the entries to add; keep the existing model entries:

```yaml
llm_configs:
  mymodel:
    model: your-served-model-id
    description: My custom LLM
    temperature: 1.0
    max_tokens: 8000
    request_timeout: 120
id_name_mapping:
  mymodel: mymodel
```

Set `model` to the exact ID accepted by your endpoint and adjust the token limit to what it supports. Restart the AI console, then enter:

```text
ai-types
create mymodel mymodel mymodel
start
```

This starts a three-player AI-vs-AI match using your model. To play against it on Discord, use `join GAME_ID mymodel mymodel` in the AI console after creating the Discord lobby, then start from Discord as described below.

For YAML experiments, use your new alias in `civilian_model` or `spy_model` alongside a different configured alias. Each AI console uses one model API endpoint, so every model ID in a matchup must be served through that endpoint. Adding an alias also includes it in conditions that expand all model pairs. Return to OpenRouter by setting `OPENROUTER_API_KEY` and selecting its model aliases.

## Create and run your own entities

### 1. Create an entity list

Create `backend/config/custom/` and save `backend/config/custom/campus.yaml` as UTF-8:

```yaml
entities:
  - Library
  - Lecture Hall
  - Cafeteria
  - Laboratory
  - Student Dormitory
  - Sports Center
  - Bookstore
  - Administration Office
```

Use a nonempty list of distinct, nonempty strings. Names may contain spaces and non-Latin characters. Keep exact spelling consistent with `assigned_locations`; quotes are useful for names containing YAML punctuation. The same schema works for foods, landmarks, and other secret entities despite the API using the word “location.”

For a controlled run, keep the list at or below `entities.max_entities_per_game`. If your list has 50 entries, increase that setting to at least 50 before running it. Otherwise the backend samples a smaller candidate pool, which can omit a secret entity assigned by autorun.

### 2. Load the list in the backend

Set in `backend/.env`:

```dotenv
ENTITIES_CONFIG_FILE=custom/campus.yaml
```

From `backend/`, restart using `pixi run start` (or the custom-port command above). Entity-file edits also require restarting the backend.

### 3. Create the experiment YAML

Create `ai_bot/config/custom/campus_en.yaml`:

```yaml
entities_file: ../backend/config/custom/campus.yaml
prompts_file: prompts/en.yaml
civilian_model: gemma12b
spy_model: llama8b
non_spy_count: 4
shuffle_player_order: true
```

This schedules eight games, one for every campus entity, using the selected model pairing. To schedule only two, add:

```yaml
assigned_locations:
  - Library
  - Cafeteria
```

To evaluate all six models against one another, omit `civilian_model` and `spy_model`: the eight-entity list then schedules 30 × 8 = 240 games.

### 4. Validate and run

From `ai_bot/`, validate the condition without starting games or calling a model provider:

```bash
pixi run python -c "import config; from src.autorun.config_loader import load_autorun_configs; runs = load_autorun_configs('config/custom/campus_en.yaml'); print(len(runs), 'matchups;', sum(len(run.assigned_locations) for run in runs), 'games')"
```

The shared admin key must already be set in `ai_bot/.env`. This checks the files, names, model aliases, and settings; it does not check which entity list a running backend has loaded.

Launch `pixi run start`, then enter:

```text
autorun config/custom/campus_en.yaml
```

## Common use cases

### Compare all models on a small entity subset

Keep the backend on `normal/en.yaml`. Save `ai_bot/config/custom/model_comparison.yaml`:

```yaml
entities_file: ../backend/config/normal/en.yaml
prompts_file: prompts/en.yaml
assigned_locations: [Beach, Hospital]
```

Run `autorun config/custom/model_comparison.yaml`. With six registered models this schedules 60 games, covering both role directions for every distinct pair.

### Compare prompt languages on the same cultural entities

Keep the backend on `local_food/id.yaml` and queue the Indonesian- and English-prompt conditions:

```text
autorun config/local_food/id.yaml config/local_food/en/id.yaml
```

Both use the same Indonesian food names; only the prompt language differs. With unmodified configs this schedules 1,800 games. For a smaller comparison, copy each condition into `config/custom/` and add the same `civilian_model`, `spy_model`, and `assigned_locations` fields to both.

You can likewise copy the campus condition and change `prompts_file` to `prompts/id.yaml`, `prompts/zh.yaml`, or `prompts/arz.yaml`. This changes the requested dialogue language, not the entity names. The surrounding game instructions may still be written in English. To compare translated entity names, create separate translated lists and restart the backend with each corresponding list.

### Compare group sizes or fixed versus shuffled seating

Save this as `ai_bot/config/custom/seven_players.yaml`, with the backend on `normal/en.yaml`:

```yaml
entities_file: ../backend/config/normal/en.yaml
prompts_file: prompts/en.yaml
civilian_model: qwen8b
spy_model: gemini_flash
assigned_locations: [Beach, Hospital]
non_spy_count: 6
shuffle_player_order: false
```

Run `autorun config/custom/seven_players.yaml`. This creates six Qwen civilians and one Gemini Flash spy. With shuffling disabled, the spy occupies the last seat. Copy the file, set `shuffle_player_order: true`, and queue both files to compare seating conditions. Use `non_spy_count: 2` for three-player games or `4` for five-player games.

### Run two different entity sets at once

Use separate backend processes on different ports and an AI console for each. In Linux/macOS shells, these per-command overrides take precedence over `.env`:

| Terminal / working directory | Shell command |
| --- | --- |
| Backend A / `backend/` | `ENTITIES_CONFIG_FILE=normal/en.yaml pixi run python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000` |
| Backend B / `backend/` | `ENTITIES_CONFIG_FILE=local_food/id.yaml pixi run python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8222` |
| AI A / `ai_bot/` | `BACKEND_PORT=8000 pixi run start` |
| AI B / `ai_bot/` | `BACKEND_PORT=8222 pixi run start` |

Enter `autorun config/normal/en.yaml` in AI A and `autorun config/local_food/id.yaml` in AI B. In PowerShell, set `$env:ENTITIES_CONFIG_FILE = 'local_food/id.yaml'` or `$env:BACKEND_PORT = '8222'` in the relevant terminal before the `pixi run` command. Each AI console must have the admin key used by its backend.

### Repeat a run or continue an interrupted experiment

Copy the condition under a new filename for a separate default output path, then issue `autorun` again. To continue only selected entities, set `assigned_locations` to the remaining names. For an interrupted model grid, also set `civilian_model` and `spy_model` to the pairing you want to continue; otherwise those entities run for every pairing again. There is no automatic checkpoint/resume or seed control; rerunning a condition schedules its entries again, and random seating/provider responses may differ.

To choose an explicit output directory, add these fields to a single-pair condition:

```yaml
game_history_dir: game_history/campus_repeat_02
logs_dir: logs/campus_repeat_02
```

An explicit directory is used as written for every pairing expanded from that condition. Omit overrides when you want automatic per-pair directories.

## Find outputs and resolve setup errors

Default autorun paths are `ai_bot/game_history/<condition>/<civilian>_vs_<spy>-spy/` and `ai_bot/logs/<condition>/<civilian>_vs_<spy>-spy/`. For the quickstart, the condition is `custom/quickstart`. The backend separately saves completed-game histories under its configured history directory. Keep the exact condition YAML, model registry, prompt files, and entity lists alongside the outputs you analyze.

| Symptom | Check |
| --- | --- |
| Connection refused | Backend is running; its launch port matches `BACKEND_PORT` |
| Invalid admin key | The same `SPYFALL_ADMIN_KEY` is loaded by both processes; restart after changing it |
| Entity rejected | Backend loaded the matching entity file; entity spelling is exact |
| File not found | Condition/prompt paths are relative to `ai_bot/`; backend entity paths are relative to `backend/config/` |
| More games than expected | Both model fields are omitted (all pairs), or `assigned_locations` is omitted (all entities) |
| Provider errors | API key, model ID, quota, and the game log |

## Play through Discord

*I enjoy watching my friends have fun playing with AI and confidently accuse the wrong player :D*

![Discord gameplay showing the game start, turn timer, and a player question](docs/assets/discord-gameplay.png)

The backend runs the game, the Discord bot accepts human actions and posts updates, and the AI console controls LLM players. Both clients connect to the **same backend and game ID**. Keep their terminals running throughout the match.

### 1. Create and invite your Discord bot

1. Open the [Discord Developer Portal](https://discord.com/developers/applications), select **New Application**, and name it, for example, `Multicultural Spyfall`.
2. Open **Bot**. Under **Token**, use **Reset Token** to generate a token, then save it for `discord_bot/.env`. Keep this token private.
3. On the same page, under **Privileged Gateway Intents**, enable **Message Content Intent** and save. This game reads text commands such as `!spyfall`.
4. Open **Installation**, enable **Guild Install**, and choose **Discord Provided Link**. Under the default settings for Guild Install, include the **bot** scope and allow **View Channels**, **Send Messages**, **Read Message History**, **Embed Links**, and **Add Reactions**.
5. Open the install link, choose **Add to server**, and select a server where you have **Manage Server** permission. Create a text channel such as `#spyfall` and ensure the bot has the permissions above in that channel.

See Discord's [app setup guide](https://docs.discord.com/developers/quick-start/getting-started) and [Message Content Intent documentation](https://github.com/discord/discord-api-docs/blob/main/developers/events/gateway.mdx) for portal details. This repository uses `!` prefix commands. Its Python bot connects to Discord through the Gateway; running all three components on your computer does not require a public backend URL or an interactions endpoint.

Before playing, each human should allow direct messages from members of this server so the bot can send their secret role and entity.

### 2. Start the backend and Discord bot

Install [Pixi](#install-pixi) first. Open separate terminals, starting each at the repository root. Copy `.env.example` only on first setup; use `Copy-Item .env.example .env` instead of `cp` in PowerShell.

**Terminal 1 — backend:**

```bash
cd backend
pixi install
cp .env.example .env
```

Set `ENTITIES_CONFIG_FILE=normal/en.yaml` in `backend/.env` for your first English game, then launch:

```bash
pixi run start
```

Check that `http://127.0.0.1:8000/docs` opens. To use a different entity list or port, follow [Change backend and AI bot settings](#change-backend-and-ai-bot-settings).

**Terminal 2 — Discord bot:**

```bash
cd discord_bot
pixi install
cp .env.example .env
```

Edit `discord_bot/.env`:

```dotenv
DISCORD_TOKEN=YOUR_DISCORD_BOT_TOKEN
FASTAPI_BASE_URL=http://127.0.0.1:8000
FASTAPI_WS_URL=ws://127.0.0.1:8000
```

Replace the token placeholder with the value from the Developer Portal. Both URLs must match the running backend; leave them as base URLs without `/docs` or `/ws/games`. Then run:

```bash
pixi run start
```

Wait for the backend-connected and bot-ready log messages. In `#spyfall`, send:

```text
!spyfall
```

The bot should reply with command help. For a game with only humans, continue to step 3 and skip step 4. LLM credentials are only needed when adding LLM players.

### 3. Create a lobby and invite humans

In the Discord game channel, the host sends:

```text
!spyfall create
```

This creates a game in **structured** mode and automatically joins the host. Copy the game ID from the bot's reply. Each additional human joins from their own Discord account in the same channel:

```text
!spyfall join
```

Check the lobby with:

```text
!spyfall players
```

A game needs **3–8 total players**, counting humans and LLMs together. For a human-only game, have at least three humans join, then go to step 5. For a mixed game, add LLMs before starting; for example, one human plus two LLMs makes a three-player game.

### 4. Add LLM players from the AI console

**Terminal 3 — AI console:**

```bash
cd ai_bot
pixi install
cp .env.example .env
```

Edit `ai_bot/.env`:

```dotenv
OPENROUTER_API_KEY=YOUR_OPENROUTER_API_KEY
BACKEND_HOST=127.0.0.1
BACKEND_PORT=8000
PROMPTS_FILE=prompts/en.yaml
```

Use your provider key and the same backend host/port as the Discord bot. For another language, select the corresponding prompt file and backend entity list. The shared `SPYFALL_ADMIN_KEY` described in [Run a game](#run-a-game) is needed for controlled assignments and YAML experiments; a normal Discord lobby uses random role/entity assignment.

Start the console:

```bash
pixi run start
```

Enter these commands **inside the AI console**. Replace `GAME_ID` with the ID copied from Discord:

```text
join GAME_ID gemma12b llama8b
players
```

This joins the existing Discord game as an observer and adds two LLM players. The console operator does not occupy another player slot. Use `ai-types` to list model aliases, or `add qwen8b` to add another LLM before the game starts, keeping the total at eight or fewer.

Return to Discord and use `!spyfall players` to confirm the humans and LLMs appear together. Keep the AI console running: it makes provider requests and submits LLM actions when their turns arrive. Its observer display exposes secret roles, so human players should play from Discord rather than watch that screen.

### 5. Start and play the match

The **Discord host** starts the game from the original channel:

```text
!spyfall start
```

Starting here sends human role information by DM. The connected AI console receives the start event and begins playing its LLMs automatically. Civilians know the secret entity and try to identify the spy; the spy tries to infer the entity from the questions and answers.

Follow the phase and turn announcements in the channel. In structured mode, the round-robin phase requires asking the next player in seating order; the backend enforces whose turn it is and which actions are available.

**Targeting players:** For a human player, type `@` and select their Discord mention, for example `!ask @Alex What would you usually do here?` or `!vote @Alex`. For an AI bot (LLM player), wrap its exact display name in double quotes (`"`), for example `!ask "EXACT PLAYER NAME" What would you usually do here?` or `!vote "EXACT PLAYER NAME"`. Copy the AI player's name from `!spyfall players`; keep the quotes around names containing spaces.

| When | Discord command | Example or guidance |
| --- | --- | --- |
| Your question turn | `!ask @player question` | `!ask @Alex What would you usually do here?` |
| Asking an LLM | `!ask "EXACT PLAYER NAME" question` | Copy the display name from `!spyfall players`; quote names containing spaces |
| Your answer turn | `!answer text` | `!answer I would usually come with friends.` |
| Voting phase | `!vote @player` or `!vote "EXACT PLAYER NAME"` | Use a mention for a human or the displayed name for an LLM |
| Abstaining during voting | `!vote skip` | Submit no accusation |
| Your spy-guess phase | `!guess entity` | Use the exact candidate name, for example `!guess Beach` |
| Skipping a spy guess when permitted | `!skipguess` | Continue to the next phase |
| Checking the current turn | `!spyfall state` | Shows phase, player order, and available actions |
| Retrieving your role | `!spyfall info` | Enable DMs first; this command falls back to posting in the channel if DMs are blocked |
| Inspecting results | `!spyfall scores`, `!spyfall recap` | Read scores and the available game recap |

Use the actual player names and entity candidates from your game in place of the examples. Send gameplay commands in the original game channel; ordinary chat does not submit an answer or vote. The bot posts game progress and the final result while the backend manages timers.

### Connection and gameplay troubleshooting

| Symptom | What to check |
| --- | --- |
| Bot is offline | `pixi run start` is still running in `discord_bot/`; the token is valid and the backend was started first |
| Bot is online but ignores commands | Enable Message Content Intent in the Developer Portal, restart the bot, and check the channel permissions and `!` prefix |
| Backend connection fails | All three components point to the same host and port; update both Discord URLs if the backend port changes |
| Commands work but live updates do not appear | `FASTAPI_WS_URL` uses `ws://` and the correct backend port; keep the bot process running |
| No role DM arrives | Allow DMs from the server before starting; after enabling them, request `!spyfall info` |
| LLM is missing or does not act | Join the correct game ID before starting, keep the AI console running, and inspect its provider-key/quota errors |
| Player target is rejected | Copy the exact display name, quote names with spaces, and ask the next player during round robin |
| Game is lost after restarting | Backend games and Discord channel mappings are held in memory; keep both services running for the whole match |

When hosting clients on different machines, replace `127.0.0.1` with the backend machine's reachable address in both clients and bind the backend to a reachable interface. On a trusted LAN, for example, launch it with `pixi run python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000`; use that machine's LAN IP in the client settings, not `0.0.0.0`.

The [Discord component README](discord_bot/README.md) has a shorter command reference.

## Tests

Run local tests from the repository root:

```bash
pixi run --manifest-path backend/pixi.toml test
pixi run --manifest-path ai_bot/pixi.toml test
pixi run --manifest-path discord_bot/pixi.toml test
```

## License

Unless otherwise noted, this repository's original source code and documentation are licensed under [Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/). See [LICENSE](LICENSE) for the full terms.
