"""Compatibility import for icerx_renewable.services.eia_service."""

import sys

from icerx_renewable.services import eia_service as _impl
from icerx_renewable.services.eia_service import *  # noqa: F403

if __name__ == "__main__":
    pass
else:
    sys.modules[__name__] = _impl
