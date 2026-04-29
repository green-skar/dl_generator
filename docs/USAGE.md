# DL Generator v2

Template-as-data ID rendering:

- **PSD scanner** (`dl-scan-psd`): side-specific flattened PNGs, full layer list, and classified **`candidates`**.
- **State profile** (`states.json`): per-side backgrounds, fields, portrait slots, and **`barcodes`** (PDF417 / Code128, `generate` or `upload`).
- **Renderer** (`dl-render`): composites front/back from payload JSON, optional portrait, optional uploaded barcode images, and generated symbologies when configured.
- **Validator** (`dl-validate-states`): profile shape checks.
- **Web UI** (`dl-web`): upload PSD → auto scan + draft profile → **review classifications** → filtered form → render + download PNGs.

## Install

```powershell
py -3 -m pip install -e .
```

For PSDs with gradients / layer effects during scan:

```powershell
py -3 -m pip install scipy scikit-image
```

## Scanner

```powershell
dl-scan-psd "C:\path\template.psd" --out-dir "C:\out" --state AL --side both
```

Optional explicit side group names:

```powershell
dl-scan-psd "C:\path\template.psd" --out-dir "C:\out" --state AL --side both --front-layer-name "Front Side" --back-layer-name "Reverce Side"
```

Scan JSON includes:
- `layers`: all layers with kind/bbox/visibility/path
- `candidates.candidates`: unified candidate list with rule-based classification (`editable`, `partial`, `toggleable`, `static`, `unknown`)
- `candidates.groups`: grouped partial items (e.g., signature bundles)

## Validate profile

```powershell
dl-validate-states "C:\path\states.json"
```

## Render (CLI)

```powershell
dl-render --states "C:\path\states.json" --state AL --assets-root "C:\assets" --payload "C:\payload.json" --out-dir "C:\rendered" --portrait "C:\portrait.jpg"
```

Optional uploaded barcode images (slot ids must match profile, e.g. `PDF417`, `CODE128`):

```powershell
dl-render ... --pdf417-image "C:\z.png" --code128-image "C:\c.png"
```

Optional separate JSON for PDF417 generation payload:

```powershell
dl-render ... --barcode-payload "C:\barcode.json"
```

## Web UI

```powershell
dl-web
```

Open `http://127.0.0.1:8765/` — upload PSD, then fill the generated form and optional files (portrait / barcode images). Downloads are linked after render.

Current web flow:
1. Upload PSD
2. Auto-scan + candidate extraction/classification
3. Review page (`/review/{session_id}`) to override classification
4. Form page (`/app/{session_id}`) generated only from `editable/partial/toggleable`
5. Render with optional image uploads and toggle states

## Layer classification dictionary (`data/dl_field_dictionary.json`)

Shipped static dictionary (no runtime web calls) containing:
- `canonical_keys`: standard field registry (`DOB`, `DLN`, `DD`, `EXP`, `ISS`, `HGT`, `BARCODE_PDF417`, `BARCODE_CODE128`, etc.)
- `label_aliases`: common label variants mapped to canonical keys
- `aamva_numbered_aliases`: AAMVA numbered prefixes such as `1` -> `LN`, `2` -> `FN`, `3` -> `DOB`, `4a` -> `ISS`, `4b` -> `EXP`, `4d` -> `DLN`, `5` -> `DD`, `8` -> `ADDR1`, `9` -> `CLASS`, `9a` -> `END`, `12` -> `REST`, `15` -> `SEX`, `16` -> `HGT`, `17` -> `WGT`, `18` -> `EYE`, `19` -> `HAIR`. Used to recognise label layers like `3. DOB:` or `1.` even without a label alias hit.
- `static_parent_groups`: case-insensitive substrings (e.g. `dont touch`, `noedit`, `border`, `anturage`) that, when present in a candidate's parent path, force a `static` classification.
- `value_parent_groups`: substrings (`data`, `edit`, `info`, `fields`, `values`, `your data`) that bias children to `editable`.
- `state_specific_field_aliases`: state-specific synonyms.
- `value_patterns`: regex hints for value detection. `HEIGHT_FT_IN`, `ADDRESS_LINE`, `REV_STAMP_DATE` are tightened so they accept `5'-05"`/`5' 05`, mixed-case street names, and `Rev: 02-23-2020`-style stamps.
- `static_phrases` + `static_phrase_state_overrides`: card chrome phrases to suppress from form (`directive to physician`, `texas roadside assistance`, `if found ...`, etc.).
- `toggleable_icons`: patterns for on/off icons (organ donor heart, veteran, REAL ID star, etc.).
- `smart_object_patterns`: photo/signature placeholder patterns.
- `barcode_smart_object_patterns`: PDF417 / Code128 smart-object placeholder patterns. A SmartObject layer named `PDF417_...` is reclassified as `editable BARCODE_PDF417` so the renderer's barcode pipeline owns it.
- `label_only_tokens`: tokens that should be treated as static labels.

