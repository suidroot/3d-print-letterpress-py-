#!/usr/bin/env python3
"""Letterpress Type 3D Print Generator.

Converts TTF/OTF font files into STL files for 3D-printed letterpress type blocks.
Each character becomes a rectangular body with a raised, mirror-imaged relief —
matching the geometry of traditional metal letterpress type.
"""

import argparse
import string
import sys
from pathlib import Path

import numpy as np
import trimesh
import trimesh.creation
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon
from shapely.validation import make_valid


# Standard letterpress type height: 0.918 inches in mm
TYPE_HEIGHT_MM = 23.317
# Height of the raised glyph relief above the body
RELIEF_HEIGHT_MM = 1.5
# Tessellation steps per Bezier curve segment
BEZIER_STEPS = 16
# Gap between type blocks when arranged in the output
GRID_GAP_MM = 1.0


# ---------------------------------------------------------------------------
# Bezier helpers
# ---------------------------------------------------------------------------

def _cubic(p0, p1, p2, p3, n=BEZIER_STEPS):
    """Sample a cubic Bezier, returning n points (start excluded, end included)."""
    t = np.linspace(0, 1, n + 1)[1:, None]
    u = 1 - t
    return u**3 * p0 + 3 * u**2 * t * p1 + 3 * u * t**2 * p2 + t**3 * p3


def _quadratic(p0, p1, p2, n=BEZIER_STEPS):
    """Sample a quadratic Bezier, returning n points (start excluded, end included)."""
    t = np.linspace(0, 1, n + 1)[1:, None]
    u = 1 - t
    return u**2 * p0 + 2 * u * t * p1 + t**2 * p2


# ---------------------------------------------------------------------------
# Glyph -> Shapely polygon
# ---------------------------------------------------------------------------

def glyph_to_polygon(glyph, scale):
    """Convert a font glyph outline to a Shapely geometry (mm).

    Uses an even-odd (XOR) fill rule to correctly represent counters
    (inner holes) such as the inside of 'O' or 'A'.

    Returns a Polygon/MultiPolygon, or None for empty/space glyphs.
    """
    pen = RecordingPen()
    try:
        glyph.draw(pen)
    except Exception:
        return None

    if not pen.value:
        return None

    contours = []
    pts = []
    pos = np.zeros(2)

    for op, args in pen.value:
        if op == "moveTo":
            pts = [np.array(args[0], float)]
            pos = pts[0]
        elif op == "lineTo":
            pos = np.array(args[0], float)
            pts.append(pos)
        elif op == "qCurveTo":
            # TrueType quadratic spline; final arg is the on-curve endpoint.
            offcurves = [np.array(a, float) for a in args[:-1]]
            endpoint = np.array(args[-1], float)
            if len(offcurves) == 1:
                pts.extend(_quadratic(pos, offcurves[0], endpoint).tolist())
            else:
                # Multiple off-curves: insert implied on-curves at midpoints.
                cur = pos
                for i, off in enumerate(offcurves):
                    nxt = (off + offcurves[i + 1]) / 2 if i < len(offcurves) - 1 else endpoint
                    pts.extend(_quadratic(cur, off, nxt).tolist())
                    cur = nxt
            pos = endpoint
        elif op == "curveTo":
            # CFF cubic Bezier.
            cps = [np.array(a, float) for a in args]
            pts.extend(_cubic(pos, cps[0], cps[1], cps[2]).tolist())
            pos = cps[2]
        elif op in ("closePath", "endPath"):
            if len(pts) >= 3:
                contours.append(pts)
            pts = []

    if not contours:
        return None

    polys = []
    for contour in contours:
        coords = [(p[0] * scale, p[1] * scale) for p in contour]
        try:
            p = make_valid(Polygon(coords))
            if not p.is_empty and p.area > 1e-6:
                polys.append(p)
        except Exception:
            pass

    if not polys:
        return None

    # XOR successive contours implements the even-odd fill rule used by fonts.
    result = polys[0]
    for p in polys[1:]:
        result = result.symmetric_difference(p)

    return result if not result.is_empty else None


# ---------------------------------------------------------------------------
# 2-D -> 3-D extrusion
# ---------------------------------------------------------------------------

def _extrude(geometry, height):
    """Extrude a Shapely Polygon or MultiPolygon to a trimesh solid."""
    if isinstance(geometry, Polygon):
        polys = [geometry]
    elif isinstance(geometry, MultiPolygon):
        polys = list(geometry.geoms)
    elif hasattr(geometry, "geoms"):
        polys = [g for g in geometry.geoms if isinstance(g, Polygon)]
    else:
        return None

    meshes = []
    for poly in polys:
        if poly.is_empty or poly.area < 1e-6:
            continue
        try:
            meshes.append(trimesh.creation.extrude_polygon(poly, height))
        except Exception:
            pass

    if not meshes:
        return None
    return trimesh.util.concatenate(meshes) if len(meshes) > 1 else meshes[0]


# ---------------------------------------------------------------------------
# Type block construction
# ---------------------------------------------------------------------------

