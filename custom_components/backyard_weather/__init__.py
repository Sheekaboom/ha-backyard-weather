"""Weather page: Ecowitt station, online models, lightning and alerts."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from .companions import REPOSITORIES
from .const import CONF_OVERVIEW, DASHBOARD_URL, DOMAIN, STATIC_URL
from .hub import BackyardWeatherEntry, Hub

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR, Platform.SWITCH, Platform.WEATHER]
FILES = Path(__file__).parent / "frontend"


async def async_setup_entry(hass: HomeAssistant, entry: BackyardWeatherEntry) -> bool:
    """Set up the page."""
    hub = entry.runtime_data = Hub(hass, entry)
    entry.async_on_unload(hub.async_stop)  # first, so that a failed start leaves nothing running
    await hub.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await _async_add_page(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BackyardWeatherEntry) -> bool:
    """Unload the page."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: BackyardWeatherEntry) -> None:
    """Forget what was learned."""
    await _async_set_resource(hass, None)
    await Store(hass, 1, DOMAIN).async_remove()
    for name in ("ecowitt", *REPOSITORIES):
        ir.async_delete_issue(hass, DOMAIN, f"missing_{name}")


async def _async_set_resource(hass: HomeAssistant, url: str | None) -> None:
    """Keep one dashboard resource for the cards, or none."""
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA  # noqa: PLC0415

        resources = hass.data[LOVELACE_DATA].resources
        if not hasattr(resources, "async_create_item"):
            return  # resources are kept in YAML, which is the user's own
        await resources.async_get_info()  # loads them
        ours = [r for r in resources.async_items() if r["url"].startswith(f"{STATIC_URL}/")]
        for extra in ours[1 if url else 0:]:
            await resources.async_delete_item(extra["id"])
        if url and not ours:
            await resources.async_create_item({"res_type": "module", "url": url})
        elif url and ours[0]["url"] != url:
            await resources.async_update_item(ours[0]["id"], {"res_type": "module", "url": url})
    except Exception:
        _LOGGER.exception("Could not add the cards as a dashboard resource. Reload open browsers instead")


async def _async_add_page(hass: HomeAssistant, entry: BackyardWeatherEntry) -> None:
    """Load the cards and put the page in the sidebar."""
    if not hass.data.get(f"{DOMAIN}_static"):
        await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(FILES), False)])
        hass.data[f"{DOMAIN}_static"] = True
    # The version in the address makes browsers fetch the new cards after an update
    version = (await async_get_integration(hass, DOMAIN)).version
    overview = int(entry.options.get(CONF_OVERVIEW, True))
    url = f"{STATIC_URL}/wx-cards.js?v={version}&overview={overview}"
    frontend.add_extra_js_url(hass, url)
    entry.async_on_unload(lambda: frontend.remove_extra_js_url(hass, url))
    # That reaches pages opened from now on. A dashboard resource also reaches an
    # app or browser that was already open when this was installed.
    await _async_set_resource(hass, url)

    # Home Assistant has no public way for an integration to add a dashboard, so
    # a change there must not take the sensors and alerts down with it.
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA  # noqa: PLC0415
        from homeassistant.components.lovelace.dashboard import LovelaceYAML  # noqa: PLC0415

        dashboards = hass.data[LOVELACE_DATA].dashboards
        dashboards[DASHBOARD_URL] = LovelaceYAML(
            hass, DASHBOARD_URL, {"mode": "yaml", "title": "Weather", "filename": str(FILES / "dashboard.yaml")}
        )
        frontend.async_register_built_in_panel(
            hass, "lovelace", sidebar_title="Weather", sidebar_icon="mdi:weather-partly-lightning",
            frontend_url_path=DASHBOARD_URL, config={"mode": "yaml"}, update=True,
        )
    except Exception:
        _LOGGER.exception("Could not add the Weather page to the sidebar. Its entities still work")
        return

    def remove() -> None:
        frontend.async_remove_panel(hass, DASHBOARD_URL, warn_if_unknown=False)
        dashboards.pop(DASHBOARD_URL, None)

    entry.async_on_unload(remove)
