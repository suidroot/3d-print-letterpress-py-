# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Purpose

A Python tool that generates STL files for 3D-printed letterpress type blocks from TTF font files.

## Running

```bash
python main.py <font.ttf> <output.stl> [--chars "ABC"] [--size 72] [--type-height 23.317] [--relief 1.5]
```

- `--chars`: characters to generate (default: printable ASCII minus space)
- `--size`: body size in points (default: 72 pt ≈ 25.4 mm)
- `--type-height`: total block height in mm (default: 23.317 mm = 0.918 in, standard letterpress)
- `--relief`: raised letter height above body in mm (default: 1.5)

Install dependencies: `pip install -r requirements.txt`

## Architecture

All code is in [main.py](main.py). Pipeline:

1. **Font loading** (`fontTools.ttLib.TTFont`) — reads TTF/OTF, extracts UPM, ascender/descender, and cmap.
2. **Glyph → 2D polygon** (`glyph_to_polygon`) — draws each glyph with `RecordingPen`, tessellates `qCurveTo`/`curveTo` segments into polylines, builds `shapely.Polygon` contours, then XORs them for even-odd fill (handles counters like the hole in "O").
3. **2D → 3D** (`make_type_block`) — creates a rectangular shank (box) and extrudes the mirrored glyph polygon on top as the relief. The glyph is X-mirrored so the printed impression reads correctly.
4. **Layout** (`arrange_blocks`) — places blocks side by side along X.
5. **Export** — `trimesh.util.concatenate` + `mesh.export()` writes binary STL.

Key constants (overridable via CLI): `TYPE_HEIGHT_MM`, `RELIEF_HEIGHT_MM`, `BEZIER_STEPS`, `GRID_GAP_MM`.
