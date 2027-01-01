"""Supply Windows installed fonts to Qt's offscreen FreeType test backend."""
import os
from pathlib import Path
import sys

# Qt 6.8's Windows offscreen plugin uses FreeType, unlike the native Windows
# GUI font database. It searches QT_QPA_FONTDIR or Qt/libs/fonts (not shipped
# by PySide6). Real installed font faces are required for PDF text embedding.
if sys.platform == "win32" and not os.environ.get("QT_QPA_FONTDIR"):
    font_dir = Path(os.environ.get("WINDIR", os.environ.get("SystemRoot", r"C:\Windows"))) / "Fonts"
    if font_dir.is_dir():
        os.environ["QT_QPA_FONTDIR"] = str(font_dir)
