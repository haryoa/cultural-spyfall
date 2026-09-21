"""Expand an experiment condition into ordered civilian/spy model matchups."""

import os
import re
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
from typing import Optional

import yaml

COMPONENT_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = COMPONENT_DIR / "config"


@dataclass
class AutorunConfig:
    """One matchup, played once for each selected entity."""

    auth_key: str
    players: list[str]
    assigned_spy_idx: int
    assigned_locations: list[str]
    shuffle_player_order: bool = True
    prompts_file: Optional[str] = None
    game_history_dir: Optional[str] = None
    logs_dir: Optional[str] = None
    name: str = ""

    def get_spy_model_type(self) -> str:
        return self.players[self.assigned_spy_idx]

    def get_original_spy_player_id(self) -> str:
        return f"player_{self.assigned_spy_idx}_{self.get_spy_model_type()}"

    def validate(self) -> None:
        if not 3 <= len(self.players) <= 8:
            raise ValueError("A game requires 3–8 players")
        if not 0 <= self.assigned_spy_idx < len(self.players):
            raise ValueError("assigned_spy_idx is outside the player list")
        if not isinstance(self.auth_key, str) or not self.auth_key.strip():
            raise ValueError("Set SPYFALL_ADMIN_KEY in ai_bot/.env or the shell")
        for name, values in [
            ("players", self.players),
            ("assigned_locations", self.assigned_locations),
        ]:
            if not values or any(
                not isinstance(value, str) or not value.strip() for value in values
            ):
                raise ValueError(f"{name} must contain nonempty strings")
        if len(set(self.assigned_locations)) != len(self.assigned_locations):
            raise ValueError("assigned_locations contains duplicate entities")


def _read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        data = yaml.safe_load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping")
    return data


def _component_path(value: str) -> Path:
    return (COMPONENT_DIR / value).resolve()


def _auth_key(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("auth_key must be a string")
    if value.startswith("${"):
        match = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", value)
        if not match:
            raise ValueError("auth_key must be a key or ${ENVIRONMENT_VARIABLE}")
        variable = match.group(1)
        value = os.getenv(variable, "")
        if not value:
            raise ValueError(f"Set {variable} in ai_bot/.env or the shell")
    return value


def load_autorun_configs(yaml_path: str) -> list[AutorunConfig]:
    """Load a condition; paths inside YAML are relative to the ai_bot directory.

    By default, every ordered pair of distinct registered models is evaluated.
    Set civilian_model and spy_model together to run a single matchup.
    """
    path = Path(yaml_path).resolve()
    defaults = _read_yaml(CONFIG_DIR / "defaults.yaml")
    data = defaults | _read_yaml(path)
    allowed = {
        "auth_key",
        "non_spy_count",
        "shuffle_player_order",
        "entities_file",
        "prompts_file",
        "civilian_model",
        "spy_model",
        "assigned_locations",
        "game_history_dir",
        "logs_dir",
    }
    unknown = data.keys() - allowed
    if unknown:
        raise ValueError(f"Unknown condition fields: {', '.join(sorted(unknown))}")
    for field in ["entities_file", "prompts_file"]:
        if not isinstance(data.get(field), str) or not data[field].strip():
            raise ValueError(f"{field} is required")
    count = data.get("non_spy_count", 4)
    if type(count) is not int or not 2 <= count <= 7:
        raise ValueError("non_spy_count must be an integer between 2 and 7")
    shuffle = data.get("shuffle_player_order", True)
    if type(shuffle) is not bool:
        raise ValueError("shuffle_player_order must be true or false")
    key = _auth_key(data.get("auth_key", "${SPYFALL_ADMIN_KEY}"))
    entities = _read_yaml(_component_path(data["entities_file"])).get("entities")
    if (
        not isinstance(entities, list)
        or not entities
        or any(not isinstance(x, str) or not x.strip() for x in entities)
    ):
        raise ValueError("entities_file must contain a nonempty entities list")
    locations = data.get("assigned_locations", entities)
    if (
        not isinstance(locations, list)
        or not locations
        or any(not isinstance(x, str) for x in locations)
    ):
        raise ValueError("assigned_locations must be a nonempty list of entity names")
    if not set(locations) <= set(entities):
        raise ValueError("assigned_locations contains names absent from entities_file")
    prompts = _component_path(data["prompts_file"])
    if not prompts.is_file():
        raise ValueError(f"Prompt file does not exist: {data['prompts_file']}")
    models = list(_read_yaml(CONFIG_DIR / "models.yaml")["llm_configs"])
    civilian, spy = data.get("civilian_model"), data.get("spy_model")
    if (civilian is None) != (spy is None):
        raise ValueError("Set civilian_model and spy_model together")
    if civilian is not None:
        if civilian not in models or spy not in models:
            raise ValueError("Select model aliases from config/models.yaml")
        if civilian == spy:
            raise ValueError("civilian_model and spy_model must differ")
        pairs = [(civilian, spy)]
    else:
        pairs = list(permutations(models, 2))
    try:
        condition = path.relative_to(CONFIG_DIR).with_suffix("").as_posix()
    except ValueError:
        condition = path.stem
    configs = []
    for civilian, spy in pairs:
        name = f"{condition}/{civilian}_vs_{spy}-spy"
        cfg = AutorunConfig(
            auth_key=key,
            players=[civilian] * count + [spy],
            assigned_spy_idx=count,
            assigned_locations=list(locations),
            shuffle_player_order=shuffle,
            prompts_file=str(prompts),
            game_history_dir=str(
                _component_path(data.get("game_history_dir", f"game_history/{name}"))
            ),
            logs_dir=str(_component_path(data.get("logs_dir", f"logs/{name}"))),
            name=name,
        )
        cfg.validate()
        configs.append(cfg)
    return configs
