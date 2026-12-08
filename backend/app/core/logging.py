import logging
from logging.handlers import RotatingFileHandler

from .config import get_settings


def setup_logging() -> None:
    s = get_settings()
    root = logging.getLogger()
    if getattr(root, "_rad_configured", False):
        return
    root.setLevel(s.LOG_LEVEL.upper())
    fmt = logging.Formatter("%(asctime)s %(levelname)-8s %(name)s: %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)
    try:
        fh = RotatingFileHandler(s.logs_dir / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:  # read-only disk etc. - console logging still works
        pass
    root._rad_configured = True  # type: ignore[attr-defined]
