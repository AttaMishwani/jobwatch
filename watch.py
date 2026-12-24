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
from details import read_details, EDU_LEVELS, levels, official_image

HERE = Path(__file__).parent
PC = os.environ.get("LOCAL_ONLY") == "1"
DRY = os.environ.get("DRY_RUN") == "1"
TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
SOURCES = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["sources"]
STATE_FILE = HERE / ("state_pc.json" if PC else "state.json")
OUT_FILE = HERE / "docs" / ("jobs_pc.json" if PC else "jobs.json")
KEEP_DAYS = 30          # adverts with no known last date leave the app after this many days
DETAIL_LIMIT = int(os.environ.get("DETAIL_LIMIT", 80))      # advert pages read per run (new ones first)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")

BLOCK = re.compile(r"you don.t have permission to access|you have been blocked|access denied|unable to access|"
                   r"attention required|verify you are human|just a moment", re.I)
TECH = re.compile(r"\bnadra\b|\bnccia\b|cyber|information security|infosec|forensic|network security|\bsoc\b", re.I)
LAW = re.compile(r"\bfia\b|federal investigation|police|constable|rangers|customs|motorway|\basf\b|airports? security force|"
                 r"coast guard|\banf\b|narcotics|\blevies\b|\bctd\b|counter terrorism|intelligence bureau|prison|\bjail|"
                 r"frontier corps|\bmod\b|ministry of interior", re.I)
NOT_LAW = re.compile(r"school|college|foundation", re.I)          # e.g. "ASF Public School" is a teaching job
SINDH = re.compile(r"karachi|sindh|hyderabad|sukkur|larkana|mirpur ?khas|nawabshah|benazirabad|thatta|sanghar|khairpur|jacobabad|dadu|badin|tharparkar|\bthar\b|malir|"
                   r"shikarpur|ghotki|kashmore|kandhkot|jamshoro|matiari|tando|umerkot|naushahro|qambar|shahdadkot|sujawal|gambat|rohri|mithi|sehwan|korangi", re.I)
PROVINCES = [
    ("sindh", SINDH),
    ("punjab", re.compile(r"punjab|lahore|rawalpindi|multan|faisalabad|sargodha|gujranwala|sialkot|bahawalpur|sahiwal|jhelum|attock|okara|"
                          r"kasur|sheikhupura|chakwal|khanewal|vehari|muzaffargarh|rahim yar khan|dera ghazi|\bd\.?g\.? khan|mianwali|bhakkar|layyah|kamra|pakpattan|hafizabad|narowal|mandi bahauddin|khushab|toba tek", re.I)),
    ("kpk", re.compile(r"\bkpk?\b|khyber|pakhtunkhwa|peshawar|swabi|abbottabad|mardan|swat|nowshera|kohat|bannu|dera ismail|\bd\.?i\.? khan|haripur|"
                       r"mansehra|charsadda|chitral|malakand|\bdir\b|\bbuner|\bkarak\b|lakki|hangu|\btank\b|waziristan|bajaur|battagram|shangla|kurram|orakzai|mohmand", re.I)),
    ("balochistan", re.compile(r"balochistan|baluchistan|quetta|gwadar|gawadar|turbat|khuzdar|\bsibi\b|\bzhob\b|chaman|taftan|gadani|\bhub\b|lasbela|loralai|panjgur|\bkech\b|mastung|nushki|\bkalat\b|jaffarabad|nasirabad|dera bugti|kohlu|pishin|killa", re.I)),
    ("ajkgb", re.compile(r"\bajk\b|azad|kashmir|muzaffarabad|mirpur(?! ?khas)|kotli|rawalakot|gilgit|baltistan|skardu|hunza|ghizer|diamer", re.I)),
    ("federal", re.compile(r"islamabad|federal|\bict\b|ministry of|government of pakistan|\bfpsc\b|\bnjp\b", re.I)),
]
EDU = re.compile(r"school|college|universit|teacher|lecturer|professor|educat|faculty|cadet college|\bacademy|instructor|\bnust\b|\bnuml\b|\biba\b|campus", re.I)
HEALTH = re.compile(r"hospital|health|medical|nurs|doctor|\bmo\b|pharmac|\bdhq|\bthq|\brhc|\bbhu|surgeon|clinic|\bnicvd|siut|institute of child|polyclinic|paramedic|\blhv|\blhw|dispensar", re.I)
ENG = re.compile(r"engineer|works division|\bwapda\b|irrigation|\bphed\b|public health engineering|drainage|highway|\bnha\b|building division|electric|\bpaec\b|\bsuparco\b|\bpower\b|\bgas\b|\bsngpl|\bssgc|\bmepco|\blesco|\biesco|\bfesco|\bhesco|\bpesco|\bkesc|k-electric|railway", re.I)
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
    """Return (posts, snapshot). posts = [(link, title, facts)]; snapshot = text of a marked page section, or None."""
    if src.get("portal"): return read_portal(src)
    if src.get("ppsc"): return read_ppsc(src)
    if src.get("punjab"): return read_punjab(src)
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
    pairs = p.out
    if src.get("rows"):                              # tables where the title cell and the download link are apart
        pairs = [(h, html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t))).strip())
                 for t, h in re.findall(r'<tr>\s*<td>(.*?)</td>\s*<td>\s*<a[^>]+href="([^"]+)"', body, re.S | re.I)]
    seen, out = set(), []
    for href, t in pairs:
        link = urllib.parse.urljoin(src["url"], href)
        if src.get("key_title"):                     # adverts without their own address: tell them apart by title
            link = src["url"] + "#" + re.sub(r"\W+", "-", t.lower()).strip("-")[:80]
        if link in seen: continue
        if src.get("link") and not re.search(src["link"], link): continue
        if src.get("text") and not re.search(src["text"], t, re.I): continue
        if SKIP.search(t) or len(t) < 5: continue
        if src.get("dated") and not recent(t): continue
        seen.add(link); out.append((link, t, {}))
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
    return [(k, v, {}) for k, v in out.items()], None