def make_type_block(glyph, units_per_em, descender_units, em_size_mm,
                    type_height=TYPE_HEIGHT_MM, relief_height=RELIEF_HEIGHT_MM):
    """Build a letterpress type block mesh for a single glyph.

    Structure (Z axis = type height):
      - Shank  : rectangular body from Z=0 to Z=(TYPE_HEIGHT - RELIEF_HEIGHT)
      - Relief : raised glyph outline from Z=shank_top to Z=TYPE_HEIGHT

    The glyph is mirrored on X so the printed impression reads correctly.

    Returns a trimesh.Trimesh.
    """
    scale = em_size_mm / units_per_em
    advance_mm = max(glyph.width * scale, 1.0)
    shank_h = type_height - relief_height

    # Rectangular shank with bottom at Z=0.
    shank = trimesh.creation.box(extents=[advance_mm, em_size_mm, shank_h])
    shank.apply_translation([advance_mm / 2, em_size_mm / 2, shank_h / 2])

    outline = glyph_to_polygon(glyph, scale)
    if outline is None or outline.is_empty:
        return shank

    # Shift glyph so the descender sits at Y=0 of the body.
    y_shift = -descender_units * scale  # descender is negative -> positive shift
    outline = affinity.translate(outline, yoff=y_shift)

    # Mirror X around the advance-width centre (letterpress type face is reversed).
    outline = affinity.scale(outline, xfact=-1, origin=(advance_mm / 2, 0))

    relief = _extrude(outline, relief_height)
    if relief is None:
        return shank

    relief.apply_translation([0, 0, shank_h])

    return trimesh.util.concatenate([shank, relief])


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def arrange_blocks(blocks):
    """Place type blocks side by side along the X axis, bottom at Z=0."""
    meshes = []
    x = 0.0
    for _char, mesh in blocks:
        m = mesh.copy()
        min_x = m.bounds[0][0]
        m.apply_translation([x - min_x, 0, 0])
        meshes.append(m)
        x += (m.bounds[1][0] - m.bounds[0][0]) + GRID_GAP_MM
    return meshes


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _char_filename(char):
    """Return a safe STL filename for a character.

    Alphanumeric characters use the character directly (with case disambiguation:
    upper gets a 'upper_' prefix so 'A' and 'a' don't collide on case-insensitive
    file systems). Everything else uses the Unicode name, falling back to U+XXXX.
    """
    if char.isalpha():
        prefix = "upper_" if char.isupper() else "lower_"
        return f"{prefix}{char}.stl"
    if char.isdigit():
        return f"{char}.stl"
    import unicodedata
    try:
        name = unicodedata.name(char).lower().replace(" ", "_")
    except ValueError:
        name = f"U{ord(char):04X}"
    return f"{name}.stl"


def main():
    parser = argparse.ArgumentParser(
        description="Generate an STL of 3D-printable letterpress type from a TTF/OTF font."
    )
    parser.add_argument("font", type=Path, help="Input TTF or OTF font file")
    parser.add_argument(
        "output",
        type=Path,
        help="Output STL file, or output directory when --split is used",
    )
    parser.add_argument(
        "--split",
        action="store_true",
        help="Write one STL per character into the output directory",
    )
    parser.add_argument(
        "--chars",
        default=string.ascii_letters + string.digits + string.punctuation,
        help="Characters to generate (default: printable ASCII, excluding space)",
    )
    parser.add_argument(
        "--size",
        type=float,
        default=72.0,
        metavar="PT",
        help="Type body size in points (default: 72 pt ~= 25.4 mm)",
    )
    parser.add_argument(
        "--type-height",
        type=float,
        default=TYPE_HEIGHT_MM,
        metavar="MM",
        help=f"Total type height in mm (default: {TYPE_HEIGHT_MM:.3f}, standard letterpress)",
    )
    parser.add_argument(
        "--relief",
        type=float,
        default=RELIEF_HEIGHT_MM,
        metavar="MM",
        help=f"Relief height in mm (default: {RELIEF_HEIGHT_MM})",
    )
    args = parser.parse_args()

    type_height = args.type_height
    relief_height = args.relief

    if not args.font.exists():
        print(f"error: font file not found: {args.font}", file=sys.stderr)
        sys.exit(1)

    em_size_mm = args.size * 25.4 / 72.0  # points -> mm

    print(f"Loading font: {args.font}")
    font = TTFont(str(args.font))
    units_per_em = font["head"].unitsPerEm
    glyph_set = font.getGlyphSet()

    try:
        descender = font["OS/2"].sTypoDescender
    except Exception:
        descender = -int(units_per_em * 0.2)

    cmap = font.getBestCmap()
    if cmap is None:
        print("error: font has no usable cmap table", file=sys.stderr)
        sys.exit(1)

    blocks = []
    skipped = []
    for char in args.chars:
        glyph_name = cmap.get(ord(char))
        if glyph_name is None or glyph_name not in glyph_set:
            skipped.append(char)
            continue
        try:
            glyph = glyph_set[glyph_name]
            mesh = make_type_block(glyph, units_per_em, descender, em_size_mm,
                                   type_height=type_height, relief_height=relief_height)
            blocks.append((char, mesh))
            print(f"  {repr(char)}")
        except Exception as exc:
            print(f"  warning: skipping {repr(char)}: {exc}", file=sys.stderr)

    if skipped:
        print(f"Skipped (not in font): {''.join(skipped)}")

    if not blocks:
        print("error: no glyphs could be generated", file=sys.stderr)
        sys.exit(1)

    if args.split:
        args.output.mkdir(parents=True, exist_ok=True)
        for char, mesh in blocks:
            filename = _char_filename(char)
            dest = args.output / filename
            mesh.export(str(dest))
            print(f"  {repr(char)} -> {dest}")
        print(f"Exported {len(blocks)} files to {args.output}/")
    else:
        print(f"Arranging {len(blocks)} type blocks...")
        meshes = arrange_blocks(blocks)
        combined = trimesh.util.concatenate(meshes) if len(meshes) > 1 else meshes[0]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        combined.export(str(args.output))
        print(f"Exported -> {args.output}")


if __name__ == "__main__":
    main()
