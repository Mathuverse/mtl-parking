"""Can I park here? Montréal curb parking rules from the city's open data."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("mtl-parking")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0.0.0"
