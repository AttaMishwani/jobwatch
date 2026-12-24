"""Reads one advert page and pulls out the facts a job seeker needs.

Each site is different, so each has its own small reader. Every reader returns a dict with any of:
  deadline  last date to apply, YYYY-MM-DD
  posted    date of the advert, YYYY-MM-DD
  posts     the positions named in the advert, as a short text
  seats     number of vacancies
  bps       pay scale, for example "BPS-15" or "BPS-04 to 07"
  edu       education levels asked for, from EDU_LEVELS
  age       age limit as text, for example "18 to 33 years"
  place     city or district
  dept      the department or organisation
  paper     newspaper the advert appeared in
  image     address of the advert picture
  official  an official government link found on the page
  about     a short plain description
"""
import html, re, time, urllib.parse

MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
EDU_LEVELS = ["primary", "middle", "matric", "inter", "bachelor", "master", "phd"]
EDU_RX = [
    ("primary", r"\bprimary\b|\bliterate\b"),
    ("middle", r"\bmiddle\b|\bgrade ?8\b"),
    ("matric", r"\bmatric|\bssc\b|secondary school certificate"),
    ("inter", r"\binter(mediate)?\b|\bf\.? ?sc\b|\bf\.? ?a\.?\b|\bi\.? ?com\b|\bics\b|\bhssc\b|\bdae\b|diploma"),
    ("bachelor", r"\bbachelor|\bgraduat|\bb\.? ?a\b|\bb\.? ?sc\b|\bbs\b|\bb\.? ?com\b|\bbba\b|\bmbbs\b|\bbds\b|\bb\.? ?e\b|\bllb\b|\bbs ?cs\b|14 years|16 years|degree"),
    ("master", r"\bmaster|\bm\.? ?a\b|\bm\.? ?sc\b|\bmba\b|\bm\.? ?phil\b|\bms\b|\bm\.? ?com\b|\bllm\b|\bfcps\b|18 years"),
    ("phd", r"\bph\.? ?d\b|doctorate"),
]


def flat(body):
    """Page text with tags turned into " | " separators, so labels and values stay apart."""
    b = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", body, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " | ", b))
    t = re.sub(r"[ \t\r\n\xa0]+", " ", t)
    return re.sub(r"(\|\s*)+", "| ", t)


def date(s):
    """'08 January, 2027', '06 Jan 2027', '10-01-2027', '2027-01-10' or '20-December-2026' to 2027-01-10."""
    if not s: return None
    s = s.strip()
    m = re.search(r"(\d{1,2})[\s\-/.,]*([A-Za-z]{3,9})[\s\-/.,]*(20\d\d)", s)
    if m and m[2][:3].lower() in MONTHS: d, mo, y = int(m[1]), MONTHS[m[2][:3].lower()], int(m[3])
    else:
        m = re.search(r"([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(20\d\d)", s)
        if m and m[1][:3].lower() in MONTHS: d, mo, y = int(m[2]), MONTHS[m[1][:3].lower()], int(m[3])
        else:
            m = re.search(r"(20\d\d)-(\d{1,2})-(\d{1,2})", s)
            if m: y, mo, d = int(m[1]), int(m[2]), int(m[3])
            else:
                m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](20\d\d)", s)
                if not m: return None
                d, mo, y = int(m[1]), int(m[2]), int(m[3])
    if not (1 <= mo <= 12 and 1 <= d <= 31): return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


def field(t, label, n=160):
    """Text right after a label such as 'Last Date to Apply |'."""
    m = re.search(re.escape(label) + r"\s*:?\s*\|?\s*([^|]{1,%d})" % n, t, re.I)
    return m[1].strip(" :|,.") if m else None


def levels(text):
    found = [lv for lv, rx in EDU_RX if re.search(rx, text, re.I)]
    return found


def bps_of(text):
    nums = sorted({int(x) for x in re.findall(r"\b(?:BPS|BS|B|Grade|Scale)\s*[-#:.]?\s*(\d{1,2})\b", text, re.I) if 1 <= int(x) <= 22})
    if not nums: return None
    return f"BPS-{nums[0]:02d}" if len(nums) == 1 else f"BPS-{nums[0]:02d} to {nums[-1]:02d}"


def gov_link(body, page):
    host = urllib.parse.urlparse(page).netloc
    for u in re.findall(r'https?://[^"\'\s<>]+', body):
        h = urllib.parse.urlparse(u).netloc.lower()
        if h != host and re.search(r"\.(gov|gob|gop)\.pk$", h) and not re.search(r"\.(svg|png|jpg|gif|css|js)$", u, re.I):
            return u.rstrip(").,")
    return None


def short(s, n=320):
    s = re.sub(r"\s*\|\s*", " ", s or "").strip()
    return (s[:n].rsplit(" ", 1)[0] + "...") if len(s) > n else s


def njp(body, url):
    t = flat(body)
    d = {"official": url}
    m = re.search(r"\bBPS-?\s*(\d{1,2})", t)
    if m: d["bps"] = f"BPS-{int(m[1]):02d}"
    m = re.search(r"(\d+)\s+vacanc", t, re.I)
    if m: d["seats"] = int(m[1])
    q = field(t, "Qualification", 120)
    if q: d["edu"] = levels(q); d["qual"] = q
    lo, hi = re.search(r"Min:\s*(\d+)", t), re.search(r"Max:\s*(\d+)", t)
    if hi: d["age"] = f"{lo[1] if lo else 18} to {hi[1]} years"
    d["deadline"] = date(field(t, "Application Deadline", 30))
    loc = field(t, "Job Location", 80)
    if loc: d["place"] = loc.replace(", Pakistan", "")
    m = re.search(r"Job Description:\s*([^|]{20,600})", t)
    if m: d["about"] = short(m[1])
    return d


