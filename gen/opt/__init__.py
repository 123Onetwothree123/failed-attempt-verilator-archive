"""Stage 1 IR optimizer package.

Passes operate on the raw v1 IR dict (the same JSON ``docs/IR.md`` defines) and
must keep it valid.  The shared interfaces live in ``util.py`` and ``pipeline.py``;
new passes go in their own modules and register themselves.
"""

import sys as _sys

from . import patterns as _patterns
from . import bits as _bits

_sys.modules.setdefault(__name__ + ".pipeline.patterns", _patterns)
_sys.modules.setdefault(__name__ + ".pipeline.bits", _bits)
