## Letterpress Type 3D Print Generator

A command-line Python tool that converts TTF/OTF font files into STL files for 3D-printed letterpress type blocks. Each character becomes a rectangular body with a raised, mirror-imaged relief — matching the geometry of traditional metal letterpress type.

Inspired by [jonathanzong/3d-print-letterpress](https://github.com/jonathanzong/3d-print-letterpress).

---

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```
python main.py <font> <output> [options]
```

### Arguments

| Argument | Description |
|---|---|
| `font` | Input TTF or OTF font file |
| `output` | Output STL file, or output directory when `--split` is used |

### Options

| Option | Default | Description |
|---|---|---|
| `--chars "ABC..."` | Printable ASCII (no space) | Characters to generate |
| `--size PT` | `72` | Type body size in points (72 pt ≈ 25.4 mm) |
| `--type-height MM` | `23.317` | Total block height in mm (0.918 in = standard letterpress) |
| `--relief MM` | `1.5` | Height of the raised letter above the body |
| `--split` | off | Write one STL file per character into the output directory |

### Examples

Generate all printable ASCII characters into a single STL:
```bash
python main.py fonts/myfont.ttf output.stl
```

Generate specific characters at 36pt:
```bash
python main.py fonts/myfont.ttf output.stl --chars "Hello, World!" --size 36
```

Generate one STL per character into a directory:
```bash
python main.py fonts/myfont.ttf output/ --split
```

## Output

**Combined mode** (default): all type blocks are arranged side by side in a single STL file.

**Split mode** (`--split`): each character is written as a separate file in the output directory. Filenames are derived from the character:
- Letters: `upper_A.stl`, `lower_a.stl`
- Digits: `1.stl`
- Punctuation: `exclamation_mark.stl`, `comma.stl`, etc.

## Type block geometry

Each block mirrors standard letterpress type dimensions:

```
         ___________
        |  (relief) |  <- raised letter, mirror-imaged (RELIEF_HEIGHT, default 1.5 mm)
        |___________|
        |           |
        |   shank   |  <- rectangular body (TYPE_HEIGHT - RELIEF_HEIGHT)
        |___________|

  width = glyph advance width
  depth = 1 em
  total height = TYPE_HEIGHT (default 23.317 mm / 0.918 in)
```
