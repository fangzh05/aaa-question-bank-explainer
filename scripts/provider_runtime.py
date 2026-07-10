"""Backward-compatible imports and executable entrypoint.

All runtime implementation lives in :mod:`aaa_qb_runtime`.
"""

from __future__ import annotations

import sys

from aaa_qb_runtime import orchestration as _runtime

globals().update(
    {name: getattr(_runtime, name) for name in dir(_runtime) if not name.startswith("__")}
)

if __name__ != "__main__":
    sys.modules[__name__] = _runtime


if __name__ == "__main__":
    raise SystemExit(_runtime._main())
