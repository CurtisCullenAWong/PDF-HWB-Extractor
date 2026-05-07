# HWB PDF Extractor

Small utility to extract airway bill (HWB) data from PDFs and compile them into an Excel workbook.

## What it does
- Scans PDFs in the `waybills_folder` and extracts fields like HWB number, shipper address, contact person, shipment details, declared value, weights, and per-package dimensions.
- Outputs two Excel sheets: a summary (`Waybill Summaries`) and dimensions detail (`Dimensions Detail`).

## Requirements
- Python 3.8+
- Libraries: `pdfplumber`, `pandas`, `openpyxl`

Install dependencies:

```bash
python -m pip install pdfplumber pandas openpyxl
```

## Usage

Place your PDFs into the `waybills_folder` (next to `extract.py`) and run:

```bash
python extract.py
```

Outputs `compiled_waybills_data.xlsx` in the project directory.

## Files
- [extract.py](extract.py): main extractor script.
- waybills_folder/: place input PDF files here.

## Git / Repo guidance
- Recommended `.gitignore` entries:

```
__pycache__/
*.pyc
compiled_waybills_data.xlsx
.DS_Store
```

- Suggested workflow:
  - Create a branch for changes (`git checkout -b feat/readme`)
  - Commit small, focused changes with descriptive messages
  - Push and open PR for review

## Troubleshooting
- If PDFs fail to parse, open them in a reader to confirm text is present (not scanned images). For scanned images, use OCR first.
- If `extract.py` raises exceptions, run it on a single PDF and inspect printed error message. Logs are not persisted by default.

## Next steps (optional)
- Add a `.gitignore` file to root
- Add tests for parsing edge cases
- Add CLI flags for input/output paths

## License
MIT-style (add a LICENSE file if you want an explicit license).
