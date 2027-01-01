"""Stable, offline-generated QR identifiers for printed cartones.

A QR identifies a persisted card, not ownership, a draw, or an authorization.
The public portal must independently validate its current partida.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import qrcode

from app.settings.paths import application_data_dir

MIN_MODULE_PT = 1.0  # ~0.35 mm at actual print size


def card_lookup_url(base_url: str, serial: str) -> str:
    raw = base_url.strip()
    if not raw or any(c.isspace() or ord(c) < 32 for c in raw):
        raise ValueError("Configura una URL HTTPS válida para el portal")
    try:
        parts = urlsplit(raw)
        host = parts.hostname
        _ = parts.port
    except ValueError as exc:
        raise ValueError("Configura una URL HTTPS válida para el portal") from exc
    if parts.scheme != "https" or not host or parts.username or parts.password or parts.fragment:
        raise ValueError("La URL debe ser HTTPS, sin contraseña ni fragmento")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "carton"]
    query.append(("carton", serial))
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urlencode(query), ""))


def qr_matrix(base_url: str, serial: str) -> tuple[tuple[bool, ...], ...]:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4, box_size=1)
    payload = card_lookup_url(base_url, serial)
    if len(payload.encode("utf-8")) > 160:
        raise ValueError("La URL del QR es demasiado larga; usa una URL más corta.")
    qr.add_data(payload)
    qr.make(fit=True)
    return tuple(tuple(row) for row in qr.get_matrix())


def render_qr_svg(base_url: str, serial: str, x: float, y: float, size: float) -> list[str]:
    # A blank reservation is intentionally NOT a fake, scannable-looking QR.
    background = f'<rect class="qr-zone" x="{x:.3f}" y="{y:.3f}" width="{size:.3f}" height="{size:.3f}" fill="#FFFFFF"/>'
    if not base_url.strip():
        return [background,
                f'<text x="{x+size/2:.3f}" y="{y+size/2:.3f}" text-anchor="middle" font-family="Arial" font-size="3.5" fill="#475569">SIN URL QR</text>']
    matrix = qr_matrix(base_url, serial)
    step = size / len(matrix)
    if step < MIN_MODULE_PT:
        raise ValueError("El QR quedaría demasiado pequeño. Usa una URL más corta o un cartón mayor.")
    path = []
    for row, values in enumerate(matrix):
        start = None
        for col, bit in enumerate((*values, False)):
            if bit and start is None:
                start = col
            elif not bit and start is not None:
                # Absolute integer-ish coordinates, no nested transforms: preserve native Qt PDF path.
                a, b = x+start*step, y+row*step
                run = (col-start)*step
                path.append(f'M{a:.4f} {b:.4f}h{run:.4f}v{step:.4f}h-{run:.4f}z')
                start = None
    return [background, f'<path class="qr-code" d="{" ".join(path)}" fill="#000000" shape-rendering="crispEdges"/>']


def _config_path() -> Path:
    return application_data_dir() / "portal_qr_url.txt"


def load_portal_url() -> str:
    try:
        return _config_path().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def save_portal_url(value: str) -> str:
    value = value.strip()
    if value:
        # Validate fit for the standard A4 54pt QR before storing configuration.
        if 54 / len(qr_matrix(value, "0001-000001")) < MIN_MODULE_PT:
            raise ValueError("La URL es demasiado larga para el QR estándar de 19 mm.")
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(value, encoding="utf-8")
    tmp.replace(path)
    return value
