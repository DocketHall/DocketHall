"""Settings are declared in ``app/env.py``, documented, and checked."""

import re

import pytest
from app.env import SettingError, Settings, settings, settings_table

from tests.support.paths import REPO

APP = REPO / "api" / "app"


def test_the_self_hosting_guide_lists_every_setting_as_declared():
    guide = (REPO / "docs" / "SELF_HOSTING.md").read_text(encoding="utf-8")
    listed = guide.split("<!-- settings:start -->\n")[1].split("\n<!-- settings:end -->")[0]
    # To update the guide, paste in the output of app.env.settings_table().
    assert listed == settings_table()


def test_settings_are_read_only_through_env():
    # Passed on to a subprocess, or read by a name held in a variable.
    allowed = {"db.py": 2, "main.py": 2, "pdf/check.py": 2, "pdf/typesetting.py": 2, "codification_parser/ocr_and_clean.py": 2}
    found = {}
    for path in APP.rglob("*.py"):
        name = path.relative_to(APP).as_posix()
        count = len(re.findall(r"os\.(?:environ|getenv)\b", path.read_text(encoding="utf-8")))
        if count and name != "env.py":
            found[name] = count
    assert found == allowed


def test_every_secret_read_by_name_is_declared():
    declared = {setting.name for setting in Settings.declared()}
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for name in re.findall(r'(?:read_env_or_file|read_secret)\(\s*"([A-Z0-9_]+)"', text):
            assert name.removesuffix("_FILE") in declared, f"{name} in {path.name}"


def test_a_setting_is_read_each_time(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert settings.demo_mode is True
    monkeypatch.setenv("DEMO_MODE", "false")
    assert settings.demo_mode is False
    monkeypatch.delenv("DB_POOL_MAX_SIZE", raising=False)
    assert settings.db_pool_max_size == 10


def test_every_wrong_value_is_reported_at_startup(monkeypatch):
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "ten")
    monkeypatch.setenv("MULTI_TENANT", "yes")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "sometimes")
    with pytest.raises(SettingError) as raised:
        settings.validate()
    for name in ("DB_POOL_MAX_SIZE", "MULTI_TENANT", "RATE_LIMIT_ENABLED"):
        assert name in str(raised.value)


@pytest.mark.parametrize("name", ["COOKIE_SECURE", "DEMO_MODE", "API_REPLICAS", "SMTP_PORT", "DAILY_DIGEST_ENABLED"])
def test_an_empty_value_counts_as_unset(monkeypatch, name):
    # docker-stack.yml passes many variables through as empty strings.
    monkeypatch.setenv(name, "")
    settings.validate()
