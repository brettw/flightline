"""Check the style metadata in both proportional Flightline exports."""

import argparse
from pathlib import Path

from fontTools.ttLib import TTFont


TTF_DIR = Path(__file__).resolve().parents[1] / "ttf" / "variable"


def check(font, italic):
    def name(name_id):
        return font["name"].getName(name_id, 3, 1, 0x409).toUnicode()

    stat = font["STAT"].table
    axes = stat.DesignAxisRecord.Axis
    assert [axis.axisTag for axis in font["fvar"].axes] == ["wght"], (
        "Flightline must have only wght in fvar, including hidden axes"
    )
    assert [axis.AxisTag for axis in axes] == ["wght", "ital"], (
        "Expected wght and ital in STAT. Use Flightline Variable TT or run prepare_variable_font.py."
    )
    assert axes[0].AxisOrdering < axes[1].AxisOrdering
    values = stat.AxisValueArray.AxisValue
    (style,) = [v for v in values if v.AxisIndex == 1]
    assert style.Value == int(italic)
    if italic:
        assert style.Format == 1 and style.Flags == 0 and name(style.ValueNameID) == "Italic"
    else:
        assert style.Format == 3 and style.LinkedValue == 1
        assert style.Flags == 2 and name(style.ValueNameID) == "Normal"

    # Compose from STAT alone. The fallback only applies if every label is elided.
    labels = {}
    assert len(font["fvar"].instances) == 6
    for instance in font["fvar"].instances:
        wght = instance.coordinates["wght"]
        (weight,) = [v for v in values if v.AxisIndex == 0 and v.RangeMinValue <= wght <= v.RangeMaxValue]
        assert weight.NominalValue == wght
        parts = [name(v.ValueNameID) for v in (weight, style) if not v.Flags & 2]
        label = " ".join(parts) or name(stat.ElidedFallbackNameID)
        expected = name(instance.subfamilyNameID)
        assert label == expected, f"wght {wght:g}: STAT gives {label!r}, fvar gives {expected!r}"
        labels[wght] = label
    assert set(labels) == {100, 200, 300, 400, 500, 700}
    return [labels[w] for w in sorted(labels)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=TTF_DIR)
    args = parser.parse_args()
    names = set()
    for face in ("Regular", "Italic"):
        path = args.directory / f"Flightline-{face}-VF.ttf"
        with TTFont(path) as font:
            labels = check(font, face == "Italic")
            print(f"{path.name}: {', '.join(labels)}")
            names.update(labels)
    assert len(names) == 12, "Duplicate style names across Flightline exports"
