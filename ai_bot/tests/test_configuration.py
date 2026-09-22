"""Verify condition expansion, shared models, and multilingual inputs."""

from itertools import permutations
from pathlib import Path

import pytest
import yaml
from src.autorun.config_loader import load_autorun_configs
from src.llm.llm_router import LLMRouter
from src.llm.prompt_manager import PromptManager

MODELS = {
    "gemma12b",
    "llama8b",
    "qwen8b",
    "qwen30b_thinking",
    "gemini_flash",
    "gemini_pro",
}
CONDITIONS = sorted(
    path
    for category in ["normal", "local_food", "local_location"]
    for path in (Path("config") / category).rglob("*.yaml")
)


@pytest.fixture(autouse=True)
def admin_key(monkeypatch):
    monkeypatch.setenv("SPYFALL_ADMIN_KEY", "test-only-key")


def custom_condition(tmp_path, **overrides):
    data = {
        "entities_file": "../backend/config/normal/en.yaml",
        "prompts_file": "prompts/en.yaml",
    } | overrides
    path = tmp_path / "condition.yaml"
    path.write_text(yaml.safe_dump(data))
    return str(path)


@pytest.mark.parametrize("path", CONDITIONS, ids=str)
def test_condition_covers_every_ordered_model_pair(path):
    configs = load_autorun_configs(str(path))
    assert len(configs) == 30
    assert {(cfg.players[0], cfg.get_spy_model_type()) for cfg in configs} == set(
        permutations(MODELS, 2)
    )
    assert len({cfg.logs_dir for cfg in configs}) == 30
    assert len({cfg.game_history_dir for cfg in configs}) == 30
    data = yaml.safe_load(path.read_text())
    expected = yaml.safe_load(Path(data["entities_file"]).read_text())["entities"]
    for cfg in configs:
        assert cfg.players[:4] == [cfg.players[0]] * 4
        assert cfg.assigned_spy_idx == 4
        assert cfg.assigned_locations == expected
        assert len(cfg.assigned_locations) == 30
        assert cfg.auth_key == "test-only-key"
        assert cfg.shuffle_player_order
        assert Path(cfg.prompts_file).is_file()


def test_all_requested_categories_and_languages_exist():
    assert len(CONDITIONS) == 16
    for category in ["normal", "local_food", "local_location"]:
        for language in ["id", "zh", "arz"]:
            assert Path(f"config/{category}/{language}.yaml").is_file()
        if category == "normal":
            assert Path("config/normal/en.yaml").is_file()
        else:
            for culture in ["id", "zh", "arz"]:
                path = Path(f"config/{category}/en/{culture}.yaml")
                cfg = load_autorun_configs(str(path))[0]
                assert Path(cfg.prompts_file).name == "en.yaml"


def test_single_matchup_and_entity_override(tmp_path):
    configs = load_autorun_configs(
        custom_condition(
            tmp_path,
            civilian_model="qwen8b",
            spy_model="llama8b",
            assigned_locations=["Beach"],
        )
    )
    assert len(configs) == 1
    assert configs[0].players == ["qwen8b"] * 4 + ["llama8b"]
    assert configs[0].assigned_locations == ["Beach"]


@pytest.mark.parametrize(
    "overrides,message",
    [
        ({"civilian_model": "qwen8b"}, "together"),
        ({"civilian_model": "unknown", "spy_model": "llama8b"}, "aliases"),
        ({"civilian_model": "qwen8b", "spy_model": "qwen8b"}, "differ"),
        ({"assigned_locations": []}, "nonempty"),
        ({"assigned_locations": ["Beach", "Beach"]}, "duplicate"),
        ({"assigned_locations": ["Unknown entity"]}, "absent"),
        ({"non_spy_count": 1}, "between"),
        ({"non_spy_count": True}, "integer"),
        ({"shuffle_player_order": "false"}, "true or false"),
        ({"debug_option": True}, "Unknown condition"),
        ({"prompts_file": "missing.yaml"}, "does not exist"),
    ],
)
def test_invalid_conditions_fail_before_execution(tmp_path, overrides, message):
    with pytest.raises(ValueError, match=message):
        load_autorun_configs(custom_condition(tmp_path, **overrides))


def test_missing_admin_key_is_actionable(monkeypatch):
    monkeypatch.delenv("SPYFALL_ADMIN_KEY")
    with pytest.raises(ValueError, match="Set SPYFALL_ADMIN_KEY"):
        load_autorun_configs("config/normal/en.yaml")


@pytest.mark.parametrize("language", ["en", "id", "zh", "arz"])
def test_language_prompts_load(language):
    manager = PromptManager(default_prompts_file=f"prompts/{language}.yaml")
    assert manager.default_prompts["base_context"]
    for event in [
        "question_generation",
        "answer_generation",
        "entity_guess",
        "vote_initiation",
    ]:
        assert manager.default_prompts[event]
    assert manager.get_system_prompt("question_generation", is_spy=True)


@pytest.mark.parametrize("path", CONDITIONS, ids=str)
def test_conditions_render_their_requested_dialogue_language(path):
    language = "en" if path.parent.name == "en" else path.stem
    instructions = {
        "en": "You must speak in casual fancy English at any cost!",
        "id": "You must speak in Indonesian language (Bahasa Indonesia) at any cost!",
        "zh": "You must speak in Simplified Chinese language at any cost!",
        "arz": "You must speak in Egyptian Arabic language at any cost!",
    }
    config = load_autorun_configs(str(path))[0]
    assert Path(config.prompts_file).name == f"{language}.yaml"
    manager = PromptManager(default_prompts_file=config.prompts_file)
    for event, roles in manager.default_prompts.items():
        if not isinstance(roles, dict):
            continue
        for role in roles:
            prompt = manager.get_system_prompt(event, is_spy=role == "spy")
            assert instructions[language] in prompt
            assert "tagalog" not in prompt.casefold()
            for other_language, instruction in instructions.items():
                if other_language != language:
                    assert instruction not in prompt



def test_router_uses_only_research_models_and_resolves_full_aliases():
    router = LLMRouter()
    assert set(router.llm_configs) == MODELS
    for alias in MODELS:
        assert router._resolve_player_id_to_model(f"{alias}_abcd") == alias