def ddmmyyyy(s):
    m = re.match(r"(\d\d)-(\d\d)-(20\d\d)", s or "")
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def read_ppsc(src):
    """Punjab Public Service Commission: one table row per post, with the closing date."""
    from details import flat
    t = flat(fetch(src["url"], False))
    row = re.compile(r"\|\s*([A-Z][^|]{2,160}?)\s*\|\s*\d+\s*\|\s*([^|]{3,160}?)\s*\|\s*(\d\d-\d\d-20\d\d)\s*\|\s*(\d\d-\d\d-20\d\d)\s*\|\s*\d+\s*\|\s*(\d+/20\d\d)\s*\|\s*(\w+)\s*(?=\|)")
    out = []
    for m in row.finditer(t):
        post, dept, start, end, adv, case = (x.strip() for x in m.groups())
        title = f"{post.title()}, {dept.title()} (PPSC Advt {adv})"
        facts = {"posted": ddmmyyyy(start), "deadline": ddmmyyyy(end), "dept": dept.title(), "posts": post.title(),
                 "official": src["url"], "place": "Punjab", "detailed": True}
        out.append((src["url"] + "#" + case, title, facts))
    if not out and "no record" not in t.lower(): raise RuntimeError("no posts could be read, the page may have changed")
    return out, None


def read_punjab(src):
    """Punjab Jobs Portal: the home page shows the newest posts; each has its own page."""
    body = fetch(src["url"], False)
    out = []
    for link in dict.fromkeys(re.findall(r'https://jobs\.punjab\.gov\.pk/new_recruit/job_detail/[a-z0-9-]+', body)):
        try: page = fetch(link, False)
        except Exception: continue
        from details import flat
        t = flat(page)
        m = re.search(r"\|\s*([^|]{3,120}?)\s*\|\s*([^|]{3,120}?)\s*\|\s*(?:-->\s*\|\s*)?Job Details", t)
        title = f"{m[1].strip()}, {m[2].replace(', PAKISTAN', '').strip()}" if m else link.rsplit("/", 1)[1].replace("-", " ").title()
        out.append((link, title, {}))
    if not out: raise RuntimeError("no posts could be read, the page may have changed")
    return out, None


def clean(title, src):
    t = re.sub(r"\s*\b(Latest|Advertisement)\s*$", "", title).strip()
    if src.get("prefix"): t = f"{src['prefix']}: {t}"
    return t[:200]


def make_job(title, link, src, now, facts=None):
    j = {"title": title, "link": link, "source": src["name"], "first_seen": now, "official_src": bool(src.get("official"))}
    j.update(facts or {})
    j.update(classify(title, src, j))
    return j


