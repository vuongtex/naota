"""API map of a custom connection. See cach-noi.md for how the app wires it."""
from .fetch import Limits
from .service import ApiMap, Deps

__all__ = ["ApiMap", "Deps", "Limits"]
