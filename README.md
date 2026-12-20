# BendWise

**Finding dangerous bends on rural and ghat roads, before crashes happen there.**

BendWise measures every bend on a road from free OpenStreetMap data, works out each bend's safe speed and the speed
drivers will likely arrive at, and flags the bends where the gap is dangerous. Road agencies get a ranked
"fix first" map and report. Drivers get a spoken warning on their phone before each dangerous bend.
No new hardware, no cameras: open data and a laptop.

- **Live prototype:** https://annapurnaks.github.io/bendwise/
- **Code:** https://github.com/AnnapurnaKS/bendwise
- **Demo video:** https://drive.google.com/file/d/19JoEtW50j_-PVIgpY5KQOapJ0c0eBxW4/view?usp=drivesdk
- **Pitch deck:** https://drive.google.com/file/d/1PRgkXLslneFeYASV8eYd51VAuGLqrQiW/view?usp=drivesdk

---

## 1. Theme and problem

**Theme 01: Safer Speeds on Rural Roads and Highways** (speed management, signage and night visibility at bends).

On rural highways and ghat roads, drivers carry speed from straights and gentler bends into a bend that suddenly
tightens into a hairpin. Posted limits apply to a whole road, not to each bend, and most dangerous bends have no
advisory speed sign, chevrons or reflectors, so the danger is invisible until it is too late, worst at night.
Road agencies have no low-cost, systematic way to find which of thousands of bends to fix first, and drivers get
no warning before them.

**Who gets hurt:** car, jeep, bus and truck occupants who run off the road or cross into oncoming traffic,
two-wheeler riders who lose control on the bend, and people hit by vehicles drifting across it, especially at
night, in rain, and when drivers do not know the route.

## 2. Solution overview

| Who uses it | What they get | Page |
|---|---|---|
| Road agencies (PWD, NHAI, district road safety committees) | Every bend ranked by danger, with a suggested treatment and a satellite link | `map.html`, `report.html` |
| Drivers, bus and fleet operators | Spoken warnings on any phone browser, about 300 m before each dangerous bend in their direction | `live.html` |
| Reviewers and engineers | Satellite check of the measured bends; simulated drive with and without warnings | `validate.html`, `drive.html` |
| Everyone | How it works and one card per corridor | `index.html` |

Suggested treatments: **red** bends get an advisory speed sign, chevron boards and reflective delineators
(plus rumble strips when the free run before the bend is over 300 m); **amber** bends get a curve warning sign and
delineators. They appear in the map popup ("Suggested fix"), the report table and the CSV `treatment` column.

## 3. How it works

```
OpenStreetMap roads ──> run.py ──> measure bends ──> safe speed ──> arrival speed ──> speed gap
   (src/fetch.py)                  (src/curves.py)    (src/risk.py)                      │
                                                                                         v
                          outputs/*.csv, *.geojson  +  web/data/<corridor>.js  ──>  web pages (Leaflet maps,
                                                                                    browser speech, phone GPS)
```

1. **Fetch** (`src/fetch.py`): main roads (motorway to tertiary) for an area from OpenStreetMap via osmnx; pieces
   of the same road are joined. Four public Overpass servers are tried in turn.
2. **Measure** (`src/curves.py`): each road is resampled every 10 m. A circle is fitted through each point and the
   points 30 m before and after it, giving the local radius. Consecutive points tighter than 400 m turning the same
   way form a bend; kinks under 15 degrees or shorter than 20 m are ignored.
3. **Safe speed** (`src/risk.py`): `v = sqrt(127 * R * (e + f))`, v in km/h, R in m, the standard curve design
   relation used in Indian Roads Congress (IRC) geometric design. It balances banking (e = 0.07) and tyre side
   friction (f = 0.15) against the sideways force needed to turn; 127 = 3.6^2 x 9.81. Example: R = 24 m gives
   about 26 km/h. The sign (advisory) speed is the safe speed rounded down to 5 km/h.
4. **Arrival speed:** speed is carried from bend to bend, in both directions. A driver leaves each bend at the lower
   of its safe speed and the speed they actually had, then speeds up along the straight (0.6 m/s^2) until reaching
   the usual speed for the road (hill terrain: trunk 60, primary 55, secondary 50, tertiary 40 km/h; a posted
   limit can only lower this).
5. **Risk:** speed gap = arrival speed - safe speed. **Red:** 25 km/h or more. **Amber:** 10-25. **Green:** under 10.
   Roads not tagged as lit get 15% extra weight. Each bend also records what it comes after (a straight, or a bend
   taken at a given speed).
6. **Live warnings** (`web/live.html`): each GPS fix is snapped to the nearest analysed road (within 40 m) and its
   distance along it; the direction of travel comes from the GPS heading or from movement along the road. About
   15 seconds (200-400 m) before a red or amber bend in that direction it speaks "Sharp left bend in 250 metres.
   Slow to 25." If the driver is still too fast to brake comfortably (1.5 m/s^2) to the sign speed, it beeps and
   says "Slow down". Every fix can be saved as a trip log CSV.

## 4. Setup and run

Needs Python 3.10 or newer and internet for the first map download.

```
python -m venv .venv
.venv\Scripts\activate             (Windows PowerShell)   |   source .venv/bin/activate   (Mac/Linux)
pip install -r requirements.txt
python run.py --all                (all four corridors; map data for them is already in data/)
python -m tests.test_curves        (checks the curve maths on synthetic roads)
python -m tests.sensitivity        (robustness test)
```

Then double-click **`web/index.html`**. Phone GPS needs the online (https) version above.
If PowerShell refuses to run `activate`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

Other options:

