"""Configurações centrais via pydantic-settings."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Steam
    steam_api_key: str = Field(default="", alias="STEAM_API_KEY")
    steam_id: str = Field(default="", alias="STEAM_ID")

    # FACEIT (opcional)
    faceit_api_key: str = Field(default="", alias="FACEIT_API_KEY")
    faceit_player_id: str = Field(default="", alias="FACEIT_PLAYER_ID")

    # Leetify
    leetify_api_key: str = Field(default="", alias="LEETIFY_API_KEY")

    # Paths
    demos_dir: Path = Field(default=Path("data/demos"), alias="DEMOS_DIR")
    raw_dir: Path = Field(default=Path("data/raw"), alias="RAW_DIR")
    processed_dir: Path = Field(default=Path("data/processed"), alias="PROCESSED_DIR")
    maps_dir: Path = Field(default=Path("data/maps/radar"), alias="MAPS_DIR")
    leetify_cache_dir: Path = Field(default=Path("data/raw/leetify"), alias="LEETIFY_CACHE_DIR")

    def ensure_dirs(self) -> None:
        for d in (self.demos_dir, self.raw_dir, self.processed_dir, self.maps_dir, self.leetify_cache_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
