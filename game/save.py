"""Save / load the whole game as one JSON file under saves/."""

import json
import os

from . import config

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_DIR = os.path.join(PROJECT_ROOT, "saves")


def save_path(name):
    safe = "".join(ch for ch in name if ch.isalnum() or ch in "-_ ").strip() or "game"
    return os.path.join(SAVE_DIR, safe + ".json")


def list_saves():
    if not os.path.isdir(SAVE_DIR):
        return []
    names = [f[:-5] for f in os.listdir(SAVE_DIR) if f.endswith(".json")]
    return sorted(names, key=lambda n: os.path.getmtime(save_path(n)), reverse=True)


def save_game(state, name=None):
    """Write atomically (temp file then rename) so a crash can't corrupt a save."""
    if not os.path.isdir(SAVE_DIR):
        os.makedirs(SAVE_DIR)
    path = save_path(name or state.save_name)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state.to_dict(), f, indent=2)
    os.replace(tmp, path)
    return path


def load_game(name):
    from .game import GameState
    with open(save_path(name)) as f:
        data = json.load(f)
    if data.get("version") != config.SAVE_VERSION:
        raise ValueError("Save version {} not supported (expected {}).".format(
            data.get("version"), config.SAVE_VERSION))
    return GameState.from_dict(data)
