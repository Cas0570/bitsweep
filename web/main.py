# /// script
# dependencies = [
#     "pygame-ce",
# ]
# ///
"""The browser entry point that pygbag packs together with the ``bitsweep`` package.

The block above tells pygbag to load pygame-ce before the game starts. Build the page with
``uv run --group web python -m tools.build_web``; see the README.
"""

import asyncio

from bitsweep.web import main

asyncio.run(main())
