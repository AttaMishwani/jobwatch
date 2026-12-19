"""Job watcher: checks the pages in sources.json, finds new job posts, sends a phone alert through ntfy.

Environment:
  NTFY_TOPIC  private topic name (secret). Without it the script only prints (dry run).
  DRY_RUN=1   print only, never send, never save state.
"""
import json, os, re, ssl, sys, time, html, hashlib
import urllib.request, urllib.error, urllib.parse
from html.parser import HTMLParser
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).parent
CFG = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
STATE_FILE = HERE / "state.json"
DRY = os.environ.get("DRY_RUN") == "1"
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
KEYS = [re.compile(r"\b" + re.escape(k) + (r"\b" if len(k) <= 4 else ""), re.I) for k in CFG["keywords"]]
JOBW = re.compile("|".join(CFG["job_words"]), re.I)
LOCAL = re.compile(r"karachi|sindh|hyderabad|nationwide|all pakistan|islamabad|federal", re.I)
OTHER_CITY = re.compile(r"peshawar|lahore|quetta|multan|faisalabad|rawalpindi|gilgit|azad|kashmir|punjab|balochistan|khyber|kpk", re.I)
BLOCK = re.compile(r"you don.t have permission to access|you have been blocked|access denied|unable to access|attention required|verify you are human", re.I)
ON_GH = os.environ.get("GITHUB_ACTIONS") == "true"


class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.out = []; self._href = None; self._txt = []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href"); self._txt = []
    def handle_data(self, d):
        if self._href is not None: self._txt.append(d)
    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            t = re.sub(r"\s+", " ", html.unescape("".join(self._txt))).strip()
            if t: self.out.append((self._href, t))
            self._href = None


