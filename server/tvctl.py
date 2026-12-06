"""CLI per la TV LG.

    python -m server.tvctl pair 192.168.1.50
    python -m server.tvctl apps 192.168.1.50
"""

from __future__ import annotations

import sys

from .skills.tv import main

if __name__ == "__main__":
    sys.exit(main())
