# DL Generator v2

Template-as-data ID rendering:

- **PSD scanner** (`dl-scan-psd`): side-specific flattened PNGs, full layer list, and **`candidates`** (Type layers + Smart Objects with suggested JSON keys).
- **State profile** (`states.json`): per-side backgrounds, fields, portrait slots, and **`barcodes`** (PDF417 / Code128, `generate` or `upload`).
- **Renderer** (`dl-render`): composites front/back from payload JSON, optional portrait, optional uploaded barcode images, and generated symbologies when configured.
- **Validator** (`dl-validate-states`): profile shape checks.
- **Web UI** (`dl-web`): upload PSD → auto scan + draft profile → HTML form → render + download PNGs.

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

Scan JSON includes `candidates.text_layers` and `candidates.smart_objects` for building forms / profiles.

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