def fetch(url, verify=True):
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    last = None
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xml,*/*",
                                                       "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
                raw = r.read(3_000_000)
                enc = r.headers.get_content_charset() or "utf-8"
                return raw.decode(enc, "ignore")
        except Exception as e:
            last = e; time.sleep(3 * (i + 1))
    raise last


_pw = {}
def fetch_browser(url, wait_ms=5000):
    """Open the page in a real Chromium (for sites that refuse plain requests) and return the visible text and html."""
    from playwright.sync_api import sync_playwright
    if "p" not in _pw:
        _pw["p"] = sync_playwright().start()
        try: _pw["b"] = _pw["p"].chromium.launch()
        except Exception: _pw["b"] = _pw["p"].chromium.launch(channel="chrome")   # fallback: installed Chrome
    pg = _pw["b"].new_page(user_agent=UA, viewport={"width": 1280, "height": 900})
    try:
        pg.goto(url, wait_until="domcontentloaded", timeout=45000)
        pg.wait_for_timeout(wait_ms)
        return pg.inner_text("body"), pg.content()
    finally:
        pg.close()


def snapshot_text(src):
    """Text of the part of the page between two markers, from a plain or browser fetch."""
    if src.get("browser"):
        text, _ = fetch_browser(src["url"], src.get("wait_ms", 5000))
    else:
        body = fetch(src["url"], src.get("verify_ssl", True))
        p = Links(); p.feed(body)
        text = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", "\n", body, flags=re.S)
        text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    if BLOCK.search(text[:600]): raise RuntimeError("the site blocked this check")
    a = text.find(src["start"]) if src.get("start") else 0
    a = 0 if a < 0 else a
    b = text.find(src["end"], a + len(src.get("start", ""))) if src.get("end") else -1
    return (text[a:b] if b > 0 else text[a:a + 1500]).strip()


def items_from(src, body):
    if src.get("rss"):
        out = []
        root = ET.fromstring(body)
        for it in root.iter("item"):
            title = html.unescape((it.findtext("title") or "").strip())
            link = (it.findtext("link") or "").strip()
            if title and link: out.append((link, title))
        return out
    p = Links(); p.feed(body)
    seen, out = set(), []
    for href, text in p.out:
        if href.startswith(("#", "javascript:", "mailto:", "tel:")): continue
        full = urllib.parse.urljoin(src["url"], href)
        if full in seen: continue
        seen.add(full); out.append((full, text))
    return out


def relevant(src, text):
    if not JOBW.search(text): return False                      # must look like a job post
    if src.get("official"): return len(text) > 8                # official sites: any job-looking link
    return any(k.search(text) for k in KEYS)                   # news and job sites: also needs an agency/cyber word


def priority(text):
    if OTHER_CITY.search(text) and not LOCAL.search(text): return False   # clearly another province
    return True


def notify(title, body, click=None, high=False):
    print("ALERT:", title, "|", body.replace("\n", " / ")[:160])
    if DRY or not TOPIC: return
    h = {"Title": title.encode("ascii", "ignore").decode()[:120] or "Job alert", "Priority": "high" if high else "default",
         "Tags": "briefcase"}
    if click: h["Click"] = click
    req = urllib.request.Request("https://ntfy.sh/" + TOPIC, data=body.encode("utf-8"), headers=h, method="POST")
    urllib.request.urlopen(req, timeout=30).read()


def main():
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {"seen": {}, "fails": {}, "init": []}
    now = time.strftime("%Y-%m-%d %H:%M")
    new_total, report = [], []
    for src in CFG["sources"]:
        name = src["name"]
        if src.get("local_only") and ON_GH:
            report.append(f"skip {name}: blocks GitHub servers, check it from your own PC"); continue
        try:
            if src.get("snapshot"):
                snap = snapshot_text(src)
                low = snap.lower()
                is_empty = any(e in low for e in src.get("empty", [])) and len(snap) < 400
                digest = hashlib.sha1(snap.encode()).hexdigest()[:16]
                prev = state.setdefault("snap", {}).get(name)
                if prev and prev.get("v") != 2: prev = None
                state["snap"][name] = {"digest": digest, "empty": is_empty, "v": 2}
                state["fails"][name] = 0
                if prev is None:
                    report.append(f"ok   {name}: first run, " + ("no jobs open" if is_empty else "page has content, saved quietly") + " | text: " + " ".join(snap.split())[:140])
                elif prev["digest"] != digest and not is_empty:
                    first_line = " ".join(snap.split("\n")[1:4])[:160]
                    new_total.append((name, src["url"], f"{name}: new job listing - {first_line}"))
                    report.append(f"ok   {name}: CHANGED")
                else:
                    report.append(f"ok   {name}: no change" + (" (no jobs open)" if is_empty else ""))
                continue
            if src.get("browser"):
                btxt, body = fetch_browser(src["url"], src.get("wait_ms", 5000))
                if BLOCK.search(btxt[:600]): raise RuntimeError("the site blocked this check")
            else:
                body = fetch(src["url"], src.get("verify_ssl", True))
            found = [(l, t) for l, t in items_from(src, body) if relevant(src, t)]
            state["fails"][name] = 0
        except Exception as e:
            f = state["fails"].get(name, 0) + 1; state["fails"][name] = f
            report.append(f"FAIL {name}: {str(e)[:60]}")
            if f == 4: notify("Job watch: source not working", f"{name} could not be read 4 times in a row ({str(e)[:80]}). It may block automated checks.")
            continue
        first_time = name not in state["init"]
        fresh = []
        for l, t in found:
            key = hashlib.sha1(l.encode()).hexdigest()[:16]
            if key in state["seen"]: continue
            state["seen"][key] = now
            if not first_time and priority(t): fresh.append((l, t))
        if first_time: state["init"].append(name)
        report.append(f"ok   {name}: {len(found)} matching, {len(fresh)} new" + (" (first run, saved quietly)" if first_time else ""))
        for l, t in fresh: new_total.append((name, l, t))
    print("\n".join(report))
    for name, l, t in new_total[:15]:
        loc = "KARACHI/SINDH - " if re.search(r"karachi|sindh", t, re.I) else ""
        notify(f"{loc}New job: {t[:70]}", f"{t}\nSource: {name}", click=l, high=bool(loc))
    if len(new_total) > 15:
        notify("More new jobs", f"{len(new_total) - 15} more new posts were found. Open the repository's latest run to see them.")
    if not DRY:
        state["last_run"] = now
        STATE_FILE.write_text(json.dumps(state, indent=1), encoding="utf-8")
    print(f"done, {len(new_total)} new")


if __name__ == "__main__":
    main()
