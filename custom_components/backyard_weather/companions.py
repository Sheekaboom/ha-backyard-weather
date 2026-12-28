"""Installs the two projects this page builds on, when the user asks for it.

The Marketplace has no dependency feature and no action for this, so this asks
it the way its own Install button does. If a later version works differently,
the message in Repairs says what to install by hand.
"""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM

_LOGGER = logging.getLogger(__name__)

RADAR = "radar"
BLITZORTUNG = "blitzortung"
REPOSITORIES = {RADAR: "jpettitt/weather-radar-card", BLITZORTUNG: "mrk-its/homeassistant-blitzortung"}


class CompanionError(Exception):
    """A companion could not be installed. The text is for the user."""


def _repository(hass: HomeAssistant, name: str):
    entries = hass.config_entries.async_loaded_entries("marketplace")
    if not entries:
        return None, None
    marketplace = entries[0].runtime_data
    return marketplace, marketplace.repositories.get_by_full_name(REPOSITORIES[name])


async def async_is_missing(hass: HomeAssistant, name: str) -> bool:
    """Return whether a companion is not there, however it was installed."""
    if name == BLITZORTUNG:
        return not hass.config_entries.async_entries(BLITZORTUNG)
    try:
        _, repository = _repository(hass, name)
        if repository is not None and repository.data.installed:
            return False
    except Exception:  # noqa: BLE001 - fall back to looking for the file
        _LOGGER.debug("Could not ask the Marketplace", exc_info=True)

    www = Path(hass.config.path("www"))
    return not await hass.async_add_executor_job(lambda: any(www.rglob("weather-radar-card.js")))


async def async_install(hass: HomeAssistant, name: str) -> None:
    """Install a companion from the Marketplace, and set up Blitzortung."""
    if name == BLITZORTUNG and hass.config_entries.async_entries(BLITZORTUNG):
        return
    try:
        marketplace, repository = _repository(hass, name)
        if repository is None:
            raise CompanionError("the Marketplace is not ready or does not list it")
        if not repository.data.installed:
            # The Marketplace wants its warning read first. Setup screens don't say who
            # is using them, so as in its own update action, someone has to have accepted.
            if not marketplace.warning_acceptances:
                raise CompanionError("open Settings > Marketplace once and accept its warning first")
            _LOGGER.info("Installing %s", REPOSITORIES[name])
            await repository.async_install_repository()
            _announce(hass, repository)
    except CompanionError:
        raise
    except Exception as err:
        _LOGGER.exception("Could not install %s", REPOSITORIES[name])
        raise CompanionError(str(err) or type(err).__name__) from err
    if name == BLITZORTUNG:
        await _async_set_up_blitzortung(hass)


def _announce(hass: HomeAssistant, repository) -> None:
    """Let the Marketplace add its update entity for the new download."""
    try:
        from homeassistant.components.marketplace.const import SIGNAL_REPOSITORY_INSTALLED  # noqa: PLC0415
        from homeassistant.helpers.dispatcher import async_dispatcher_send  # noqa: PLC0415

        async_dispatcher_send(hass, SIGNAL_REPOSITORY_INSTALLED, repository)
    except ImportError:
        _LOGGER.debug("No install signal in this version")


async def _async_set_up_blitzortung(hass: HomeAssistant) -> None:
    """Add Blitzortung for the home zone, with settings that suit the page."""
    flows = hass.config_entries.flow
    try:
        result = await flows.async_init(BLITZORTUNG, context={"source": SOURCE_USER})
        for answer in ({"config_type": "entity"}, {"location_entity": "zone.home"}):
            if result["type"] is not FlowResultType.FORM:
                break
            result = await flows.async_configure(result["flow_id"], answer)
        if result["type"] is FlowResultType.FORM:
            flows.async_abort(result["flow_id"])
        if result["type"] is not FlowResultType.CREATE_ENTRY:
            raise CompanionError("it is downloaded, but has to be added under Devices & services")
        entry = result["result"]
        wanted = {"radius": 60 if hass.config.units is US_CUSTOMARY_SYSTEM else 100, "time_window": 30, "max_tracked_lightnings": 300}
        hass.config_entries.async_update_entry(entry, options={**entry.options, **{k: v for k, v in wanted.items() if k in entry.options}})
    except CompanionError:
        raise
    except Exception as err:
        _LOGGER.exception("Could not set up Blitzortung")
        raise CompanionError("it is downloaded, but Home Assistant needs a restart before it can be added") from err
