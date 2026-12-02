from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


class LLMConfig:
    def __init__(self, data: dict):
        self.base_url: str = data["base_url"]
        self.model: str = data["model"]
        self.api_key: str = data.get("api_key", "not-needed")


class ServerConfig:
    def __init__(self, data: dict):
        self.host: str = data.get("host", "0.0.0.0")
        self.port: int = data.get("port", 8930)


class Config:
    def __init__(self, data: dict):
        self.llm = LLMConfig(data["llm"])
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
