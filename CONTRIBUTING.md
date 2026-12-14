# Contributing to QuiK-Clip

Thanks for helping make local, open-source short-form clipping better. Keep PRs focused, well-tested, and free of bloat.

## Development Setup

Requires **Python 3.12+**, **[uv](https://docs.astral.sh/uv/)**, and **FFmpeg** on `PATH` (plus **Node.js 22+** only if you edit `web/`).

```bash
git clone https://github.com/kyrdevv/QuiK-Clip.git
cd QuiK-Clip
uv sync
cp config.example.json config.json   # optional local overrides (gitignored)

# Verify environment & run the test suite
uv run python clip.py check
uv run pytest -q
```

If you change the static showcase site in `web/`:

```bash
cd web
npm ci
npx tsc --noEmit && npm run build
```

## Easiest High-Impact PRs (`good first issue`)

1. **New `.ass` Caption Presets**
   - Add a preset entry to `CAPTION_PRESETS` in `src/dropzone_clipper/render.py`.
   - Wire the choice in `src/dropzone_clipper/__init__.py` and `src/dropzone_clipper/config.py`, then add a unit test in `tests/`.
2. **DMCA-Safe Background Audio Presets**
   - Add mood presets in `default_bg_presets()` (`src/dropzone_clipper/config.py`) and attribution metadata in `assets/music/CATALOG.json` + `src/dropzone_clipper/data/music/CATALOG.json`.
   - Keep root `config.example.json` and `src/dropzone_clipper/data/config.example.json` **byte-for-byte identical** (enforced by `tests/test_config.py`).
3. **Hardware Encoder Profiles & Probes**
   - Improve NVIDIA NVENC, Apple VideoToolbox, AMD AMF/VAAPI, or Intel QSV detection and flags in `src/dropzone_clipper/hw.py` and `_encoder_args()` in `src/dropzone_clipper/render.py`.
4. **Offline Unit & Regression Tests**
   - Add fast, deterministic `pytest` tests in `tests/` (mock subprocess/network boundaries so CI runs offline without downloading VODs or model weights).

## Code Standards & Invariants

- **Never write to `stdout`** in pipeline or MCP server modules — use `stderr` logging (`logging` / `sys.stderr`). The MCP `stdio` transport owns `stdout`.
- **No `shell=True`**: invoke `ffmpeg`, `ffprobe`, `yt-dlp`, and other binaries using explicit `argv` lists only.
- **Frozen `Config`**: mutate configuration via `apply_overrides()` rather than mutating dataclass instances in place.
- **No secrets or media artifacts**: never commit API keys, `config.json`, model weights (`models/`), or rendered clips (`work/`, `output/`).

## Pull Request Checklist

Before opening a PR (CI runs both checks automatically):

- [ ] `uv run pytest -q` passes locally
- [ ] `cd web && npx tsc --noEmit && npm run build` passes (if `web/` was modified)
- [ ] No `stdout` prints in pipeline or MCP modules
- [ ] External binaries called via `argv` lists only (no `shell=True`)
- [ ] Root and bundled data templates remain in sync (`config.example.json` == `src/dropzone_clipper/data/config.example.json`)
