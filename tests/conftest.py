"""
conftest.py — Make `src/` importable for tests without installing the package.

Run tests from the project root with:
    pytest
or:
    pytest -q
"""

import sys
from pathlib import Path

_SRC = Path(__file__).parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
