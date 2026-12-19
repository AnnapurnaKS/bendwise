# BendWise

**Find the rural curves that are faster than they look, before crashes happen there.**

Road Safety Hackathon 2027 (CoERS, IIT Madras) - Theme 01: Safer Speeds on Rural Roads and Highways.

BendWise reads free OpenStreetMap road geometry and finds every sharp curve on a rural corridor where drivers
are likely to arrive faster than the curve allows. It does this especially for curves that come after long straights. It ranks
those curves for road agencies (where to put signs, chevrons and reflectors first) and gives drivers a spoken
warning before each dangerous bend.

No new hardware, no cameras: one command on a laptop.

## Quick start

```
python -m venv .venv
.venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (Mac/Linux)
pip install -r requirements.txt
python run.py --all              (all built-in corridors, Kerala + Tamil Nadu)
```

Then double-click **`web/index.html`**. It links the two views:

- **Agency map** (`map.html`): the ranked "fix first" list and curve map (street and satellite)
- **Drive mode** (`drive.html`): a car drives a chosen road with and without BendWise voice alerts

Built-in corridors (all hill terrain):

| Name | Corridor |
|---|---|
| `munnar` | Adimali - Munnar ghat corridor, Idukki, Kerala |
| `kallatty` | Kallatty ghat (Ooty - Masinagudi), Nilgiris, Tamil Nadu |
| `valparai` | Aliyar - Valparai ghat road, Coimbatore, Tamil Nadu |
| `yercaud` | Salem - Yercaud ghat road, Tamil Nadu |

Other options:

```
python run.py --corridor valparai                   one corridor
python run.py --corridor demo                       synthetic road, works offline
python run.py --corridor custom --lat 20.3 --lon 84.1 --dist 8000 --name myroad --terrain hill
python run.py --refresh                             download the map data again
python -m tests.test_curves                         check the curve maths
```

Any place in the world with roads in OpenStreetMap works with `--corridor custom`.

## Outputs

| File | What it is |
|---|---|
| `outputs/danger_curves_<corridor>.csv` | Every curve ranked by risk, with the suggested fix and a satellite link |
| `outputs/curves_<corridor>.geojson` | The same curves as map data, for GIS tools or other apps |
| `web/data/<corridor>.js`, `web/corridors.js` | Data for the web pages |
| `validation/satellite_check_<corridor>.csv` | Satellite checks, kept across reruns |

## Method

1. **Fetch:** main roads (motorway to tertiary) from OpenStreetMap with osmnx; segments of the same road are joined.
2. **Measure:** each road is resampled every 10 m. A circle is fitted through each point and the points 30 m
   before and after it, giving the local radius. Consecutive points tighter than 400 m, turning the same way,
   form a curve. Kinks under 15 degrees or shorter than 20 m are ignored.
3. **Safe speed:** from the standard curve design relation used in IRC geometric design,
   `v = sqrt(127 * R * (e + f))` (v in km/h, R in m), with superelevation e = 0.07 and side friction f = 0.15.
4. **Approach speed:** a driver leaves the previous curve at its safe speed and speeds up along the straight
   (0.6 m/s^2) until reaching the usual speed for that road class. So a long straight before a sharp curve
   means a high approach speed. This is the "surprise" that makes a curve deadly. Both travel directions are checked.
5. **Risk:** speed gap = approach speed - safe speed. Red: 25 km/h or more. Amber: 10-25. Green: under 10.
   Roads not tagged as lit get 15% extra weight. Curves are ranked by this score.
6. **Fix:** red curves get an advisory speed sign + chevrons + delineators (+ rumble strips after straights
   longer than 300 m); amber curves get a curve warning sign + delineators.

## Assumptions (all in `src/risk.py`)

| Value | Used | Why |
|---|---|---|
| Superelevation e | 0.07 | Common maximum banking on plain/rolling terrain |
| Side friction f | 0.15 | Usual design value |
| Acceleration on straights | 0.6 m/s^2 | Modest, for hill roads and loaded vehicles |
| Usual road speed, plain terrain | trunk 80, primary 70, secondary 60, tertiary 50 km/h | Top speed reached on a long straight |
| Usual road speed, hill terrain | trunk 60, primary 55, secondary 50, tertiary 40 km/h | Used for ghat corridors (`--terrain hill`) |
| Posted limit (OSM `maxspeed`) | can only lower the usual speed | A wrong or high tag never inflates risk |

## Validation

- `tests/test_curves.py` builds synthetic roads with known radii (25, 60, 80, 150 m) and checks that
  BendWise measures them within 15-25% and ignores gentle bends.
- Satellite check of the top 10 red curves on the Munnar corridor (Google satellite imagery, checked by eye):
  **8 confirmed as sharp bends, 2 real bends but gentler than measured, 0 map errors.**
  Results: `validation/satellite_check_munnar.csv`.

## Limitations

- OpenStreetMap geometry in rural India is sometimes simplified, so some radii are under- or over-estimated.
  Top curves should be checked on satellite imagery.
- Safe speed uses standard design values, not values measured on site. Wet or worn roads are less safe than shown.
- BendWise flags high-risk geometry for human review. It does not predict individual crashes.
- Drive mode uses an illustrative driver model, not measured behaviour. Without alerts, the driver notices a blind bend
  40 m ahead, reacts after 1.5 s and brakes at 3 m/s^2. With alerts, the driver is warned 300 m ahead and slows
  gently to the advisory speed. Real speed reductions need an on-road pilot with GPS traces.
- Not yet tested at night or in rain on the road. The night factor uses the OSM `lit` tag, which is often missing.

## Credits

- Map data (c) OpenStreetMap contributors, ODbL. Downloaded with [osmnx](https://github.com/gboeing/osmnx).
- Maps drawn with [Leaflet](https://leafletjs.com). Basemaps: OpenStreetMap, CARTO, Esri World Imagery.
- Built by Annapurna K S, FISAT, with AI coding assistance (Claude).
