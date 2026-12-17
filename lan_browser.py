import ipaddress
import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

def origin():
    addr = ipaddress.IPv4Address(os.environ["LONE_NAS_IP"])
    if not any(addr in ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
        raise ValueError()
    return f"http://{addr}:5055"


def allowed(url):
    u = urlsplit(url)
    return u.scheme in ("http", "ws") and u.netloc == origin()[7:]


def browser(p, interactive=False, gate=None):
    host = origin()[7:].split(":")[0]
    profile = Path(os.environ["LOCALAPPDATA"]) / "LoneMediaLAN" / (host + "-lan")
    ctx = p.chromium.launch_persistent_context(
        str(profile), executable_path=os.getenv("LONE_CHROME"), headless=not interactive, service_workers="block", accept_downloads=False,
        args=["--disable-background-networking", "--disable-sync", "--disable-quic",
              "--disable-component-update", "--disable-extensions", "--no-first-run",
              "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
              "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE " + host, "--proxy-server=http://127.0.0.1:1",
              "--proxy-bypass-list=<-loopback>;" + host + ":5055"])
    ctx.route("**/*", gate or (lambda route: route.continue_() if allowed(route.request.url) else route.abort()))
    ctx.route_web_socket("**/*", lambda ws: ws.connect_to_server() if allowed(ws.url) else ws.close())
    page = ctx.pages[0]
    page.set_default_timeout(6000)
    page.goto(origin() + "/home/", wait_until="domcontentloaded", timeout=30000)
    return ctx, page


if __name__ == "__main__":
    with sync_playwright() as p:
        ctx, page = browser(p, True)
        try:
            page.wait_for_event("close", timeout=900000)
        finally:
            ctx.close()
