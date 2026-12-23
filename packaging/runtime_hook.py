"""Select the bundled Linux engine before NiceGUI/pywebview are imported."""

import os
import sys

if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_API", "pyside6")
    os.environ.setdefault("PYWEBVIEW_GUI", "qt")
