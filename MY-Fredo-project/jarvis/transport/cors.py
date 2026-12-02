from __future__ import annotations

import re
from typing import Optional

from jarvis.kernel.config import Config

# Accept localhost / 127.0.0.1 on any Vite dev/preview port range
_LOCALHOST_PATTERN = re.compile(
    r"^https?://(localhost|127\.0\.0\.1):(\d+)$"
)

_VITE_PORTS = set(range(5173, 5200)) | set(range(4173, 4200))


def is_origin_allowed(origin: Optional[str], config: Config) -> bool:
    if origin is None:
        # Allow null origin in dev (file://, Postman, curl)
        return True
    allowed = set(config.allowed_origins_list())
    if origin in allowed:
        return True
    m = _LOCALHOST_PATTERN.match(origin)
    if m and int(m.group(2)) in _VITE_PORTS:
        return True
    return False
