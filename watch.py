"""Job Watch: collects government job posts, saves them for the phone app, and sends phone alerts through ntfy.

Environment:
  NTFY_TOPIC    private topic name. Without it nothing is sent.
  DRY_RUN=1     print only: never send, never save.
  LOCAL_ONLY=1  PC mode: only the sites that block GitHub's servers.
"""
import concurrent.futures, hashlib, html, json, os, re, ssl, time
import urllib.parse, urllib.request
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).parent
PC = os.environ.get("LOCAL_ONLY") == "1"
DRY = os.environ.get("DRY_RUN") == "1"
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
SOURCES = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["sources"]
STATE_FILE = HERE / ("state_pc.json" if PC else "state.json")
OUT_FILE = HERE / "docs" / ("jobs_pc.json" if PC else "jobs.json")
KEEP_DAYS = 45
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")

BLOCK = re.compile(r"you don.t have permission to access|you have been blocked|access denied|unable to access|"
                   r"attention required|verify you are human|just a moment", re.I)
TECH = re.compile(r"\bnadra\b|\bnccia\b|cyber|information security|infosec|forensic|network security|\bsoc\b", re.I)
LAW = re.compile(r"\bfia\b|federal investigation|police|constable|rangers|customs|motorway|\basf\b|airports? security force|"
                 r"coast guard|\banf\b|narcotics|\blevies\b|\bctd\b|counter terrorism|intelligence bureau|prison|\bjail|"
                 r"frontier corps|\bmod\b|ministry of interior", re.I)
NOT_LAW = re.compile(r"school|college|foundation", re.I)          # e.g. "ASF Public School" is a teaching job
SINDH = re.compile(r"karachi|sindh|hyderabad|sukkur|larkana|mirpur ?khas|nawabshah|thatta|sanghar|khairpur|jacobabad|dadu|badin|tharparkar|malir", re.I)
PROVINCES = [
    ("sindh", SINDH),
    ("punjab", re.compile(r"punjab|lahore|rawalpindi|multan|faisalabad|sargodha|gujranwala|sialkot|bahawalpur|sahiwal|jhelum|attock|okara|"
                          r"kasur|sheikhupura|chakwal|khanewal|vehari|muzaffargarh|rahim yar khan|dera ghazi|\bd\.?g\.? khan|mianwali|bhakkar|layyah|kamra|pakpattan|hafizabad|narowal|mandi bahauddin|khushab|toba tek", re.I)),
    ("kpk", re.compile(r"\bkpk?\b|khyber|pakhtunkhwa|peshawar|swabi|abbottabad|mardan|swat|nowshera|kohat|bannu|dera ismail|\bd\.?i\.? khan|haripur|"
                       r"mansehra|charsadda|chitral|malakand|dir\b|buner|karak|lakki|hangu|tank\b|waziristan|bajaur|khyber", re.I)),
    ("balochistan", re.compile(r"balochistan|baluchistan|quetta|gwadar|gawadar|turbat|khuzdar|sibi|zhob|chaman|taftan|gadani|hub\b|lasbela|loralai|panjgur|kech|mastung|nushki|kalat", re.I)),
    ("ajkgb", re.compile(r"\bajk\b|azad|kashmir|muzaffarabad|mirpur(?! ?khas)|kotli|rawalakot|gilgit|baltistan|skardu|hunza|ghizer|diamer", re.I)),
    ("federal", re.compile(r"islamabad|federal|\bict\b|ministry of|government of pakistan", re.I)),
]
EDU = re.compile(r"school|college|universit|teacher|lecturer|professor|educat|faculty|cadet college|\bacademy|instructor|\bnust\b|\bnuml\b|\biba\b|campus", re.I)
HEALTH = re.compile(r"hospital|health|medical|nurs|doctor|\bmo\b|pharmac|\bdhq|\bthq|\brhc|\bbhu|surgeon|clinic|\bnicvd|siut|institute of child|polyclinic|paramedic|\blhv|\blhw|dispensar", re.I)
BANK = re.compile(r"\bbank|\bnbp\b|\bztbl\b|state life|insurance|\bsecp\b|\bfbr\b|revenue|excise|taxation|finance|account|audit", re.I)
OTHER = re.compile(r"punjab|lahore|rawalpindi|multan|faisalabad|sargodha|gujranwala|sialkot|bahawalpur|\bkpk?\b|khyber|"
                   r"peshawar|swabi|abbottabad|mardan|swat|quetta|balochistan|\bajk\b|azad|kashmir|gilgit|baltistan", re.I)
