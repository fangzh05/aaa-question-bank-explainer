from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "scripts"))
_TESTS = _ROOT / "scripts" / "test_provider_runtime.py"
_SPEC = importlib.util.spec_from_file_location("script_provider_runtime_tests", _TESTS)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

for _name, _value in vars(_MODULE).items():
    if _name.startswith("test_"):
        globals()[_name] = _value