def jobz(body, url):
    t = flat(body)
    t = t[max(0, t.find("Date Posted / Updated")):]          # skip the site menu, which repeats the same labels
    d = {}
    d["deadline"] = date(field(t, "Expected Last Date", 30))
    d["posted"] = date(field(t, "Date Posted / Updated", 30))
    p = field(t, "Newspaper", 40)
    if p: d["paper"] = p.replace(" Jobs", "")
    m = re.search(r"Education:\s*\|(.*?)\|\s*Area / Town", t)
    if m: d["edu"] = levels(m[1])
    o = field(t, "Organization", 90)
    if o: d["dept"] = o
    loc = re.search(r"Vacancy Location:\s*\|\s*([^|]+)\|\s*,?\s*([^|]*)", t)
    if loc: d["place"] = (loc[1].strip() + ", " + loc[2].replace(", Pakistan", "").strip(" ,")).strip(" ,")
    m = re.search(r"for following vacancies[^|]*\|(.*?)(?:Preferred Education|Latest Government jobs)", t)
    if m:
        posts = [x.strip(" .,") for x in m[1].split("|") if 2 < len(x.strip(" .,")) < 60 and "Pakistan" not in x]
        if posts: d["posts"] = ", ".join(posts)[:200]
    m = re.search(r"invites applications[^|]{0,400}", t)
    if m: d["about"] = short((d.get("dept", "The department") + " " + m[0]))
    m = re.search(r'(?:src|href)="(https?://www\.jobz\.pk/images/jobs/[^"]+\.(?:jpg|jpeg|png|gif))"', body, re.I) or \
        re.search(r'(?:src|href)="(/images/jobs/[^"]+\.(?:jpg|jpeg|png|gif))"', body, re.I)
    if m: d["image"] = urllib.parse.urljoin(url, m[1])
    d["bps"] = bps_of(d.get("posts", "") + " " + d.get("about", ""))
    return d


def pjb(body, url):
    t = flat(body)
    d = {}
    m = re.search(r"Positions:\s*\|(.*?)\|\s*City / Location", t)
    if m:
        posts = [x.strip() for x in m[1].split("|") if x.strip()]
        d["posts"] = ", ".join(posts)[:200]
        d["bps"] = bps_of(m[1])
    m = re.search(r"City / Location:\s*\|\s*([^|]+)", t)
    if m: d["place"] = m[1].replace("Jobs in", "").strip()
    m = re.search(r"Advertisement in (?:Daily )?([A-Za-z ]+?) Newspaper on \w+ (\d{1,2}-\w+-20\d\d)", t)
    if m: d["paper"], d["posted"] = m[1].strip(), date(m[2])
    m = re.search(r"Publication Date \| Search by Keywords.*?Download \|(.*?)\| www", t)
    edu = levels(m[1]) if m else []
    if edu: d["edu"] = edu
    m = re.search(r'src="([^"]*/Pakistan/Jobs/[^"]+\.(?:gif|jpg|jpeg|png))"', body, re.I)
    if m: d["image"] = urllib.parse.urljoin(url, m[1])
    g = gov_link(body, url)
    if g: d["official"] = g
    return d


def punjab(body, url):
    t = flat(body)
    d = {"official": url}
    d["deadline"] = date(field(t, "Last Date to Apply", 20))
    d["posted"] = date(field(t, "Job Posted", 20))
    s = field(t, "Total Positions", 10)
    if s and s.isdigit(): d["seats"] = int(s)
    a = field(t, "Age", 20)
    if a and re.search(r"\d", a): d["age"] = a.replace(" - ", " to ") + " years"
    dist = field(t, "District", 40)
    if dist: d["place"] = dist.title() + ", Punjab"
    lv = field(t, "Level", 20)
    if lv: d["bps"] = lv
    m = re.search(r"Preferred Candidates(.*?)Gender", t)
    if m: d["edu"] = levels(m[1])
    m = re.search(r"Purpose of the Position\s*\|\s*([^|]{20,600})", t)
    if m: d["about"] = short(m[1])
    return d


READERS = {"www.njp.gov.pk": njp, "www.jobz.pk": jobz, "www.pakistanjobsbank.com": pjb, "jobs.punjab.gov.pk": punjab}


def read_details(url, fetch):
    host = urllib.parse.urlparse(url).netloc
    reader = READERS.get(host)
    if not reader: return {}
    body = fetch(url, host != "www.njp.gov.pk")
    d = reader(body, url)
    if not official_image(d.get("image")): d.pop("image", None)
    return {k: v for k, v in d.items() if v not in (None, "", [])}


def official_image(u):
    """Advert pictures on private job sites belong to those sites and the newspapers, so only government-hosted ones are kept."""
    host = (urllib.parse.urlparse(u or "").hostname or "").lower()
    return bool(re.search(r"\.(gov|gob|gop)\.pk$", host))


if __name__ == "__main__":                               # quick check: python details.py <advert address>
    import sys, json
    from watch import fetch
    for u in sys.argv[1:]: print(u, json.dumps(read_details(u, fetch), indent=1, ensure_ascii=False))