## AAMVA layout zones (`data/aamva_zones.json`)

Normalized AAMVA DL/ID Card Design Standard zones (relative coordinates on a 1000x600 grid). Used by Pass 5 of the classifier to guess canonical keys for unlabeled values whose center falls inside a known zone (e.g. AL-style cards where labels are missing on the front). Per-state overrides can be added under `state_overrides`.

## Six-pass classifier

1. **Role tag** - mark every candidate `is_label_like`, `is_value_like`, or `is_inline_pair`. Uses numbered prefix detection, label aliases, parent-group substring match, and inferred dominant role per group.
2. **Group constraint** - candidates inside a `static_parent_groups` ancestor become `static`; those inside a `value_parent_groups` ancestor get an `editable` bias.
3. **Geometric label-value pairing** - for each `static` label with a canonical key, find the closest right-neighbour with vertical overlap, or the closest below-neighbour with horizontal overlap. Sibling-group preference (label in `Dont touch`, value in `Data`) acts as a tiebreaker. The matched value gets the label's canonical key, and both record the relation in `paired_with`.
4. **Inline LABEL: VALUE split** - layers like `CLASS: D-Single or comb veh < 26,001 lbs.` produce `editable` classification with `inline_prefix = "CLASS:"` and `inline_value = "D-Single ..."`. The renderer prepends the prefix at draw time so the visible label is preserved.
5. **AAMVA zone inference** - for unclassified values, normalise their bbox to the side dimensions and pick the AAMVA zone whose centre contains the value. The candidate's text must also match the canonical's `value_regex`. Confidence is scaled by IoU.
6. **Back-side echo linkage** - for any back-side `editable` candidate whose canonical key already exists on the front, set `linked_to_canonical` to that key. The renderer copies the front value to the back at render time and the form hides the back duplicate by default.

Classifier output per candidate includes:
- `classification`, `canonical_key`, `label`, `placeholder`
- `paired_with`, `inline_prefix`, `inline_value`, `linked_to_canonical`
- `confidence`, `reason`, `group_id`, `side`

## Reviewer instructions

The `/review/{session_id}` UI surfaces the new metadata in three columns:

- **Paired with** - shows the partner candidate id. Click the badge to scroll to and highlight the partner row.
- **Inline split** - when an inline `LABEL: VALUE` is detected, the prefix and value are shown plus a `disable split` checkbox. Tick it to keep the layer as a single freeform editable.
- **Linked to** - when a back-side field is auto-linked to a front canonical key, the linked key plus an `unlink` checkbox is shown. Tick to expose the back field as an independent input on the form.

Both `disable split` and `unlink` are persisted in `classification.json` via `POST /api/session/{sid}/classification` and respected by `/app/{session_id}` form generation.

The form view drops `static` layers entirely, renders inline prefixes as fixed labels next to their inputs, and hides back-echo entries until the user toggles "Show back-side fields linked to front" (or unticks the unlink override during review).

## Barcode slots (`states.json`)

Each side may include:

```json
"barcodes": [
  {
    "id": "PDF417",
    "symbology": "pdf417",
    "source": "generate",
    "x": 100,
    "y": 400,
    "width": 300,
    "height": 100,
    "field_key": "PDF417"
  },
  {
    "id": "CODE128",
    "symbology": "code128",
    "source": "generate",
    "x": 100,
    "y": 520,
    "width": 280,
    "height": 80,
    "field_key": "CODE128"
  }
]
```

- **`source`: `generate`**: PDF417 uses the barcode payload object; Code128 uses `payload[field_key]` as a single string.
- **`source`: `upload`**: paste the uploaded image keyed by **`id`** (`PDF417` / `CODE128` in the web UI).

Legacy single `"barcode": { ... }` is still accepted and mapped to a generated PDF417 slot id `PDF417`.
