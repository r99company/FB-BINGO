from xml.etree import ElementTree as ET

from app.cards import CardModel, SeriesGenerator
from app.printing import A4PrintLayout, A4SvgRenderer, PrintStyle

NS = {"s": "http://www.w3.org/2000/svg"}


def test_twelve_card_grid_and_qr_have_disjoint_regions():
    gen = SeriesGenerator(seed=173)
    left = gen.generate("0001", CardModel.A, 1).cards
    right = gen.generate("0002", CardModel.A, 7).cards
    for qr in (False, True):
        renderer = A4SvgRenderer(style=PrintStyle(show_qr_zone=qr))
        for groups, cards in (
            (ET.fromstring(renderer.render_columns(left, right)).findall("s:g", NS),
             [c for pair in zip(left, right) for c in pair]),
            (ET.fromstring(renderer.render(left)).findall("s:g", NS), left),
            (ET.fromstring(renderer.render_columns(left, left)).findall("s:g", NS),
             [c for pair in zip(left, left) for c in pair]),
        ):
            assert len(groups) == len(cards)
            for group, card in zip(groups, cards):
                children = group.findall("s:rect", NS)
                cells = [r for r in children if r.attrib.get("class") == "number-cell"]
                assert len(cells) == 27
                width = float(children[0].attrib["width"])
                height = float(children[0].attrib["height"])
                xmin = min(float(r.attrib["x"]) for r in cells)
                xmax = max(float(r.attrib["x"]) + float(r.attrib["width"]) for r in cells)
                ymin = min(float(r.attrib["y"]) for r in cells)
                ymax = max(float(r.attrib["y"]) + float(r.attrib["height"]) for r in cells)
                assert xmin >= 3.9 and xmax <= width - 3.9
                assert ymin >= 25 and ymax <= height - 17
                nums = [n.text for n in group.findall("s:text", NS)
                        if "*" not in (n.text or "") and (n.text or "").isdigit()
                        and ymin <= float(n.attrib["y"]) <= ymax]
                assert nums == [str(v) for row in card.grid for v in row if v is not None]
                assert any(n.text == f"ID: {card.serial}" for n in group.findall("s:text", NS))
                if qr:
                    zone = group.find("s:rect[@class='qr-zone']", NS)
                    assert zone is not None
                    assert float(zone.attrib["x"]) >= xmax + 3.9
                    assert float(zone.attrib["width"]) >= 53.9
                    assert float(zone.attrib["x"]) + float(zone.attrib["width"]) <= width - 3.9
                else:
                    assert group.find("s:rect[@class='qr-zone']", NS) is None


def test_default_a4_margins_and_cut_gap_retained():
    layout = A4PrintLayout()
    assert layout.card_width_mm == 97
    assert layout.card_height_mm == 45.5
    assert layout.margin_x_mm == 6.5
    assert layout.margin_y_mm == 5.75
    assert layout.horizontal_gap_mm == 3
    assert layout.vertical_gap_mm == 2.5
