"""Relevance scoring: 0-100 plus human-readable reasons."""
import re

from util import age_days, classify_location, geocode, km_between


def nearest_place(location, cfg):
    """(place, km, radius) for the closest search location, or None when it can't be placed on a map."""
    pts = cfg.get("_place_points") or []
    if not pts or not location:
        return None
    here = geocode(location)
    if not here:
        return None
    return min(((p, km_between(here, ll), r) for p, ll, r in pts), key=lambda x: x[1])

AGENCY = re.compile(r"\b(staffing|recruit(ment|ing|ers)?|headhunt\w*|personnel|placement|talent (solutions|partners|group)|search (group|partners)|"
                    r"randstad|robert half|adecco|hays|kelly services|manpower|teksystems|insight global|aerotek|kforce|akkodis|modis|procom|"
                    r"altis|vettd|jobot|cybercoders|motion recruitment|apex systems|lhh|spherion|express employment)\b", re.I)
GHOST = re.compile(r"\blmia\b|labour market impact assessment|temporary foreign worker|\btfw\b", re.I)

AMAZON_INTERNAL_TITLE = re.compile(r"account manager|vendor manager|category manager|marketplace|seller|retail|advertis|business development|program manager", re.I)


# "5+ years of experience", "minimum of 7 years' relevant experience", "8-10 years in security operations", "experience: 6 years"
_YEARS = re.compile(r"(?<![\d.])(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)(?:'|’)?\b"
                    r"(?=[^.\n;]{0,70}?\b(?:experience|exp\b|working in|work in|in (?:a |an )?(?:soc|security|cyber|it|information)))", re.I)
_YEARS_AFTER = re.compile(r"\bexperience\b[^.\n;]{0,25}?(?<![\d.])(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b", re.I)


# requirements in the description that rule a person out, or nearly
_FRENCH = re.compile(r"\b(bilingual|bilingue|fluen\w* in (?:both )?(?:english and )?french|french (?:is )?(?:required|mandatory|essential)|"
                     r"(?:proficien\w*|fluen\w*) (?:in )?french|written and (?:spoken|oral) french|français)", re.I)
_CLEARANCE = re.compile(r"\b(?:active|current|ability to obtain|must (?:have|hold|possess))?\s*(?:a |an )?(?:us |u\.s\. )?"
                        r"(?:secret|top secret|ts/sci|ts sci|public trust)\s+(?:security )?clearance|\bus citizen(?:ship)? (?:is )?required|"
                        r"\bmust be a (?:us|u\.s\.) citizen", re.I)
_CERTS = ["cissp", "oscp", "cism", "cisa", "gcfa", "gcia", "gnfa", "osep", "crest", "ccnp", "ccie"]
_CERT_REQ = re.compile(r"(required|must have|must hold|mandatory)", re.I)


def blockers(desc, cfg):
    """[(points, reason)] for requirements in the description the person likely doesn't meet."""
    out = []
    d = desc or ""
    m = _FRENCH.search(d)
    if m and not cfg.get("_speaks_french"):
        around = d[max(0, m.start() - 60): m.end() + 60]
        if re.search(r"\b(asset|prefer\w*|nice to have|plus|bonus|desir\w*|consider\w*)\b", around, re.I):
            out.append((-3, "French is an asset"))
        else:
            out.append((-15, "Asks for French / bilingual"))
    if _CLEARANCE.search(d):
        out.append((-20, "Needs a US security clearance or citizenship"))
    have = cfg.get("_my_certs", "")
    for c in _CERTS:
        for m in re.finditer(r"(?<![a-z0-9])" + c + r"(?![a-z0-9])", d, re.I):
            around = d[max(0, m.start() - 80): m.end() + 80]
            if c not in have and _CERT_REQ.search(around) and not re.search(r"\b(prefer|asset|nice to have|plus|bonus|desir)", around, re.I):
                out.append((-8, f"Requires {c.upper()}"))
                break
    return out


def years_required(desc):
    """The most experience a posting asks for, in years (None when it doesn't say). Ignores company boasts (over 15)."""
    nums = [int(m.group(1)) for rx in (_YEARS, _YEARS_AFTER) for m in rx.finditer(desc or "")]
    nums = [n for n in nums if 1 <= n <= 15]
    return max(nums) if nums else None


def _has(text, term):
    return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) is not None


