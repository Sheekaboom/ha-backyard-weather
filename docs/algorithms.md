# How the data is combined

The exact rules, formulas and numbers, for changing or improving them. For a gentler tour, see [How it works](how-it-works.md).

- [Where things are](#where-things-are)
- [Who wins when sources disagree](#who-wins-when-sources-disagree)
- [Station readings](#station-readings)
- [Averaging the models](#averaging-the-models)
- [Tuning the next 24 hours](#tuning-the-next-24-hours)
- [Learning](#learning)
- [Feels like](#feels-like)
- [Rain in the next 3 hours](#rain-in-the-next-3-hours)
- [Fire danger](#fire-danger)
- [Lightning](#lightning)
- [Hail and warnings](#hail-and-warnings)
- [Things to know](#things-to-know)
- [Numbers you can change](#numbers-you-can-change)
- [Known weak spots](#known-weak-spots)
- [Changing something](#changing-something)

## Where things are

`hub.py` downloads, listens and remembers. `logic.py` does all the maths and knows nothing about Home Assistant, so it can be
tested in a second. `frontend/wx-cards.js` only draws.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/pipeline-dark.svg">
  <img alt="Station readings and the averaged models go into learn, short_term, rain_next and fire_outlook. Together with warnings and lightning, headlines turns them into a few lines for the page" src="charts/pipeline-light.svg" width="680">
</picture>

## Who wins when sources disagree

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/who-wins-dark.svg">
  <img alt="The station wins for current readings and measured rain, the stronger wind counts for fire danger, and hail and snow cover come from online sources only" src="charts/who-wins-light.svg" width="680">
</picture>

## Station readings

`Hub._find_sensors`, `Hub._read_station`

1. Each reading has a list of Ecowitt sensor keys, best first (`READINGS` in `const.py`). The first sensor that reports a
   number wins, so a replaced gateway takes over by itself. A sensor chosen by hand in the settings is the only candidate.
2. Units are converted to °F, mph, inHg and inches. Everything after this step uses those.
3. A missing dew point or feels-like temperature is calculated from temperature, humidity and wind.
4. **Raining** means the gauge showed a rate above zero at some point in the last 10 minutes.
5. Comparisons with the models use a **10-minute average** of the wind, because single readings jump around.

## Averaging the models

`logic.blend_models`, weights in `MODELS`

    average = sum(weight × value) ÷ sum(weight)     over the models that have a value for that hour

NOAA's blend counts twice, ECMWF and Open-Meteo's best match once each. A model without a value drops out and the others share
its weight. NOAA's blend has no dew point, for example, so that comes from the other two.

| | How it is combined |
|---|---|
| Temperature, dew point, wind, gusts, chance and amount of precipitation, snow, CAPE | Weighted average |
| Sky, wind direction, day or night, sunrise and sunset | Not averaged. The first model that has them, best match first |
| Snow on the ground | The first model that reports it in a known unit, best match first |
| Daily high and low | Weighted average, and the lowest and highest model as the range shown on the page |

Gusts, chance, amount and snowfall describe the hour *before* their time stamp. They are moved up one row, so that every row
describes the hour that starts at its time.

If a download fails, the last good forecast stays. After 6 hours the page says how old it is.

## Tuning the next 24 hours

`logic.short_term`, redone about every minute

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/one-hour-dark.svg">
  <img alt="The models average 45 degrees for 3 hours from now. The station is 4 degrees warmer than the average right now, and 0.55 of that is expected to be left, which gives 47.2 degrees" src="charts/one-hour-light.svg" width="680">
</picture>

    gap            = station now − average now             (the average is interpolated between the full hours)
    tuned(h)       = average(h) + gap × share(h)
    share(0)       = 1
    share(1 to 12) = learned, see below. Before anything is learned: exp(−h ÷ 5)
    share(h > 12)  = share(12) × exp(−(h − 12) ÷ 5)

Temperature, dew point and wind each have their own gap and share. Between full hours the share is interpolated. Then:

- Dew point can't be above the temperature, and wind can't be below zero.
- **Humidity** is calculated from the tuned temperature and dew point.
- **Gusts** are the average gust × (tuned wind ÷ average wind). That factor stays between 0.5 and 1.5, and is 1 when the models
  expect 3 mph or less. A gust is never below the wind.
- **Chance of precipitation** is the average. While it is raining it is at least 90% × exp(−h).
- Sky, direction, amounts and CAPE are not tuned.

The **10-day outlook** is not tuned at all. It is the average.

## Learning

`logic.learn`, one minute past every hour

Each hour it stores the gap and the untuned and tuned forecasts for 1 to 12 hours ahead. It then takes the forecasts it stored
1 to 12 hours ago and compares them with what the station measures now. For each variable and each hour ahead:

    miss  = station now − average forecast from h hours ago
    xy    = xy × 0.996 + gap then × miss
    xx    = xx × 0.996 + gap then²
    share = (xy + P × exp(−h ÷ 5)) ÷ (xx + P)              kept between 0 and 1

This is a least-squares fit of "how much of the gap was still there h hours later", pulled towards the starting guess by `P`.
The bigger `P`, the more evidence it takes to move. The factor 0.996 forgets old hours over about ten days.

If your station's gap doesn't predict anything, `xy` stays near zero, the share shrinks, and the forecast is close to the plain
average. The page shows the typical miss with and without tuning after 24 checks.

## Feels like

`logic.feels_like`, the National Weather Service formulas

| Temperature | |
|---|---|
| 50° or below, wind above 3 mph | Wind chill |
| 80° or above | Heat index |
| Otherwise | The temperature itself |

Now: the Ecowitt gateway's own value if it sends one, otherwise this. Coming hours: this, from the tuned temperature, humidity
and wind. Because wind chill starts at 50°, the line can jump a few degrees there on a windy day.

## Rain in the next 3 hours

`logic.rain_next`, 12 steps of 15 minutes

    a = exp(−(minutes ahead − 7.5) ÷ 30)                   kept between 0 and 1
    raining now:   amount = a × measured rate ÷ 4 + (1 − a) × model
    dry now:       amount = (1 − a ÷ 2) × model

So the gauge has 78% of the say after 15 minutes, 47% after 30 and 17% after an hour. If the gauge is dry while the model has rain,
the model's first amounts are cut by up to half. This rule is fixed and doesn't learn.

## Fire danger

`logic.fire_outlook`, inputs collected in `Hub._update_fire`

1. **Weather for each hour:** the tuned hours for the first 24, then the models' average. For wind and gusts, the stronger of
   the tuned and the untuned value counts, because house stations often sit out of the wind.
2. **Index:** `logic.fire_index`, the Fosberg index, from temperature, humidity and wind, 0 to 100.
3. **Level:** steps at 15, 30, 45 and 70. Humidity of 15% or less is at least Moderate. With gusts of 25 mph as well, at least
   Very high.
4. **Wet ground lowers it.** Rain now, or an inch of snow: Low. A tenth of an inch of rain in 12 hours: at most Moderate. The same in
   24 hours: also at most Moderate, but not in the dry, gusty weather of step 3.
5. **An official Red Flag Warning** makes the hours it covers at least Very high. It comes last, so it beats wet ground.

Where the rain in step 4 comes from:

- Rain so far: the station's gauge. If it has been watched for less than a day, the models' amount for today fills the gap.
- Rain ahead: the models' amount, but only in hours with a chance of 50% or more.
- Days since rain: the gauge for days it has measured, the models for the others.

Snow on the ground is an online estimate for today. It holds for two days ahead unless the forecast has its own snow cover, and for
24 hours without news.

## Lightning

`logic.summarize_strikes`, strikes of the last 30 minutes

- **Trend:** the median distance of the last 10 minutes against the 20 before. More than 2 miles nearer is "getting closer", more than 2
  farther is "moving away". It takes 3 strikes in each part. With none in the last 10 minutes it is "quieting down".
- **Stay inside until** 30 minutes after the last strike within 10 miles. That time is remembered across restarts.

## Hail and warnings

`logic.hail_in_alert`, `logic.alert_key`, `logic.alerts_due`

- Hail counts if the warning has a hail size tag above zero. Without a tag, the word "hail" in the text of a thunderstorm or tornado
  warning, or of a weather statement, is enough. A size tag of zero means no hail, whatever the text says.
- A warning is recognized by its official event number, so updates don't alert again. A phone hears about it once, and again if
  the size grows. A phone that couldn't be reached is tried again a minute later.
- The station plays no part: its rain sensor can't tell hail from heavy rain.

## Things to know

`logic.headlines`, the lines at the top of the page, in this order. The page shows the first five.

| Line | When |
|---|---|
| Hail or tornado warning | An official warning is in force |
| Warnings can't be loaded | None for 10 minutes |
| Lightning | Nearest strike within 60 miles |
| Old forecast | Older than 6 hours |
| Rain or snow | Now, else in the next 3 hours, else 40% chance or more within 12 hours |
| Hail possible | The forecast's sky says hail within 12 hours, and no warning is out |
| Thunderstorms possible | CAPE of 800 or more with a 25% chance of rain within 12 hours |
| Gusts | 30 mph or more within 12 hours |
| Fire danger | High or worse now, or within 12 hours |
| Freeze | Above 34° now, 32° or below within 12 hours |
| Sharp drop | 12° or more colder in 3 hours |
| Pressure falling fast | 0.06 inHg or more in 3 hours |

## Numbers you can change

A test compares this table with the code.

| Name | File | Value | Effect |
|---|---|---|---|
| `MODELS` | const.py | `{'ncep_nbm_conus': 2, 'best_match': 1, 'ecmwf_ifs025': 1}` | Weight of each model |
| `PRIOR` | logic.py | `{'temp': 60, 'dew': 60, 'wind': 120}` | `P` above: higher learns more slowly |
| `MEMORY` | logic.py | `0.996` | Per hour: lower forgets faster |
| `LEADS` | logic.py | `12` | Hours ahead that are learned |
| `_FIRE_STEPS` | logic.py | `(15, 30, 45, 70)` | Where the fire levels start |

## Known weak spots

Good places to start when improving it:

- **The model weights are fixed.** Each model could be scored against the station, as the gap already is.
- **The 10-day outlook ignores the station.** A yard that always runs colder at night stays wrong there.
- **One gap for all hours.** A gap measured on a sunny afternoon is carried into the night, only smaller. Cold valleys and sensors
  in the sun behave differently by day and by night.
- **Rain is not learned.** The 30-minute hand-over is a guess, and radar isn't used for it.
- **Sheltered stations** pull the wind forecast down. That may be right for the yard, but not for the area.
- **Chances are averaged**, which hides it when the models disagree.

## Changing something

1. Change `logic.py` and add a case to `tests/test_logic.py`. `pytest tests/test_logic.py` runs in a second.
2. A new field for the page goes into `short_term` or a sensor's attributes, then into `frontend/wx-cards.js`.
3. Update this page, and the charts in `docs/charts/draw.py`. Run `python docs/charts/draw.py`.
4. For a change to the forecast, compare the typical miss on the page before and after a few days.
