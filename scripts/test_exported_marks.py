#!/usr/bin/env python3
"""Check that the variable TTFs actually contain the attachments in the VFJs."""

import json
from pathlib import Path

from fontTools.ttLib import TTFont


ROOT = Path(__file__).resolve().parent.parent


def attachment_pairs(font):
    layout = font["GPOS"].table
    pairs = set()
    for feature in layout.FeatureList.FeatureRecord:
        if feature.FeatureTag not in ("mark", "mkmk"):
            continue
        for index in feature.Feature.LookupListIndex:
            for sub in layout.LookupList.Lookup[index].SubTable:
                sub = getattr(sub, "ExtSubTable", sub)
                if hasattr(sub, "BaseArray"):
                    bases = zip(sub.BaseCoverage.glyphs, (r.BaseAnchor for r in sub.BaseArray.BaseRecord))
                    marks = list(zip(sub.MarkCoverage.glyphs, sub.MarkArray.MarkRecord))
                elif hasattr(sub, "Mark2Array"):
                    bases = zip(sub.Mark2Coverage.glyphs, (r.Mark2Anchor for r in sub.Mark2Array.Mark2Record))
                    marks = list(zip(sub.Mark1Coverage.glyphs, sub.Mark1Array.MarkRecord))
                elif hasattr(sub, "LigatureArray"):
                    # FontLab 9 can encode a source anchor (e.g. on AE) on a
                    # ligature component. The VFJ declares the pair per glyph.
                    bases = (
                        (glyph, component.LigatureAnchor)
                        for glyph, lig in zip(sub.LigatureCoverage.glyphs, sub.LigatureArray.LigatureAttach)
                        for component in lig.ComponentRecord
                    )
                    marks = list(zip(sub.MarkCoverage.glyphs, sub.MarkArray.MarkRecord))
                else:
                    continue
                for base, anchors in bases:
                    pairs.update((base, mark) for mark, rec in marks if anchors[rec.Class])
    return pairs


def check(style):
    source = ROOT / "sources" / "vfj" / f"FlightlineCode-{style}.vfj"
    data = json.loads(source.read_bytes())["font"]
    master = data["defaultMaster"]
    with TTFont(ROOT / "ttf" / "variable" / f"FlightlineCode-{style}-VF.ttf") as font:
        cmap = font.getBestCmap()
        anchors = {}
        for glyph in data["glyphs"]:
            # FontLab uses a hex string for one code, or an integer array for aliases.
            codes = glyph.get("unicodes", [])
            if glyph.get("unicode"):
                codes = [int(glyph["unicode"], 16)]
            if not codes:
                continue
            target = cmap[codes[0]]
            for code in codes[1:]:
                assert cmap[code] == target, (
                    f"{style}: U+{code:04X} and U+{codes[0]:04X} must share {glyph['name']}"
                )
            layer = next((layer for layer in glyph["layers"] if layer["name"] == master), {})
            if layer.get("anchors"):
                anchors[target] = {a["name"] for a in layer["anchors"]}
        marks = [
            (glyph, name[1:]) for glyph, names in anchors.items()
            for name in names if name.startswith("_")
        ]
        assert marks, f"{style}: no attaching marks in {master}"
        for name, _ in marks:
            assert font["hmtx"][name][0] == 0, f"{style}: {name} advances the cursor"
        expected = {
            (base, mark) for mark, anchor in marks
            for base, names in anchors.items() if anchor in names
        }
        missing = sorted(expected - attachment_pairs(font))
        assert not missing, f"{style}: {len(missing)} missing attachments; first: {missing[0]}"
        print(f"{style}: {len(marks)} combining marks, {len(expected)} attachments")


if __name__ == "__main__":
    for style in ("Regular", "Italic"):
        check(style)
