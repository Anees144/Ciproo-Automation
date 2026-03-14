"""Streamlit default entrypoint.

Default app is the user-facing Ciproo bot.
Run admin portal separately:
    streamlit run admin_panel.py
"""

import importlib
import sys

MODULE = "ciproo_bot"

if MODULE in sys.modules:
    importlib.reload(sys.modules[MODULE])
else:
    importlib.import_module(MODULE)
