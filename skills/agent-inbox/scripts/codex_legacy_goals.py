"""Opt-in Codex CLI profile for Terra thread goals on Codex 0.180."""
import json
import os
from pathlib import Path
import tempfile

MODEL = "gpt-6.1-terra"


def catalog(home):
    entries = json.loads((home / "models_cache.json").read_text(encoding="utf8"))["models"]
    models = [item for item in entries if item["slug"] == MODEL]
    if len(models) != 1 or any(item["effort"] == "persistent"
                              for item in models[0]["supported_reasoning_levels"]):
        raise ValueError("Expected one Terra model without Persistent effort")
    path = home / "terra-models.json"
    data = json.dumps({"models": models}, ensure_ascii=False)
    if not path.is_file() or path.read_text(encoding="utf8") != data:
        with tempfile.NamedTemporaryFile("w", dir=home, encoding="utf8", delete=False) as tmp:
            tmp.write(data)
        os.replace(tmp.name, path)
    return path


def prepare_profile(home):
    path = catalog(home)
    name = "agent-inbox-terra"
    profile = home / (name + ".config.toml")
    settings = (f'model = "{MODEL}"\nmodel_reasoning_effort = "medium"\n'
                f'model_catalog_json = {json.dumps(str(path), ensure_ascii=False)}\n')
    if not profile.exists():
        with profile.open("x", encoding="utf8") as out:
            out.write(settings)
    if profile.read_text(encoding="utf8") != settings:
        raise ValueError(f"Existing profile differs: {profile}")
    return name


def main():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    try:
        profile = prepare_profile(home)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise SystemExit(f"Cannot prepare Terra catalog from {home}/models_cache.json: {exc}") from exc
    os.execvp("codex", ["codex", "--profile", profile])


if __name__ == "__main__":
    main()
