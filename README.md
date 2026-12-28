# Backyard Weather

A Home Assistant weather page built around your own Ecowitt station (GW1200, GW2000, GW3000 and others), for wall screens and phones.

- Current conditions and feels-like temperature from your station, updated as each reading arrives
- Animated radar on its own tab, with wind, lightning and warning overlays, and an optional quick look on the main page
- Nearest lightning, its direction, and whether the storm is approaching
- 24-hour forecast tuned by your station, rain for the next 3 hours, and a 10-day outlook
- National Weather Service alerts, with hail alerts to your phone
- Fire danger now, hour by hour for two days, and day by day for a week, from your station, recent rain and snow on the ground

**[How it works, in charts](docs/how-it-works.md)**: [24-hour forecast](docs/how-it-works.md#24-hour-forecast) · [hail alerts](docs/how-it-works.md#hail-alerts) ·
[lightning](docs/how-it-works.md#lightning) · [fire danger](docs/how-it-works.md#fire-danger)

**[How the data is combined](docs/algorithms.md)**: every formula and number, with flow charts, for improving them

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/charts/overview-dark.svg">
  <img alt="Where the data comes from, what Backyard Weather makes of it, and where you see it" src="docs/charts/overview-light.svg" width="680">
</picture>

Needs Home Assistant 2026.11 or later, set to US customary units. Radar, alerts and some forecast models cover the US only.

## Install

1. In **Settings > Marketplace**, add `https://github.com/Sheekaboom/ha-backyard-weather` as a custom repository, type
   **Integration**, and download it.
2. In **Settings > Devices & services > Add integration**, add **Backyard Weather**. Keep the box ticked to also install
   [Weather Radar Card](https://github.com/jpettitt/weather-radar-card) (the map) and
   [Blitzortung](https://github.com/mrk-its/homeassistant-blitzortung) (lightning) from the Marketplace. Blitzortung is
   set up for your home zone. If something can't be installed, **Settings > System > Repairs** offers it again.
3. Add **Ecowitt** too, if you haven't. Enter the server, path and port it shows in the gateway's web page, under Weather
   Services > Customized. The gateway needs a plain `http://` address. A short upload interval keeps the page fresh.
4. **Weather** is in the sidebar. If its cards show "Configuration error", refresh the page, or close and reopen the app.

If you used the copy-and-paste version, first delete `packages/wx_weather.yaml`, `custom_templates/wx.jinja`,
`dashboards/wx_weather.yaml` and `www/wx-cards.js`, then restart.

## Settings

**Settings > Devices & services > Backyard Weather > Configure** changes the phones, or replaces a station sensor that was
picked wrongly. Sensors are normally found by themselves, and a new gateway takes over once it reports.

**Show radar on this page**, a switch on the Weather tab, adds or removes the small radar map there, for everyone who uses
the page. The map stands still on the latest picture and loads after everything else. Tap it for the full radar.

## The Overview page

The **Weather** summary on Home Assistant's own Overview shows your station's temperature and the most urgent item, such as
"Lightning 5 mi W", and opens this page when tapped. If you hid that summary in the Overview's settings, it stays hidden.
Turn this off under Configure > Overview page.

Home Assistant has no official setting for this, so a future update could undo it. The normal Weather summary would then
come back; nothing else would break.

## How often things update

| | |
|---|---|
| Station readings | About a second after the gateway sends them |
| Lightning | About a second after a strike is reported |
| Weather alerts and hail | Every minute |
| Forecast models | Every 15 minutes, corrected with your station every minute |
| Air quality | Every 30 minutes |
| Fire danger | Every minute; recent rain and snow cover every 3 hours |

## How the short-term forecast works

It averages NOAA's National Blend (double weight), ECMWF and Open-Meteo's best match, then shifts temperature, dew point
and wind by the gap between the models and your station. The shift fades with time. Once an hour it scores its forecasts
of the last 12 hours and adjusts how slowly the shift fades at your house. If your station doesn't help, the shift shrinks
towards zero. After about a day the page shows the typical miss with and without your station.

Rain for the next 3 hours starts from your measured rain rate and hands over to the model. That part is a fixed rule.

## How fire danger is estimated

The base is the Fosberg Fire Weather Index (temperature, humidity and wind, 0 to 100). NOAA's Storm Prediction Center calls
50 and up significant. The five levels start at 0, 15, 30, 45 and 70; those steps are this project's own choice, not an
official scale. On top of that:

- Humidity of 15% or less with gusts of 25 mph or more is at least "Very high". Those are the numbers the National Weather
  Service uses for Red Flag Warnings in parts of the West.
- The stronger of your station's wind and the forecast models' wind counts, because house stations are often sheltered.
- Rain now, or an inch of snow on the ground, makes it "Low". For later days the models' snow cover counts. A tenth of an
  inch of rain caps it at "Moderate" for 24 hours, or for 12 hours in Red Flag weather, which dries grass quickly.
- An official Red Flag Warning makes the hours it covers at least "Very high".

It knows nothing about vegetation or drought beyond that, and it is not the official fire danger rating. Check local burn bans.

## Limits

Not for safety decisions. Strikes can be missed and alerts can be late, so keep your phone's emergency alerts on. The
station cannot measure hail: hail alerts come from official warnings for your location. Open-Meteo
gets your location to within about half a mile, and weather.gov to within a few hundred feet, so that warnings match your
home. If official warnings can't be loaded for 10 minutes, the page says so.

Data: [Open-Meteo](https://open-meteo.com/) (free for non-commercial use), National Weather Service, Blitzortung.org.

## Working on it

- `pytest tests/test_logic.py tests/test_repository.py` takes a second: the forecast maths, and a check for private details.
- `python tests/e2e/install.py latest`, then `pytest`, starts a real Home Assistant with a pretend gateway and
  weather services, and opens the pages in a browser. Use a virtual environment with Python 3.14.

GitHub runs all of this on every push, on the oldest supported and the newest Home Assistant, and every Monday to notice
changes in Home Assistant itself. To release, raise `version` in `custom_components/backyard_weather/manifest.json` and push
to `main`. The release goes out only if every test passes.
