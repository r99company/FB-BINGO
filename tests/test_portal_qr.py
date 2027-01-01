import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import re
from urllib.parse import parse_qs, urlsplit
import pytest

from app.cards import SeriesGenerator, CardModel
from app.printing import A4SvgRenderer, PrintStyle
from app.printing.qr import card_lookup_url, qr_matrix, render_qr_svg, load_portal_url, save_portal_url

PORTAL = "https://fb-bingo-consulta-demo.independentpika1024.chatgpt.site/"


def test_lookup_url_preserves_query_and_exact_serial():
    url = card_lookup_url(PORTAL + "?venue=uno&carton=old&blank=", "0001-000001")
    assert parse_qs(urlsplit(url).query, keep_blank_values=True) == {
        "venue": ["uno"], "blank": [""], "carton": ["0001-000001"]}
    assert qr_matrix(PORTAL, "0001-000001") == qr_matrix(PORTAL, "0001-000001")
    assert qr_matrix(PORTAL, "0001-000001") != qr_matrix(PORTAL, "0001-000002")
    matrix = qr_matrix(PORTAL, "0001-000001")
    assert all(not bit for row in matrix[:4] for bit in row)
    assert all(not bit for row in matrix[-4:] for bit in row)
    assert all(not bit for row in matrix for bit in (*row[:4], *row[-4:]))
    assert 54 / len(matrix) >= 1


@pytest.mark.parametrize("url", ["http://example.com", "https://", "https://a:b@example.com", "https://example.com/#x"])
def test_invalid_url_rejected(url):
    with pytest.raises(ValueError):
        card_lookup_url(url, "0001-000001")


def test_missing_configuration_is_not_fake_qr(monkeypatch, tmp_path):
    monkeypatch.setattr("app.printing.qr._config_path", lambda: tmp_path / "portal.txt")
    assert load_portal_url() == ""
    missing = "".join(render_qr_svg("", "0001-000001", 0, 0, 54))
    assert "SIN URL QR" in missing and 'class="qr-code"' not in missing
    assert save_portal_url(PORTAL) == PORTAL
    assert load_portal_url() == PORTAL
    with pytest.raises(ValueError):
        save_portal_url("http://example.com")
    assert load_portal_url() == PORTAL
    assert save_portal_url("") == ""


def test_real_svg_qr_count_and_reprint_identity():
    series = SeriesGenerator(seed=7).generate("0001", CardModel.A, 1)
    renderer = A4SvgRenderer(style=PrintStyle(portal_base_url=PORTAL))
    svg = renderer.render_columns(series.cards, series.cards)
    assert svg.count('class="qr-code"') == 12
    assert svg == renderer.render_columns(series.cards, series.cards)
    assert set(re.findall(r'ID: (\d{4}-\d{6})', svg)) == {c.serial for c in series.cards}
    assert 'class="qr-code"' not in A4SvgRenderer(style=PrintStyle(show_qr_zone=False, portal_base_url=PORTAL)).render(series.cards)


@pytest.mark.parametrize("enabled, configured", [(True, True), (True, False), (False, True)])
def test_qr_panel_aligned_with_grid_and_quiet_zone_is_not_obstructed(enabled, configured):
    from xml.etree import ElementTree as ET

    ns = {"s": "http://www.w3.org/2000/svg"}
    series = SeriesGenerator(seed=7).generate("0001", CardModel.A, 1)
    style = PrintStyle(show_qr_zone=enabled, portal_base_url=PORTAL if configured else "")
    renderer = A4SvgRenderer(style=style)
    groups = ET.fromstring(renderer.render_columns(series.cards, duplicate_column=True))
    for group in groups.findall("s:g", ns):
        cells = group.findall("s:rect[@class='number-cell']", ns)
        panel = group.find("s:rect[@class='qr-panel']", ns)
        zone = group.find("s:rect[@class='qr-zone']", ns)
        caption = group.find("s:text[@class='qr-caption']", ns)
        if not enabled:
            assert panel is zone is caption is None
            continue
        assert panel is not None and zone is not None
        px, py, pw, ph = (float(panel.get(key)) for key in ("x", "y", "width", "height"))
        x, y, w, h = (float(zone.get(key)) for key in ("x", "y", "width", "height"))
        assert py == pytest.approx(min(float(c.get("y")) for c in cells), abs=.02)
        assert py + ph == pytest.approx(max(float(c.get("y")) + float(c.get("height")) for c in cells), abs=.02)
        assert px >= max(float(c.get("x")) + float(c.get("width")) for c in cells) + 2.9
        assert w == h == pytest.approx(54, abs=.01)
        assert x - px == pytest.approx(px + pw - x - w, abs=.02)
        assert y >= py and y + h <= py + ph
        assert zone.get("fill") == "#FFFFFF"
        if configured:
            assert caption is not None and caption.text == "ESCANEA"
            assert float(caption.get("y")) < y
            assert group.find("s:path[@class='qr-code']", ns) is not None
        else:
            assert caption is None
            assert group.find("s:path[@class='qr-code']", ns) is None
