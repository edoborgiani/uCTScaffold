"""uCTScaffold: surface topography, roughness, porosity and topology from µCT TIFF stacks."""

from .config import Config

__version__ = "1.0.0"
__all__ = ["Config", "run", "__version__"]


def run(cfg, log=print, progress=None):
    from .pipeline import run as _run

    return _run(cfg, log=log, progress=progress)
