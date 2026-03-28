# Hunt Royale Hunter Screenshot Workflow

This is the step-by-step process to follow for **each new screenshot**.

---

## 0. Start in the project folder

Open Ubuntu / WSL and go to the project:

```bash
cd "/home/edza/dev/HR hunter sets"
source .venv/bin/activate
```

## 1. Pick a new run name

Use a new run name for every screenshot.

Examples:

```bash
run_001
run_002
run_003
```

Do not reuse old run names.

## 2. Save the screenshot

Put the screenshot into:

`data/screenshots/`

Example:

`data/screenshots/test2.jpg`
## 3. Crop the screenshot

Run:

```bash
PYTHONPATH=. python scripts/run_cropper.py data/screenshots/test2.jpg run_002
```

This will create:

`data/crops/run_002/full_tiles
data/crops/run_002/portraits
data/crops/run_002/badges`
## 4. Check cropper output

Look at the terminal output.

You want to see something like:

```bash
candidate boxes: 30
rows: [6, 4, 6, 4, 6, 4]
sets found: 3
```

Then open the crops:

```bash
explorer.exe data\\crops\\run_002\\full_tiles
explorer.exe data\\crops\\run_002\\portraits
explorer.exe data\\crops\\run_002\\badges
```

Check that:

full tiles are correctly cropped
portraits look readable
badges are visible
debug overlay looks correct

If cropping is bad, stop and fix that first.

## 5. Generate predictions CSV

Run:

`PYTHONPATH=. python scripts/predict_to_csv.py run_002
`
This creates:

`data/crops/run_002/predictions.csv
`
Open it:

`explorer.exe data\\crops\\run_002\\predictions.csv
`
## 6. Review and correct the CSV

The CSV will contain columns like:

```bash
file
predicted_hunter
confidence
alt_2
alt_3
hunter
awaken
Important rule
```

Do not delete the prediction columns.

Keep:

```bash
predicted_hunter
confidence
alt_2
alt_3
```

These are helper columns only.

Only edit:
`hunter
awaken`
What to do
If the prediction is correct, leave hunter as-is
If the prediction is wrong, overwrite hunter with the correct hunter
Fill awaken with:
0 = not awakened
1 = awakened 1
2 = awakened 2
## 7. Naming rules for hunter names in CSV

Use the official human-readable hunter name in the hunter column.

Examples:

Life Stealer
Mech Assassin
Ancient One
Captain Hook
Tiki Tiki
Goblin Engineer

Do not invent folder-style names in the CSV.

Avoid things like:

Lifestealer
MechAssasin
AncientOne

The importer will normalize names into folder names automatically.

## 8. Import corrected labels

After saving the CSV, run:

PYTHONPATH=. python scripts/import_labels.py run_002

This copies portrait and badge crops into:

data/labeled/hunters/<HunterFolderName>/
data/labeled/badges/0/
data/labeled/badges/1/
data/labeled/badges/2/

Imported files will include the run name, for example:

run_002__set1_tile4.png
## 9. Validate the dataset

Run:

PYTHONPATH=. python scripts/validate_dataset.py
PYTHONPATH=. python scripts/check_missing_hunters.py
What these do

validate_dataset.py checks for:

bad folder names
empty folders
invalid badge folders
duplicate-looking folder variants

check_missing_hunters.py checks:

how many hunters are covered
which hunters are still missing
sample counts per hunter
unexpected folder names
## 10. If unexpected folder names appear

Fix them immediately.

Example:

mv data/labeled/hunters/Lifestealer data/labeled/hunters/LifeStealer
mv data/labeled/hunters/MechAssasin data/labeled/hunters/MechAssassin

Then rerun:

PYTHONPATH=. python scripts/check_missing_hunters.py

Do not let naming drift pile up.

## 11. Repeat for the next screenshot

For the next screenshot:

save a new image
use a new run name
repeat the same process

Example:

PYTHONPATH=. python scripts/run_cropper.py data/screenshots/test3.jpg run_003
PYTHONPATH=. python scripts/predict_to_csv.py run_003
PYTHONPATH=. python scripts/import_labels.py run_003
PYTHONPATH=. python scripts/validate_dataset.py
PYTHONPATH=. python scripts/check_missing_hunters.py
Recommended order of work
Best current strategy
Process more screenshots from your own phone first
Grow coverage toward all hunters
Get 2–3 samples for many hunters
Then test tablet / different-layout screenshots
Goal

The goal is to build a labeled dataset with:

all hunters represented
multiple examples for many hunters
awaken states captured
clean folder naming
reliable crops per screenshot

Once that is solid, the next stages are:

better hunter recognition
awaken recognition
set rating
best 7 recommendation
ordering logic
Quick command summary
Crop
PYTHONPATH=. python scripts/run_cropper.py data/screenshots/test2.jpg run_002
Predict
PYTHONPATH=. python scripts/predict_to_csv.py run_002
Import corrected labels
PYTHONPATH=. python scripts/import_labels.py run_002
Validate
PYTHONPATH=. python scripts/validate_dataset.py
PYTHONPATH=. python scripts/check_missing_hunters.py
Open review files
explorer.exe data\\crops\\run_002\\full_tiles
explorer.exe data\\crops\\run_002\\portraits
explorer.exe data\\crops\\run_002\\badges
explorer.exe data\\crops\\run_002\\predictions.csv