```
python run.py --corridor kallatty                    one corridor: munnar, kallatty, valparai, yercaud, demo
python run.py --corridor demo                        synthetic test road, works offline
python run.py --corridor custom --lat 11.5 --lon 76.66 --dist 6000 --name myroad --terrain hill
python run.py --refresh                              download the map data again
```

Any area in the world with roads in OpenStreetMap works with `--corridor custom`.

## 5. Data

| Data | Source | In this repository |
|---|---|---|
| Road geometry and tags (class, name, speed limit, lighting) | OpenStreetMap contributors, ODbL, via the Overpass API | `data/roads_<corridor>.geojson` |
| Bend list with speeds, gaps, treatments, satellite links | Produced by BendWise | `outputs/danger_curves_<corridor>.csv`, `outputs/curves_<corridor>.geojson` |
| Satellite checks and robustness results | Produced by BendWise and checked by hand | `validation/` |
| Basemaps and satellite imagery (display only) | Esri World Street Map, World Imagery, Dark Gray Canvas | loaded online |

Corridors analysed (all hill terrain):

| Name | Corridor | Road analysed | Bends measured | Red | Amber |
|---|---|---|---|---|---|
| `munnar` | Adimali - Munnar, Idukki, Kerala | 160.6 km | 1,623 | 25 | 529 |
| `kallatty` | Kallatty ghat (Ooty - Masinagudi), Nilgiris, Tamil Nadu | 27.7 km | 229 | 21 | 52 |
| `valparai` | Aliyar - Valparai, Coimbatore, Tamil Nadu | 20.2 km | 221 | 10 | 59 |
| `yercaud` | Salem - Yercaud, Tamil Nadu | 99.1 km | 371 | 5 | 60 |
| | **Total** | **307.6 km** | **2,444** | **61** | **700** |

No hardware is needed; the software and data are free.

## 6. Results

| Test | Conditions | Result |
|---|---|---|
| Curve maths (`tests/test_curves.py`) | Synthetic roads with known radii 25, 60, 80, 150 m, dense and sparse (20 m) nodes | All radii measured within 15-25%; a gentle 800 m bend is correctly ignored |
| Satellite check | Top-ranked bends on two corridors, satellite imagery with the measured circle drawn on each bend, by eye | **27 of 30 confirmed**: Munnar top 10: 8 fit, 2 real but gentler than measured; Kallatty top 20: 19 fit, 1 not a bend (map error) |
| Robustness (`tests/sensitivity.py`) | Banking 0.05-0.10, friction 0.12-0.18, acceleration 0.4-0.8 m/s^2 | 75-100% of each corridor's top-20 list unchanged |
| Robustness, road speeds | Assumed road speeds -10% / +10% | Kallatty, Valparai, Yercaud: 85-95% of top 20 unchanged; Munnar: 50-60%. The number of red bends changes a lot |
| Live warnings, replayed GPS | All four corridors, both directions, simulated GPS with +/- 4 m noise, one fix per second | Every fix matched to the correct road; forward and reverse trips give different warnings, as they should |
| Live warnings, driver behaviour | Replay driver that follows warnings vs one that ignores them | "Slow down" never fired for the driver who follows warnings; fired at 15-28 bends per corridor for the one who ignores them |
| Drive demo (simulation) | Model driver who spots a blind bend 40 m ahead and reacts after 1.5 s | Bends entered too fast without / with warnings: Kallatty 13 / 0, Adimali - Kumily 10 / 0, Valparai 9 / 0 |

Key finding: 50 of the 61 red bends come shortly after a gentler bend, where the road suddenly tightens. None come
after a long straight; the other 11 are near the edge of a downloaded area.

**Where it fails or is uncertain**

- OpenStreetMap geometry is sometimes simplified or wrong: of 30 checked bends, 2 were gentler than measured and 1 was
  not a bend at all. Each bend should be confirmed before work.
- Safe speeds use standard design values, not site measurements. The number of red bends, and in Munnar the
  ranking too, depends most on the assumed road speeds, which a pilot should measure.
- Bends near the edge of a downloaded area assume road speed on the unknown approach (labelled "from the edge of
  the mapped area"); downloading a larger area removes this.
- Live warnings have been tested only with replayed GPS, not yet on a real road. Night and rain behaviour has not
  been tested; the night factor uses the OSM `lit` tag, which is often missing.
- The drive demo uses an illustrative driver model, not measured behaviour.
- BendWise flags risky geometry for human review. It does not predict individual crashes.

## 7. Demo and pitch links

- **Demo video (2 min):** https://drive.google.com/file/d/19JoEtW50j_-PVIgpY5KQOapJ0c0eBxW4/view?usp=drivesdk
- **Pitch deck:** https://drive.google.com/file/d/1PRgkXLslneFeYASV8eYd51VAuGLqrQiW/view?usp=drivesdk
- **Live prototype:** https://annapurnaks.github.io/bendwise/

## 8. Team

**Annapurna K S**, Federal Institute of Science and Technology (FISAT), Kerala: problem framing, design, testing
and validation (satellite checks of 30 bends, replay tests).

Built with AI coding assistance (Claude). Map data (c) OpenStreetMap contributors (ODbL), downloaded with
[osmnx](https://github.com/gboeing/osmnx). Maps drawn with [Leaflet](https://leafletjs.com). Basemaps (c) Esri.

---

### Project layout

```
run.py                 one command: download, analyse, write outputs
src/fetch.py           OpenStreetMap download
src/curves.py          bend detection and radius
src/risk.py            safe speed, arrival speed, risk, treatment
src/demo.py            synthetic test road
tests/                 curve maths test and robustness test
data/                  downloaded road data per corridor
outputs/               bend tables (CSV) and map data (GeoJSON)
validation/            satellite checks and robustness results
web/                   the web pages and their data
```
