from pathlib import Path

import pytest

from helioslate.config import AppConfig, ConfigStore


def test_config_round_trip(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.json")
    config = AppConfig(adapter_mode="live", history_enabled=False)
    store.save(config)
    loaded = store.load()
    assert loaded == config


def test_remote_server_requires_private_https_origin() -> None:
    config = AppConfig(remote_server_url="https://192.168.1.20:8765")
    assert config.remote_server_url == "https://192.168.1.20:8765"
    with pytest.raises(ValueError):
        AppConfig(remote_server_url="http://192.168.1.20:8765")
    with pytest.raises(ValueError):
        AppConfig(remote_server_url="https://example.com")
