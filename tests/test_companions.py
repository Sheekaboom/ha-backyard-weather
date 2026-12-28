"""Installing the companions. The Marketplace itself is a stand-in here."""

import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))

pytest.importorskip("homeassistant")
from custom_components.backyard_weather import companions  # noqa: E402


class Repository:
    def __init__(self, error=None):
        self.data, self.error, self.installs = SimpleNamespace(installed=False), error, 0

    async def async_install_repository(self):
        self.installs += 1
        if self.error:
            raise self.error
        self.data.installed = True


def make(tmp_path, repository, accepted=("me",)):
    marketplace = SimpleNamespace(
        repositories=SimpleNamespace(get_by_full_name=lambda name: repository if name == "jpettitt/weather-radar-card" else None),
        warning_acceptances=dict.fromkeys(accepted),
    )

    async def job(f):
        return f()

    return SimpleNamespace(
        config=SimpleNamespace(path=lambda p: str(tmp_path / p)), async_add_executor_job=job,
        config_entries=SimpleNamespace(async_loaded_entries=lambda d: [SimpleNamespace(runtime_data=marketplace)] if d == "marketplace" else [], async_entries=lambda d: []),
    )


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(companions, "_announce", lambda *a: None)


def test_installs_once(tmp_path):
    repo = Repository()
    hass = make(tmp_path, repo)
    assert asyncio.run(companions.async_is_missing(hass, "radar"))
    asyncio.run(companions.async_install(hass, "radar"))
    asyncio.run(companions.async_install(hass, "radar"))
    assert repo.installs == 1
    assert not asyncio.run(companions.async_is_missing(hass, "radar"))


def test_respects_the_marketplace_warning(tmp_path):
    repo = Repository()
    with pytest.raises(companions.CompanionError, match="accept its warning"):
        asyncio.run(companions.async_install(make(tmp_path, repo, accepted=()), "radar"))
    assert repo.installs == 0


def test_explains_failures(tmp_path):
    with pytest.raises(companions.CompanionError, match="rate limit"):
        asyncio.run(companions.async_install(make(tmp_path, Repository(RuntimeError("rate limit"))), "radar"))
    with pytest.raises(companions.CompanionError, match="not ready"):
        asyncio.run(companions.async_install(make(tmp_path, None), "blitzortung"))


def test_the_marketplace_still_has_what_this_uses():
    # No skipping: if this moves, installing the companions breaks
    from homeassistant.components.marketplace import base, const
    from homeassistant.components.marketplace.repositories.base import Repository as Real

    assert hasattr(const, "SIGNAL_REPOSITORY_INSTALLED")
    assert hasattr(Real, "async_install_repository")
    assert hasattr(base.MarketplaceManager, "warning_acceptances")