def classify(title, src, j=None):
    """cat: law, tech, forces, edu, health, money or gov. region: a province, federal, or all (nationwide / not stated)."""
    cat = src.get("cat") or ("tech" if TECH.search(title) else "law" if LAW.search(title) else "gov")
    if cat in ("law", "forces") and NOT_LAW.search(title): cat = "gov"      # teaching posts at force-run schools
    if cat == "gov":
        cat = ("health" if HEALTH.search(title) else "edu" if EDU.search(title) else "money" if BANK.search(title)
               else "eng" if ENG.search(title) else "gov")
    j = j or {}
    extra = " ".join(str(j.get(k, "")) for k in ("place", "dept"))
    if cat == "gov" and extra.strip():
        cat = ("health" if HEALTH.search(extra) else "edu" if EDU.search(extra) else "money" if BANK.search(extra)
               else "eng" if ENG.search(extra) else "law" if LAW.search(extra) else "gov")
    region = (next((name for name, rx in PROVINCES if rx.search(title)), None)
              or next((name for name, rx in PROVINCES if rx.search(extra)), None) or src.get("region", "all"))
    edu = j.get("edu") or levels(title + " " + str(j.get("posts", "")))
    return {"cat": cat, "region": region, "edu": edu}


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


def fcm_send(cred, project, msg):
    req = urllib.request.Request(f"https://fcm.googleapis.com/v1/projects/{project}/messages:send",
                                 data=json.dumps({"message": msg}).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + cred.token, "Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


def push_public(new):
    """App alerts. Each phone subscribes to its province (p_sindh ... or p_any) and fields (c_law ... or c_any),
    so one message per province and field reaches only the people who asked for it."""
    key = os.environ.get("FCM_SERVICE_ACCOUNT", "").strip()
    if not new: return
    groups = {}
    for j in new: groups.setdefault((j["region"], j["cat"]), []).append(j)
    msgs = []
    for (region, cat), js in sorted(groups.items(), key=lambda g: -len(g[1]))[:20]:
        where = "" if region in ("all", "federal") else f"{PLACE_NAMES[region]}: "
        title = f"{where}{len(js)} new {FIELD_NAMES[cat]} job{'s' if len(js) > 1 else ''}"
        body = js[0]["title"][:110] + (f" and {len(js) - 1} more" if len(js) > 1 else "")
        c = f"('c_{cat}' in topics || 'c_any' in topics)"
        cond = c if region in ("all", "federal") else f"('p_{region}' in topics || 'p_any' in topics) && {c}"
        msgs.append({"condition": cond, "notification": {"title": title, "body": body},
                     "android": {"priority": "high", "notification": {"channel_id": "new_jobs", "click_action": "OPEN_JOBS"}},
                     "data": {"count": str(len(js)), "region": region, "cat": cat}})
        print("APP ALERT:", cond, "|", title, "|", body)
    if DRY or not key: return
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        info = json.loads(key)
        cred = service_account.Credentials.from_service_account_info(info, scopes=["https://www.googleapis.com/auth/firebase.messaging"])
        cred.refresh(Request())
        for m in msgs: fcm_send(cred, info["project_id"], m)
    except Exception as e: print("  app alert failed:", str(e)[:160])


PLACE_NAMES = {"sindh": "Sindh", "punjab": "Punjab", "kpk": "KPK", "balochistan": "Balochistan", "ajkgb": "AJK & GB", "federal": "Federal", "all": "Pakistan"}
FIELD_NAMES = {"law": "police & law", "tech": "NADRA & IT", "forces": "armed forces", "edu": "education", "health": "health",
               "money": "bank & finance", "eng": "engineering", "gov": "government"}


def add_details(jobs):
    """Open the advert page of jobs not read yet and add last date, posts, education and the advert picture."""
    todo = sorted((k for k, j in jobs.items() if not j.get("detailed") and j.get("tries", 0) < 3),
                  key=lambda k: jobs[k]["first_seen"], reverse=True)[:DETAIL_LIMIT]
    def one(k):
        try: return k, read_details(jobs[k]["link"], fetch)
        except Exception as e: return k, e
    ok = 0
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        for k, d in ex.map(one, todo):
            j = jobs[k]
            if isinstance(d, Exception): j["tries"] = j.get("tries", 0) + 1; continue
            j.update(d); j["detailed"] = True; j.pop("tries", None); ok += 1
    print(f"details: {ok} of {len(todo)} advert pages read")


def still_open(j, today, cutoff):
    if j.get("deadline"): return j["deadline"] >= today
    return (j.get("posted") or j["first_seen"][:10]) >= cutoff


def pc_jobs_to_alert(state, today):
    """The PC check reads sites that block GitHub (NADRA, NCCIA, Sindh Police, PPSC ...) but has no Firebase key.
    It publishes docs/jobs_pc.json; this GitHub run sends the app alerts for jobs in it that were not alerted yet.
    The first time, it only records what is already there, so nobody gets alerts for old jobs."""
    f = HERE / "docs" / "jobs_pc.json"
    try: pc = json.loads(f.read_text(encoding="utf-8")).get("jobs", [])
    except Exception: return []
    first = "pc_alerted" not in state
    done = state.setdefault("pc_alerted", {})
    out = []
    for j in pc:
        k = j.get("id") or key(j["link"])
        if k in done: continue
        done[k] = today
        if first or k in state["jobs"]: continue           # old, or already alerted as a GitHub job
        if j.get("deadline") and j["deadline"] < today: continue
        out.append(j)
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - 90 * 86400))
    for k in [k for k, d in done.items() if d < cutoff]: del done[k]
    print(f"PC list: {len(pc)} jobs, {len(out)} new for app alerts" + (" (first run, recorded only)" if first else ""))
    return out


