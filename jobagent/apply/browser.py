"""Starts the browser used for filling forms. Prefers the user's installed Microsoft Edge, then Google Chrome, then a
Playwright-managed Chromium. This is what lets an installed copy work without downloading a browser."""


def launch_browser(p, headless: bool, slow_mo: int = 0):
    last = None
    for kw in ({"channel": "msedge"}, {"channel": "chrome"}, {}):
        try:
            return p.chromium.launch(headless=headless, slow_mo=slow_mo, **kw)
        except Exception as e:   # try the next browser
            last = e
    raise RuntimeError("No supported browser found. Please install Microsoft Edge or Google Chrome. "
                       f"({str(last)[:120]})")
