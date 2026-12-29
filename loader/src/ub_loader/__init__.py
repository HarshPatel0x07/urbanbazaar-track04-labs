"""ub-loader: load and check a partner order feed."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ub-loader")
except PackageNotFoundError:          # running from a source tree that is not installed
    __version__ = "0+unknown"

__all__ = ["__version__"]