def send_test_alert():
    """TEST_ALERT=1: send one message to test builds of the app only (topic debug_test), then stop."""
    key = os.environ.get("FCM_SERVICE_ACCOUNT", "").strip()
    if not key: print("TEST ALERT: no FCM_SERVICE_ACCOUNT secret, nothing sent"); return
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    info = json.loads(key)
    cred = service_account.Credentials.from_service_account_info(info, scopes=["https://www.googleapis.com/auth/firebase.messaging"])
    cred.refresh(Request())
    fcm_send(cred, info["project_id"], {"topic": "debug_test",
             "notification": {"title": "Sarkari Naukri test alert", "body": "Alerts work. Tap to open the app."},
             "android": {"priority": "high", "notification": {"channel_id": "new_jobs", "click_action": "OPEN_JOBS"}}})
    print("TEST ALERT: sent to test builds")


def main():
    if os.environ.get("TEST_ALERT") == "1": return send_test_alert()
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
        for link, text, facts in posts:
            k = key(link); listed.add(k)
            title = clean(text, src); tk = key(re.sub(r"\W+", "", title.lower()))
            if k in state["seen"] or tk in state["titles"]:
                state["seen"].setdefault(k, now)
                if facts and k in jobs: jobs[k].update(facts)       # keep closing dates current
                continue
            state["seen"][k] = now; state["titles"][tk] = now
            jobs[k] = make_job(title, link, src, now, facts); new += 1
            if not first:
                public.append(jobs[k])
                if wants_alert(jobs[k]): fresh.append(jobs[k])
        if src.get("live"):                          # drop posts the official site no longer lists
            for k in [k for k, j in jobs.items() if j["source"] == name and k not in listed]: del jobs[k]
        status[name] = {"state": "ok", "note": f"{len(posts)} posts listed"}
        report.append(f"ok   {name}: {len(posts)} listed, {new} new" + (" (first run, no alerts)" if first else ""))

    add_details(jobs)
    today = time.strftime("%Y-%m-%d")
    cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - KEEP_DAYS * 86400))
    live = {s["name"] for s in active if s.get("live") or s.get("start")}
    names = {s["name"] for s in active}
    state["jobs"] = {k: j for k, j in jobs.items() if j["source"] in names and
                     (still_open(j, today, cutoff) if not (j["source"] in live and not j.get("deadline")) else True)}
    by_name = {s["name"]: s for s in active}
    for k, j in state["jobs"].items():                # keep older entries in step with the current sorting rules
        j.update(classify(j["title"], by_name[j["source"]], j)); j["id"] = k
        j["official"] = j.get("official") or (j["link"] if re.search(r"\.(gov|gob|gop)\.pk/", j["link"]) else None)
        if not official_image(j.get("image")): j.pop("image", None)      # only government-hosted advert pictures
        if not j["official"]: j.pop("official")
    print("\n".join(report))
    fresh = [j for j in fresh if j.get("id") in state["jobs"] or j["source"] in {x["name"] for x in active if x.get("start")}]
    public = [j for j in public if j.get("id") in state["jobs"]]
    for j in fresh[:12]:
        place = "Karachi / Sindh: " if j["region"] == "sindh" else ""
        notify(place + j["title"][:80], f"{j['title']}\n{j['source']}", j["link"], high=j["cat"] != "gov")
    if len(fresh) > 12: notify("More new jobs", f"{len(fresh) - 12} more new posts. Open the Job Watch app to see them.")

    if not PC: public += pc_jobs_to_alert(state, today)
    push_public(public)
    print("app alerts sent for", len(public), "new posts")

    if not DRY:
        OUT_FILE.parent.mkdir(exist_ok=True)
        out = sorted(state["jobs"].values(), key=lambda j: j["first_seen"], reverse=True)
        OUT_FILE.write_text(json.dumps({"updated": now, "sources": status, "jobs": out}, indent=1, ensure_ascii=False), encoding="utf-8")
        STATE_FILE.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"done: {len(state['jobs'])} posts in the app, {len(fresh)} alerts")


if __name__ == "__main__":
    main()