SKIP = re.compile(r"result|admission|scholarship|free course|tender|merit list|roll no|answer key|syllabus|closed\b|internship|postgraduate|saudi", re.I)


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
            t = re.sub(r"\s+", " ", "".join(self._txt)).strip()
            if t: self.out.append((self._href, t))
            self._href = None


def key(s): return hashlib.sha1(s.encode()).hexdigest()[:16]


def fetch(url, verify=True):
    ctx = ssl.create_default_context()
    if not verify:                                  # some .gov.pk sites ship an incomplete certificate chain
        ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    last = None
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*", "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=40, context=ctx) as r:
                return r.read(5_000_000).decode(r.headers.get_content_charset() or "utf-8", "ignore")
        except Exception as e:
            last = e; time.sleep(3 * (i + 1))
    raise last


def fetch_browser(url, wait_ms=6000):
    """Open the page in a real browser and return its visible text and html."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        try:
            pg = b.new_page(user_agent=UA, viewport={"width": 1280, "height": 900})
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(wait_ms)
            return pg.inner_text("body"), pg.content()
        finally:
            b.close()


def read(src):
    """Return (posts, snapshot). posts = [(link, title)]; snapshot = text of a marked page section, or None."""
    if src.get("portal"): return read_portal(src)
    if src.get("browser"):
        text, body = fetch_browser(src["url"])
    else:
        body = fetch(src["url"], src.get("verify_ssl", True)); text = re.sub(r"<[^>]+>", " ", body[:3000])
    if BLOCK.search(text[:600]): raise RuntimeError("the site blocked this check")
    if src.get("start"):
        a = text.find(src["start"])
        if a < 0: raise RuntimeError("the jobs section was not found on the page")
        b = text.find(src["end"], a)
        return [], re.sub(r"\s+", " ", text[a:b if b > 0 else a + 1500]).strip()
    p = Links(); p.feed(body)
    seen, out = set(), []
    for href, t in p.out:
        link = urllib.parse.urljoin(src["url"], href)
        if link in seen: continue
        if src.get("link") and not re.search(src["link"], link): continue
        if src.get("text") and not re.search(src["text"], t, re.I): continue
        if SKIP.search(t) or len(t) < 5: continue
        if src.get("dated") and not recent(t): continue
        seen.add(link); out.append((link, t))
    if src.get("min") and len(out) < src["min"]: raise RuntimeError("no posts could be read, the page may have changed")
    return out, None


MONTHS = "january february march april may june july august september october november december".split()
DATED = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(20\d\d)\b", re.I)


def recent(title):
    """Job sites keep old ads online: keep only titles dated this month or last month."""
    m = DATED.search(title)
    if not m: return False
    n = time.localtime()
    return (n.tm_year * 12 + n.tm_mon - 1) - (int(m[2]) * 12 + MONTHS.index(m[1].lower())) <= 1


def read_portal(src):
    """National Jobs Portal: walk every page of live jobs and add the department to each title."""
    out = {}
    for page in range(1, 31):
        body = fetch(f"{src['url']}?page={page}", False)
        before = len(out)
        for m in re.finditer(r'href="(https://www\.njp\.gov\.pk/jobs/\d+)"', body):
            if m[1] in out: continue
            parts = [html.unescape(re.sub(r"\s+", " ", x)).strip() for x in re.split(r"<[^>]+>", body[body.find(">", m.end()) + 1:m.end() + 3000])]
            parts = [x for x in parts if x and x != ">"]
            if not parts: continue
            title = parts[0].lstrip("> "); dept = ""
            for i, x in enumerate(parts[1:8], 1):
                if x == "by" and i + 1 < len(parts): dept = parts[i + 1]; break
                if x.startswith("by "): dept = x[3:]; break
            out[m[1]] = title + (f", {dept}" if dept else "")
        if len(out) == before: break
    if not out: raise RuntimeError("no posts could be read, the page may have changed")
    return list(out.items()), None


def clean(title, src):
    t = re.sub(r"\s*\b(Latest|Advertisement)\s*$", "", title).strip()
    if src.get("prefix"): t = f"{src['prefix']}: {t}"
    return t[:200]


def make_job(title, link, src, now):
    return {"title": title, "link": link, "source": src["name"], "first_seen": now, **classify(title, src)}


def classify(title, src):
    """cat: law, tech, forces, edu, health, money or gov. region: a province, federal, or all (nationwide / not stated)."""
    cat = src.get("cat") or ("tech" if TECH.search(title) else "law" if LAW.search(title) else "gov")
    if cat in ("law", "forces") and NOT_LAW.search(title): cat = "gov"      # teaching posts at force-run schools
    if cat == "gov":
        cat = "edu" if EDU.search(title) else "health" if HEALTH.search(title) else "money" if BANK.search(title) else "gov"
    region = next((name for name, rx in PROVINCES if rx.search(title)), src.get("region", "all"))
    return {"cat": cat, "region": region}


def wants_alert(j):
    """Phone alerts: law enforcement, NADRA and cyber posts outside other provinces, plus any Karachi/Sindh post."""
    return j["region"] == "sindh" or (j["cat"] in ("law", "tech") and j["region"] in ("all", "federal"))


def notify(title, body, click=None, high=False):
    print("ALERT:", title, "|", body.replace("\n", " / ")[:160])
    if DRY or not TOPIC: return
    h = {"Title": title.encode("ascii", "ignore").decode()[:120] or "Job alert", "Priority": "high" if high else "default", "Tags": "briefcase"}
    if click: h["Click"] = click
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + TOPIC, data=body.encode(), headers=h, method="POST"), timeout=30).read()
    except Exception as e: print("  alert could not be sent:", str(e)[:80])


def push_public(new):
    """One Firebase notification per run for everyone who installed the app (topic "new_jobs")."""
    key = os.environ.get("FCM_SERVICE_ACCOUNT", "").strip()
    if not new: return
    top = sorted(new, key=lambda j: (j["cat"] == "gov", j["region"] == "all"))[0]
    title = f"{len(new)} new government job{'s' if len(new) > 1 else ''}"
    body = top["title"][:110] + (f" and {len(new) - 1} more" if len(new) > 1 else "")
    print("PUBLIC PUSH:", title, "|", body)
    if DRY or not key: return
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        info = json.loads(key)
        cred = service_account.Credentials.from_service_account_info(info, scopes=["https://www.googleapis.com/auth/firebase.messaging"])
        cred.refresh(Request())
        msg = {"message": {"topic": "new_jobs", "notification": {"title": title, "body": body},
                           "android": {"priority": "high", "notification": {"channel_id": "new_jobs", "click_action": "OPEN_JOBS"}},
                           "data": {"count": str(len(new))}}}
        req = urllib.request.Request(f"https://fcm.googleapis.com/v1/projects/{info['project_id']}/messages:send",
                                     data=json.dumps(msg).encode(), method="POST",
                                     headers={"Authorization": "Bearer " + cred.token, "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    except Exception as e: print("  public push failed:", str(e)[:120])


def main():
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    if state.get("v") != 3: state = {"v": 3, "jobs": {}, "seen": {}, "titles": {}, "fails": {}, "init": [], "snap": {}}
    now = time.strftime("%Y-%m-%d %H:%M")
    jobs, status, fresh, report, public = state["jobs"], {}, [], [], []
    active = [s for s in SOURCES if bool(s.get("local_only")) == PC]

    def attempt(s):
        try: return read(s)
        except Exception as e: return e
    with concurrent.futures.ThreadPoolExecutor(1 if PC else 4) as ex:
        results = list(ex.map(attempt, active))

    for src, res in zip(active, results):
        name = src["name"]
        if isinstance(res, Exception):
            n = state["fails"][name] = state["fails"].get(name, 0) + 1
            status[name] = {"state": "fail", "note": str(res)[:80]}
            report.append(f"FAIL {name}: {str(res)[:80]}")
            if n == 4: notify("Job Watch: source not working", f"{name} could not be read 4 times in a row ({str(res)[:80]}).")
            continue
        state["fails"][name] = 0
        posts, snap = res
        first = name not in state["init"]
        if first: state["init"].append(name)
        if snap is not None:
            empty = any(e in snap.lower() for e in src["empty"]) and len(snap) < 400
            prefix = "snap:" + name
            if empty:
                for k in [k for k, j in jobs.items() if j["source"] == name]: del jobs[k]
            elif state["snap"].get(name) != key(snap):
                for k in [k for k, j in jobs.items() if j["source"] == name]: del jobs[k]
                j = make_job(f"{src['prefix']}: openings listed. {snap[len(src['start']):][:90].strip()}", src["url"], src, now)
                jobs[key(prefix + snap)] = j
                fresh.append(j)                      # an open listing on these sites is always worth an alert
            state["snap"][name] = "empty" if empty else key(snap)
            status[name] = {"state": "ok", "note": "No jobs open right now" if empty else "Openings listed"}
            report.append(f"ok   {name}: {'no jobs open' if empty else 'openings listed'}")
            continue
        listed, new = set(), 0
        for link, text in posts:
            k = key(link); listed.add(k)
            title = clean(text, src); tk = key(re.sub(r"\W+", "", title.lower()))
            if k in state["seen"] or tk in state["titles"]:
                state["seen"].setdefault(k, now); continue
            state["seen"][k] = now; state["titles"][tk] = now
            jobs[k] = make_job(title, link, src, now); new += 1
            if not first:
                public.append(jobs[k])
                if wants_alert(jobs[k]): fresh.append(jobs[k])
        if src.get("live"):                          # drop posts the official site no longer lists
            for k in [k for k, j in jobs.items() if j["source"] == name and k not in listed]: del jobs[k]
        status[name] = {"state": "ok", "note": f"{len(posts)} posts listed"}
        report.append(f"ok   {name}: {len(posts)} listed, {new} new" + (" (first run, no alerts)" if first else ""))

    print("\n".join(report))
    for j in fresh[:12]:
        place = "Karachi / Sindh: " if j["region"] == "sindh" else ""
        notify(place + j["title"][:80], f"{j['title']}\n{j['source']}", j["link"], high=j["cat"] != "gov")
    if len(fresh) > 12: notify("More new jobs", f"{len(fresh) - 12} more new posts. Open the Job Watch app to see them.")

    push_public(public)

    cutoff = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - KEEP_DAYS * 86400))
    live = {s["name"] for s in active if s.get("live") or s.get("start")}
    names = {s["name"] for s in active}
    state["jobs"] = {k: j for k, j in jobs.items() if j["source"] in names and (j["source"] in live or j["first_seen"] > cutoff)}
    by_name = {s["name"]: s for s in active}
    for j in state["jobs"].values():                  # keep older entries in step with the current sorting rules
        j.update(classify(j["title"], by_name[j["source"]]))
    if not DRY:
        OUT_FILE.parent.mkdir(exist_ok=True)
        out = sorted(state["jobs"].values(), key=lambda j: j["first_seen"], reverse=True)
        OUT_FILE.write_text(json.dumps({"updated": now, "sources": status, "jobs": out}, indent=1, ensure_ascii=False), encoding="utf-8")
        STATE_FILE.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"done: {len(state['jobs'])} posts in the app, {len(fresh)} alerts")


if __name__ == "__main__":
    main()
