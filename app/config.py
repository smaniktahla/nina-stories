import os
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


class LLMConfig:
    def __init__(self, data: dict):
        self.base_url: str = data["base_url"]
        self.model: str = data["model"]
        self.api_key: str = data.get("api_key", "not-needed")


class ImageConfig:
    def __init__(self, data: dict):
        self.enabled: bool = data.get("enabled", False)
        # "gemini" (Gemini 2.5 Flash Image, aka "nano banana" - has a free tier) or
        # "openai" (any OpenAI-compatible images/generations endpoint).
        self.provider: str = data.get("provider", "gemini")
        default_base_url = {
            "gemini": "https://generativelanguage.googleapis.com/v1beta",
            "openai": "https://api.openai.com/v1",
        }.get(self.provider, "")
        default_model = {
            "gemini": "gemini-2.5-flash-image",
            "openai": "gpt-image-1",
        }.get(self.provider, "")
        self.base_url: str = data.get("base_url", default_base_url)
        self.model: str = data.get("model", default_model)
        self.size: str = data.get("size", "1024x1024")
        # Prefer an env var so the key never has to live in config.yaml (gitignored
        # anyway, but an env var keeps it out of any local file entirely).
        self.api_key: str = os.environ.get("IMAGE_API_KEY", data.get("api_key", ""))


class ServerConfig:
    def __init__(self, data: dict):
        self.host: str = data.get("host", "0.0.0.0")
        self.port: int = data.get("port", 8930)


class Config:
    def __init__(self, data: dict):
        self.llm = LLMConfig(data["llm"])
        self.image = ImageConfig(data.get("image", {}))
        self.db_path: Path = REPO_ROOT / data.get("db_path", "data/stories.db")
        self.server = ServerConfig(data.get("server", {}))


def load_config() -> Config:
    path = REPO_ROOT / "config.yaml"
    if not path.exists():
        path = REPO_ROOT / "config.example.yaml"
    with open(path) as f:
        data = yaml.safe_load(f)
    return Config(data)


config = load_config()
