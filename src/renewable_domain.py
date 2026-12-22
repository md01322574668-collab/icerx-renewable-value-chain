"""Compatibility import for icerx_renewable.compat.domain."""

import sys

from icerx_renewable.compat import domain as _impl
from icerx_renewable.compat.domain import *  # noqa: F403

if __name__ == "__main__":
    pass
else:
    sys.modules[__name__] = _impl
