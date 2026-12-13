"""Prepare an exported Flightline variable TTF for distribution.

The FontLab export hook adds the fixed style to Flightline's STAT table.
The command-line finalizer also removes hints. Flightline Code receives
only the hinting changes.
"""

import json
from io import BytesIO
from pathlib import Path


def add_italic_stat(font, ttlib):
    """Describe the two separate Flightline faces per OpenType STAT example 5."""
    # Even a hidden, fixed axis in FontLab becomes an fvar axis. Removing
    # it here would also require rebuilding the other variation tables.
    if [a.axisTag for a in font["fvar"].axes] != ["wght"]:
        raise ValueError("Re-export Flightline from the weight-only VFJ before adding STAT ital")

    stat = font["STAT"].table
    axes = stat.DesignAxisRecord.Axis
    if any(a.AxisTag == "ital" for a in axes):
        return False

    # Keep FontLab's weight ranges and place the style after the weight.
    axis = ttlib.tables.otTables.AxisRecord()
    axis.AxisTag = "ital"
    axis.AxisNameID = font["name"].addName("Italic")
    axis.AxisOrdering = max(a.AxisOrdering for a in axes) + 1
    value = ttlib.tables.otTables.AxisValue()
    value.AxisIndex = len(axes)
    if font["head"].macStyle & 2:
        value.Format = 1
        value.Value = 1
        value.Flags = 0
        value.ValueNameID = axis.AxisNameID
    else:
        value.Format = 3
        value.Value = 0
        value.LinkedValue = 1
        value.Flags = 0x0002  # ELIDABLE_AXIS_VALUE_NAME
        value.ValueNameID = font["name"].addName("Normal")
    axes.append(axis)
    stat.AxisValueArray.AxisValue.append(value)
    return True


def postprocess(data):
    """FontLab profile hook. Preserve the hinting chosen at export."""
    from fontlab_private.fontTools import ttLib

    for output in json.loads(data)["outputs"]:
        path = Path(output["path"])
        if path.suffix.lower() != ".ttf":
            continue
        with ttLib.TTFont(path, recalcBBoxes=False, recalcTimestamp=False) as font:
            if "fvar" not in font or font["name"].getBestFamilyName() != "Flightline":
                continue
            if not add_italic_stat(font, ttLib):
                continue
            result = BytesIO()
            font.save(result)
        path.write_bytes(result.getvalue())


def prepare_font(data, ttlib):
    # Use a separate reader to inspect glyphs. If already unhinted, preserve the
    # original glyf and loca bytes rather than recompiling every outline.
    with ttlib.TTFont(BytesIO(data)) as probe:
        if not all(tag in probe for tag in ("glyf", "fvar", "gvar")):
            raise ValueError("Expected a variable TrueType font")
        flightline = probe["name"].getBestFamilyName() == "Flightline"
        glyf = probe["glyf"]
        has_hints = any(getattr(glyf[name], "program", None) for name in probe.getGlyphOrder())

    with ttlib.TTFont(BytesIO(data), recalcBBoxes=False, recalcTimestamp=False) as font:
        if flightline:
            add_italic_stat(font, ttlib)
        if has_hints:
            font["glyf"].removeHinting()
        for tag in ("fpgm", "cvt ", "cvar", "hdmx", "LTSH", "VDMX"):
            if tag in font:
                del font[tag]
        font["head"].flags &= ~((1 << 2) | (1 << 4))

        # Match gftools.fix.fix_unhinted_font: one all-size range, and smart
        # dropout control including stubs. No instruction moves outline points.
        gasp = font["gasp"] = ttlib.newTable("gasp")
        gasp.version = 1
        gasp.gaspRange = {0xFFFF: 0x000F}
        prep = font["prep"] = ttlib.newTable("prep")
        # PUSHW 0x01FF; SCANCTRL; PUSHB 4; SCANTYPE.
        prep.decompile(bytes.fromhex("B8 01 FF 85 B0 04 8D"), font)

        maxp = font["maxp"]
        maxp.maxZones = 1
        maxp.maxStackElements = 1  # Each SCAN instruction consumes its argument.
        maxp.maxTwilightPoints = maxp.maxStorage = 0
        maxp.maxFunctionDefs = maxp.maxInstructionDefs = maxp.maxSizeOfInstructions = 0
        result = BytesIO()
        font.save(result)
        return result.getvalue()


if __name__ == "__main__":
    import argparse
    from fontTools import ttLib

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="FontLab variable TTF export")
    parser.add_argument("output", type=Path, help="destination for the unhinted TTF")
    args = parser.parse_args()
    args.output.write_bytes(prepare_font(args.source.read_bytes(), ttLib))
