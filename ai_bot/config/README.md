# Experiment configs

```text
config/
├── models.yaml             # Six model aliases, provider IDs, and sampling settings
├── defaults.yaml           # Shared admin key reference, player count, and seating shuffle
├── normal/
│   ├── en.yaml
│   ├── id.yaml
│   ├── zh.yaml
│   └── arz.yaml
├── local_food/
│   ├── en/                 # id.yaml, zh.yaml, arz.yaml: English prompts per culture
│   ├── id.yaml
│   ├── zh.yaml
│   └── arz.yaml
└── local_location/
    ├── en/                 # id.yaml, zh.yaml, arz.yaml: English prompts per culture
    ├── id.yaml
    ├── zh.yaml
    └── arz.yaml
```

Each condition references an entity file in `backend/config/` and a prompt file in `ai_bot/prompts/`. No entity lists or per-model matchups are duplicated here. `en`, `id`, `zh`, and `arz` identify the prompt language. For English food/location runs, select a culture inside `en/`; entity names remain in their source language.

The prompt file determines the requested dialogue language:

| Prompt file | Requested dialogue |
| --- | --- |
| `prompts/en.yaml` | English |
| `prompts/id.yaml` | Indonesian (Bahasa Indonesia) |
| `prompts/zh.yaml` | Simplified Chinese |
| `prompts/arz.yaml` | Egyptian Arabic |

The surrounding game instructions may be written in English. Entity culture and dialogue language are selected separately: for example, `config/local_food/arz.yaml` requests Egyptian Arabic, while `config/local_food/en/arz.yaml` requests English with the same Egyptian foods.

Set the matching backend `ENTITIES_CONFIG_FILE`, then enter a condition in the AI console:

```text
autorun config/normal/en.yaml
```

By default, every ordered pair of different models in `models.yaml` is run: four civilians of one model against one spy of another. Six models give 30 pairings. Each pairing plays every entity once, with seating shuffled. Outputs are separated by condition and model pair.

## Short or custom runs

For a single game, a condition can contain:

```yaml
entities_file: ../backend/config/normal/en.yaml
prompts_file: prompts/en.yaml
civilian_model: gemma12b
spy_model: llama8b
assigned_locations: [Beach]
```

Paths inside condition YAMLs are relative to `ai_bot/`. `assigned_locations` must use exact names from the selected entity file. Omit it to use the whole list; omit both model fields to run all ordered pairings.

Optional settings override `defaults.yaml`: `non_spy_count` (2–7), `shuffle_player_order` (`true`/`false`), `auth_key`, `game_history_dir`, and `logs_dir`. Keep `auth_key: ${SPYFALL_ADMIN_KEY}` and set the environment variable to the same value in both services.

Use `stop-autorun` to stop after the current game. Multiple paths are accepted by `autorun`; they must use the backend's currently loaded entity set. Restart the backend when changing entity sets.
