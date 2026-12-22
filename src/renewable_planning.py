"""Compatibility import for icerx_renewable.compat.planning."""

import sys

from icerx_renewable.compat import planning as _impl
from icerx_renewable.compat.planning import *  # noqa: F403

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
