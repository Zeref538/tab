"""The demo's API on Vercel: tab/demo.py's own request handler, run by the host.

Everything under /api/ lands here (see "rewrites" in vercel.json), so one warm
copy answers the page's early wake-up call and the receipt that follows it.
"""

import os

# Vercel refuses a request over 4.5 MB before this code runs, so say 4 here and
# the caller gets a sentence instead of the host's error page.
os.environ.setdefault("TAB_MAX_UPLOAD", str(4 * 1024 * 1024))

from tab import demo  # noqa: E402

# In line, not in a thread: the host pauses this process between requests, and
# a half-loaded reader would be paused with it.
demo.warm_up()


class handler(demo.Handler):  # noqa: N801 (Vercel looks for this exact name)
    pass
