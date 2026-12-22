"""Compatibility import for icerx_renewable.adapters.eia_mer."""

import sys

from icerx_renewable.adapters import eia_mer as _impl
from icerx_renewable.adapters.eia_mer import *  # noqa: F403

if __name__ == "__main__":
    pass
else:
    sys.modules[__name__] = _impl
