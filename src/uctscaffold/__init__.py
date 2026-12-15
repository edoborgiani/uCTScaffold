"""uCTScaffold: surface topography, roughness, porosity and topology from µCT TIFF stacks."""

from .config import Config

__version__ = "1.0.0"
__all__ = ["Config", "run", "__version__"]


def run(cfg, log=None, progress=None):
    """Run the full pipeline; the log is printed unless a `log` function is given."""
    from .pipeline import run as _run
    from .pipeline import safe_print

    return _run(cfg, log=log or safe_print, progress=progress)