def score(job, cfg):
    """Return (score, reasons, matched_keywords) or None if the job is filtered out."""
    title = re.sub(r"cyber[ -]security", "cybersecurity", job["title"].lower())  # one spelling
    company = job["company"].lower()
    desc = job["description"].lower()
    tt = cfg["title_terms"]
    reasons = []

    if not title:
        return None
    for term in cfg["exclude_title"]:
        if _has(title, term):
            return None
    if any(c.lower() == company for c in cfg.get("exclude_company", [])):
        return None
    flt = cfg.get("filters", {})
    if not job.get("manual"):
        if flt.get("hide_agencies", True) and AGENCY.search(job["company"] or ""):
            return None
        if flt.get("hide_no_company", True) and not company.strip():
            return None
        if flt.get("hide_lmia", True) and GHOST.search(desc):
            return None

    amazon_co = company.startswith("amazon")
    required = tt.get("required") or cfg.get("_auto_required", [])
    # a title that matches one of your own search phrases always counts, even when it has none of the must-have words
    if required and not any(_has(title, t) for t in required) and not any(_has(title, q.lower()) for q in cfg.get("queries", [])):
        if not (amazon_co and cfg.get("sources", {}).get("amazon_jobs", True) and AMAZON_INTERNAL_TITLE.search(title)):
            return None

    # ---- location
    country, remote = classify_location(job["location"], job.get("remote"), job["description"])
    job["country"], job["remote"] = country, remote
    loc_l = job["location"].lower()
    locs = cfg["locations"]
    home = (locs.get("country") or "CA").upper()
    other = {"CA": "US", "US": "CA"}.get(home, "")  # Canada and the US can also include each other's remote jobs
    nearby_only = locs.get("mode") == "nearby"
    home_name = {"CA": "Canada", "US": "the US", "AU": "Australia", "IN": "India"}.get(home, home)
    loc_pts = 0
    if country == home:
        if remote:
            loc_pts, why = 10, f"Remote in {home_name}"
        else:
            near = nearest_place(job["location"], cfg)
            home_terms = locs.get("home_city_terms") or []
            if near is not None:
                place, km, radius = near
                if km <= radius:
                    loc_pts, why = 10, f"{round(km)} km from {place.split(',')[0]}"
                elif nearby_only:
                    return None
                else:
                    loc_pts, why = 0, f"{round(km)} km from {place.split(',')[0]}"
            elif any(t in loc_l for t in home_terms):
                loc_pts, why = 10, "In your area"
            elif nearby_only and locs.get("search_locations"):
                return None
            else:
                loc_pts, why = 0, f"Elsewhere in {home_name}"
        reasons.append(why)
    elif country == "NA":
        if other:
            loc_pts = 6
            reasons.append("Remote, North America / anywhere")
        elif re.search(r"north america|americas|\bus\b|usa|canada", loc_l):
            return None  # remote, but only for North America
        else:
            loc_pts = 4
            reasons.append("Remote, open worldwide")
    elif other and country == other:
        flag = "include_us_remote" if other == "US" else "include_ca_remote"
        if remote and locs.get(flag, other == "US"):
            if home_name.replace("the ", "").lower() in desc:
                loc_pts = 4
                reasons.append(f"{other} remote, mentions {home_name}")
            else:
                loc_pts = -15
                reasons.append(f"{other} remote – may be for {other} residents only")
        elif locs.get(f"include_{other.lower()}_onsite"):
            loc_pts = -10
            reasons.append(f"{other} on-site – needs a work permit there")
        else:
            return None
    elif country == "UNKNOWN":
        loc_pts = -6
        reasons.append("Location unclear")
    else:
        return None

    # ---- freshness
    age = age_days(job.get("posted"))
    age_pts = 0
    if age is not None:
        if age > cfg.get("max_age_days", 30):
            return None
        if age <= 3:
            age_pts = 6
            reasons.append("Posted in the last 3 days")
        elif age <= 7:
            age_pts = 3

    # ---- title fit
    t_pts = sum(w for term, w in tt.get("weighted", {}).items() if _has(title, term))
    if not tt.get("weighted"):
        # no hand-made weights (new profiles): reward titles close to the person's search phrases
        words = cfg.get("_auto_required", [])
        hits = [w for w in words if _has(title, w)]
        t_pts += 10 * len(hits)
        if any(_has(title, q.lower()) for q in cfg.get("queries", [])):
            t_pts += 10
            reasons.append("Title matches your search")
    if amazon_co and cfg.get("_ex_amazon"):
        t_pts += 10
        reasons.append("Amazon role (ex-Amazon)")
    t_pts = min(t_pts, 32)
    # a level word in your own target titles ("Project Coordinator", "Associate PM") is never a penalty
    targets = [q.lower() for q in cfg.get("queries", [])]
    sen = [w for term, w in tt["seniority"].items() if _has(title, term) and not (w < 0 and any(_has(q, term) for q in targets))]
    pos = [w for w in sen if w > 0]
    s_pts = (max(pos) if pos else 0) + sum(w for w in sen if w < 0)
    if s_pts >= 8:
        reasons.append("Manager-level or above")

    # ---- description fit
    matched = [k for k in cfg["description_keywords"] if _has(desc, k)]
    d_pts = min(sum(cfg["description_keywords"][k] for k in matched), 36)
    if len(desc.strip()) < 600:
        d_pts = max(d_pts, 14)  # source only gave a snippet; don't punish the job for it
    if matched:
        reasons.append("Matches: " + ", ".join(matched[:6]))

    # ---- salary floor
    floor = cfg.get("min_salary_cad", 0)
    if floor and job.get("salary"):
        nums = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]{3,}", job["salary"])]
        if nums and max(nums) < floor:
            return None

    # ---- experience asked for vs. yours
    x_pts = 0
    mine = cfg.get("_my_years")
    need = years_required(job["description"]) if mine else None
    if need is not None:
        job["years_required"] = need
        gap = need - mine
        if gap <= 0:
            x_pts = 4
            reasons.append(f"Asks for {need}+ yrs – you have {mine}")
        elif gap <= 2:
            x_pts = -8
            reasons.append(f"Asks for {need}+ yrs – you have {mine}")
        else:
            x_pts = -25
            reasons.append(f"Asks for {need}+ yrs – well above your {mine}")
    else:
        job.pop("years_required", None)

    for pts, why in blockers(job["description"], cfg):
        x_pts += pts
        reasons.append(why)
    if len(desc.strip()) < 600:
        reasons.append("Short preview only – score is from the title")

    total = 12 + t_pts + s_pts + d_pts + loc_pts + age_pts + x_pts
    return max(0, min(100, total)), reasons, matched
