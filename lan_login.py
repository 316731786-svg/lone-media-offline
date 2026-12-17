import time
from urllib.parse import urlsplit
from lan_browser import allowed, browser, sync_playwright

PATHS = {"/key/pub", "/auth/authcode", "/auth/login", "/captcha", "/captcha/check",
         "/sms/check", "/sms/hcheck", "/sms/hsend", "/sms/send", "/sms/ucheck",
         "/sms/usend", "/v2/vcode/login"}


def authenticate(p):
    end = time.monotonic() + 600
    active = True

    def gate(route):
        req = route.request
        u = urlsplit(req.url)
        if allowed(req.url):
            return route.continue_()
        if not active or time.monotonic() >= end or u.scheme != "https" or u.netloc != "api.zenithspace.net":
            return route.abort()
        if u.path not in PATHS or req.method not in ("GET", "POST", "OPTIONS"):
            return route.abort()
        try:
            response = route.fetch(max_redirects=0, timeout=10000)
            print(u.path, response.status, flush=True)
            if 300 <= response.status < 400:
                return route.abort()
            return route.fulfill(response=response)
        except Exception:
            print("Authentication transport failure", flush=True)
            return route.abort()

    ctx, page = browser(p, True, gate)
    print("READY", flush=True)
    try:
        while not page.is_closed() and time.monotonic() < end:
            if page.get_by_text("个人空间", exact=True).first.is_visible():
                active = False
                print("LAN ONLY", flush=True)
                page.wait_for_timeout(1200)
                break
            page.wait_for_timeout(250)
    finally:
        active = False
        ctx.close()


if __name__ == "__main__":
    try:
        with sync_playwright() as p:
            authenticate(p)
    except Exception:
        print("Window closed or unavailable", flush=True)
