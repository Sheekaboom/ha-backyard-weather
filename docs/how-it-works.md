# How it works

Tap a chart to zoom in. The exact formulas and numbers are in [How the data is combined](algorithms.md).

- [The whole picture](#the-whole-picture)
- [24-hour forecast](#24-hour-forecast)
- [Hail alerts](#hail-alerts)
- [Lightning](#lightning)
- [Fire danger](#fire-danger)

## The whole picture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/overview-dark.svg">
  <img alt="Data from your station, forecast models, the National Weather Service, Blitzortung, recent rain and snow, and air quality becomes forecasts, alerts and estimates on the Weather page, the Overview, your phone and in automations" src="charts/overview-light.svg" width="680">
</picture>

## 24-hour forecast

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/forecast-dark.svg">
  <img alt="The gap between your station and the models shifts the coming hours, less and less with time. Every hour the result is checked against the station, and the shift is kept longer or faded sooner" src="charts/forecast-light.svg" width="680">
</picture>

The forecast card shows how far off the temperature typically is, with and without your station, after about a day of checks.

Rain for the next 3 hours works differently. It starts from the rain your gauge measures and hands over to the models within about an
hour. That is a fixed rule and does not learn.

## Hail alerts

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/hail-dark.svg">
  <img alt="Alerts are checked every minute. A warning that mentions hail goes to the top of the page, and to your phone if it is new or the expected size has grown" src="charts/hail-light.svg" width="680">
</picture>

## Lightning

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/lightning-dark.svg">
  <img alt="Strikes within 60 miles in the last 30 minutes show the lightning card with the nearest strike, where the storm is heading and how long to stay inside" src="charts/lightning-light.svg" width="680">
</picture>

## Fire danger

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/fire-dark.svg">
  <img alt="Temperature, humidity and wind give an index from 0 to 100 and one of five levels. Dry gusts raise it; rain and snow lower it; an official Red Flag Warning makes it at least very high" src="charts/fire-light.svg" width="680">
</picture>

The hourly and 7-day outlooks use the same steps with the forecast instead of your station. The level names and their steps are this
project's own choice, not an official scale.

---

The charts are drawn by [`docs/charts/draw.py`](charts/draw.py). Change it there and run it again.
