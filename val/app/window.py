"""Open Guinevere's window: the web UI in val/webui, backed by the Python Api."""
from __future__ import annotations

import sys
from pathlib import Path

from val.app.api import Api
from val.app.winicon import apply_icon, set_app_id

WEBUI = Path(__file__).resolve().parent.parent / "webui" / "index.html"


def run(debug: bool = False) -> None:
    try:
        import webview
    except ImportError:
        sys.exit("pywebview isn't installed. Run:  python -m pip install -r requirements.txt")
    set_app_id()                  # its own taskbar entry and icon, not python.exe's
    api = Api()
    window = webview.create_window("Guinevere", url=WEBUI.as_uri(), js_api=api, width=1280, height=860,
                                   min_size=(980, 680), background_color="#0B0912")
    api._attach(window)
    window.events.loaded += api._setup_drop
    window.events.shown += lambda: apply_icon(window)
    window.events.loaded += lambda: apply_icon(window)
    try:
        webview.start(debug=debug)
    finally:
        for w in api._download_pool:
            w.stop()
        api._share.stop()
