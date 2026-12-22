"""Compatibility import for icerx_renewable.compat.api."""

import sys

from icerx_renewable.compat import api as _impl
from icerx_renewable.compat.api import *  # noqa: F403

if __name__ == "__main__":
    _impl.serve()
else:
    sys.modules[__name__] = _impl
