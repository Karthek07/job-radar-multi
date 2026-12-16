"""ATS keyword score: how much of what a job description asks for is on the resume.

Reads the whole description, finds the skills, tools, frameworks and certifications it names (from a broad
vocabulary plus the person's own resume skills), and checks which of those the resume mentions.
Score = share of the job's terms found on the resume. No AI involved.

Every job gets two scores, each read from the words of the document that would really be sent:
  before = the standard resume (what goes out when the job isn't tailored)
  after  = the resume tailored to the job: the saved one, or a preview of it (free keyword tailoring) when none exists yet
"""
import hashlib
import json
import re

# canonical name: other ways postings write it
VOCAB = {
    # SIEM / analytics
    "SIEM": ["siem"], "Splunk": ["splunk"], "Splunk Enterprise Security": ["splunk es", "splunk enterprise security"],
    "Microsoft Sentinel": ["microsoft sentinel", "azure sentinel", "sentinel"], "QRadar": ["qradar"], "LogRhythm": ["logrhythm"],
    "Elastic / ELK": ["elastic stack", "elastic siem", "elastic security", "=ELK", "elasticsearch", "kibana"], "Google SecOps / Chronicle": ["chronicle", "google secops"],
    "Sumo Logic": ["sumo logic"], "ArcSight": ["arcsight"], "Exabeam": ["exabeam"], "Securonix": ["securonix"],
    # SOAR / automation
    "SOAR": ["soar"], "Splunk SOAR": ["splunk soar", "splunk phantom"], "Azure Logic Apps": ["logic apps", "logic app"],
    "Cortex XSOAR": ["xsoar"], "Tines": ["=Tines"], "Automation": ["security automation", "automation", "automate", "automating"],
    "Playbooks": ["playbook", "playbooks", "runbook", "runbooks"],
    # EDR / XDR
    "EDR": ["edr", "endpoint detection"], "XDR": ["xdr"], "CrowdStrike Falcon": ["crowdstrike", "=Falcon"],
    "Defender for Endpoint": ["defender for endpoint", "=MDE"], "Microsoft Defender XDR": ["defender xdr", "microsoft defender", "m365 defender", "microsoft 365 defender"],
    "SentinelOne": ["sentinelone"], "Carbon Black": ["carbon black"], "Cortex XDR": ["cortex xdr"], "Tanium": ["tanium"],
    # query / scripting
    "KQL": ["kql", "kusto"], "SPL": ["=SPL", "search processing language"], "Python": ["python"], "PowerShell": ["powershell"], "Bash": ["bash", "shell scripting"],
    "SQL": ["sql"], "REST APIs": ["rest api", "rest apis", "restful", "=APIs", "=API"], "Regex": ["regex", "regular expressions"],
    "YARA": ["yara"], "Sigma": ["sigma rules", "sigma rule", "=Sigma"], "Snort": ["snort"], "Suricata": ["suricata"], "Zeek": ["=Zeek", "bro ids"],
    # frameworks / standards
    "MITRE ATT&CK": ["mitre att&ck", "mitre attack", "att&ck", "=MITRE"], "NIST": ["nist"], "ISO 27001": ["iso 27001", "iso/iec 27001"],
    "PCI DSS": ["pci dss", "pci-dss", "=PCI"], "SOC 2": ["soc 2", "soc2"], "CIS Controls": ["cis controls", "cis benchmarks"],
    "Cyber Kill Chain": ["kill chain"], "OWASP": ["owasp"],
    # practice areas
    "SOC": ["=SOC", "security operations center", "security operations centre"], "Incident Response": ["incident response", "incident handling"],
    "Threat Hunting": ["threat hunting", "threat hunt"], "Threat Intelligence": ["threat intelligence", "=CTI", "threat intel"],
    "Digital Forensics": ["forensics", "forensic", "dfir"], "Malware Analysis": ["malware analysis", "malware"],
    "Phishing": ["phishing"], "Email Security": ["email security", "email threats", "=BEC", "business email compromise"],
    "Vulnerability Management": ["vulnerability management", "vulnerability scanning", "vulnerabilities"],
    "Penetration Testing": ["penetration testing", "pen testing", "pentest"], "Detection Engineering": ["detection engineering", "detection rules", "detection content", "use cases"],
    "Log Analysis": ["log analysis", "log review", "log sources", "log management", "log data", "analyzing logs", "analyse logs", "analyze logs"], "Root Cause Analysis": ["root cause"], "Triage": ["triage"],
    "Containment": ["containment", "contain threats", "contain incidents"], "IOCs": ["ioc", "iocs", "indicators of compromise"], "Threat Modeling": ["threat modeling", "threat modelling"],
    "Risk Assessment": ["risk assessment", "risk assessments"], "Security Monitoring": ["security monitoring", "24/7 monitoring", "continuous monitoring", "monitoring and alerting", "monitor alerts"],
    "Alert Tuning": ["tuning", "false positives", "false positive"], "Threat Detection": ["threat detection"],
    "Data Loss Prevention": ["dlp", "data loss prevention"], "Identity Threat Detection": ["identity threat", "itdr"],
    # cloud / identity
    "Azure": ["azure"], "AWS": ["aws", "amazon web services"], "GCP": ["gcp", "google cloud"],
    "Entra ID / Azure AD": ["entra", "azure ad", "azure active directory"], "Active Directory": ["active directory"],
    "IAM": ["=IAM", "identity and access management"], "Conditional Access": ["conditional access"], "Okta": ["=Okta"],
    "Zero Trust": ["zero trust"], "Cloud Security": ["cloud security"], "CSPM": ["cspm"], "GuardDuty": ["guardduty"],
    "CloudTrail": ["cloudtrail"], "Kubernetes": ["kubernetes", "k8s"], "Docker": ["docker", "containerization", "containerized"],
    "Terraform": ["terraform"], "Git": ["git", "github", "gitlab", "version control"], "CI/CD": ["ci/cd", "cicd", "ci / cd", "ci-cd"],
    # network
    "Firewalls": ["firewall", "firewalls"], "IDS/IPS": ["ids/ips", "=IDS", "=IPS", "intrusion detection", "intrusion prevention"],
    "Palo Alto": ["palo alto"], "Fortinet": ["fortinet", "fortigate"], "Zscaler": ["zscaler"], "Web Proxy": ["web proxy", "proxy logs", "secure web gateway", "=SWG"],
    "DNS": ["=DNS"], "TCP/IP": ["tcp/ip", "=TCP"], "VPN": ["=VPN", "vpns"], "Network Traffic Analysis": ["network traffic", "packet analysis", "pcap"],
    "Wireshark": ["wireshark"],
    # platforms / tools
    "Windows": ["windows server", "windows event", "windows logs", "windows os", "windows endpoints", "=Windows"], "Linux": ["linux"], "macOS": ["macos", "mac os"], "Microsoft 365": ["office 365", "o365", "m365", "microsoft 365"],
    "Proofpoint": ["proofpoint"], "Mimecast": ["mimecast"], "Abnormal Security": ["abnormal security"],
    "ServiceNow": ["servicenow"], "Jira": ["jira"],
    # certifications
    "CISSP": ["cissp"], "CISM": ["cism"], "Security+": ["security+", "security plus"], "CySA+": ["cysa+", "cysa"],
    "GCIH": ["gcih"], "GCIA": ["gcia"], "GCFA": ["gcfa"], "OSCP": ["oscp"], "SC-200": ["sc-200", "sc200"],
    "AZ-500": ["az-500", "az500"], "CEH": ["=CEH", "certified ethical hacker"], "CCSP": ["ccsp"],
}
def _compile(aliases):
    """Two patterns per term: normal aliases (any case) and '='-marked acronyms (exactly as written, so 'IDs' isn't IDS)."""
    ci = [a for a in aliases if not a.startswith("=")]
    cs = [a[1:] for a in aliases if a.startswith("=")]
    tail = r"(?![A-Za-z0-9])(?!\s?[12]\b)"  # 'SOC 2' / 'SOC2' audit reports aren't a SOC
    rx_ci = re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(a) for a in ci) + r")(?![a-z0-9])", re.I) if ci else None
    rx_cs = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(a) for a in cs) + r")" + tail) if cs else None
    return rx_ci, rx_cs


class _Term:
    def __init__(self, aliases):
        self.ci, self.cs = _compile(aliases)

    def search(self, text):
        return bool((self.ci and self.ci.search(text)) or (self.cs and self.cs.search(text)))


_RX = {k: _Term(v) for k, v in VOCAB.items()}
_RX["SOC 2"] = _Term(["soc 2", "soc2", "soc ii"])

# words that only count where the context is about security tooling (avoid "monitoring the budget", "logs of meetings")
_WEAK = {"Automation", "Windows", "Git", "Docker", "Linux", "SQL", "Jira"}
MIN_DESC = 600  # a job board's short preview can't be scored fairly


def _headlines(resume):
    h = resume.get("headlines") or []
    return [str(x) for x in (h.values() if isinstance(h, dict) else h) if x]


def resume_blob(resume):
    """Everything on the master resume (more than fits on any one document that is sent)."""
    parts = [resume.get("summary_base", ""), " ".join(resume.get("summary_facts", []) or []), " ".join(_headlines(resume))]
    for g in (resume.get("skills") or {}).values():
        parts += list(g)
    for e in resume.get("experience", []):
        parts += [e.get("title", "")] + list(e.get("core", [])) + [f.get("text", "") if isinstance(f, dict) else str(f) for f in e.get("flex", [])]
    parts += [p.get("text", "") for p in resume.get("projects", []) or [] if isinstance(p, dict)]
    parts += list(resume.get("certifications", []) or [])
    return " ".join(str(p) for p in parts)


def doc_blob(t, resume):
    """The words printed on one resume document (same parts as render.py and web/pdf.js)."""
    def key(i):
        return re.sub(r"[^a-z0-9]", "", str(i or "").lower())
    titles = {key(e.get("id")): e.get("title", "") for e in resume.get("experience", [])}
    parts = [t.get("headline", ""), t.get("summary", "")] + list(t.get("skills", []) or [])
    for e in t.get("experience", []) or []:
        if key(e.get("id")) in titles:
            parts += [titles[key(e.get("id"))]] + list(e.get("bullets", []) or [])
    parts += [p.get("text", "") for p in resume.get("projects", []) or [] if isinstance(p, dict) and p.get("name") in (t.get("projects") or [])]
    parts += list(resume.get("certifications", []) or [])
    return " ".join(str(p) for p in parts)


def resume_hash(resume):
    return hashlib.sha1(resume_blob(resume).encode()).hexdigest()[:12]


def _terms(text, extra):
    t = re.sub(r"(?i)six[ -]sigma|lean sigma", " ", text or "")  # a business method, not Sigma detection rules
    found = [k for k, rx in _RX.items() if rx.search(t)]
    weak_ok = [k for k in found if k not in _WEAK or len(found) >= 6]
    # own skills that only repeat a term above ("IBM QRadar" = QRadar) would count twice
    own = [k for k in extra if k not in VOCAB and not any(_RX[f].search(k) for f in found) and re.search(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", t.lower())]
    return list(dict.fromkeys(weak_ok + own))


def own_skill_terms(resume):
    """The person's own skills, as extra terms to look for (short ones only: 'KQL', 'Splunk SOAR')."""
    out = []
    for g in (resume.get("skills") or {}).values():
        for s in g:
            s = str(s).split(" (")[0].strip()
            if 2 <= len(s) <= 30 and len(s.split()) <= 4:
                out.append(s)
    return out


# the kind of job a title names (its role), as ATS tools compare it with the titles on the resume
ROLES = ["analyst", "engineer", "responder", "hunter", "specialist", "consultant", "architect", "administrator", "developer",
         "manager", "director", "lead", "marketing", "sales", "product", "recruiter", "auditor", "officer", "advisor", "technician",
         "scientist", "researcher", "tester", "coordinator", "account", "partner", "support"]
_ROLE_RX = {r: re.compile(r"(?<![a-z])" + r + r"s?(?![a-z])", re.I) for r in ROLES}
SAME_ROLE = {"specialist": "analyst"}  # "Cybersecurity Specialist" is the same kind of job as "Cybersecurity Analyst"
_OTHER_FIELD = re.compile(r"(?<![a-z])(marketing|sales|recruiters?|recruitment|account (?:manager|executive)|product (?:manager|owner))(?![a-z])", re.I)
ROLE_FACTOR = 0.6  # skills match, but a different kind of job (e.g. marketing a security product)


def roles_in(text):
    return {SAME_ROLE.get(r, r) for r, rx in _ROLE_RX.items() if rx.search(text or "")}


def my_roles(resume, queries=()):
    """Roles the person has held or is aiming for: resume titles, headlines and search titles."""
    texts = [e.get("title", "") for e in resume.get("experience", [])] + _headlines(resume) + list(queries)
    return set().union(*[roles_in(t) for t in texts]) if texts else set()


def owned(term, blob):
    return _RX[term].search(blob) if term in _RX else bool(re.search(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])", blob.lower()))


def asked_terms(description, title, resume, extra=None):
    """The skills and tools a job names."""
    return _terms(f"{title}\n{description}", extra if extra is not None else own_skill_terms(resume))


def score(description, title, resume, extra=None, blob=None, mine=None):
    """{'score': 0-100 or None, 'matched': [...], 'missing': [...]}"""
    if len((description or "").strip()) < MIN_DESC:
        return {"score": None, "matched": [], "missing": [], "note": "Only a short preview of this job – open the posting or paste the full description"}
    extra = extra if extra is not None else own_skill_terms(resume)
    blob = blob if blob is not None else resume_blob(resume)
    asked = asked_terms(description, title, resume, extra)
    if len(asked) < 4:
        return {"score": None, "matched": [], "missing": [], "note": "The description names too few skills to score"}
    have = [k for k in asked if owned(k, blob)]
    missing = [k for k in asked if k not in have]
    pct = 100 * len(have) / len(asked)
    out = {"score": round(pct), "matched": have, "missing": missing}
    job_roles = roles_in(title) - {"lead", "support"}
    mine = mine if mine is not None else my_roles(resume)
    if job_roles and mine and (not (job_roles & mine) or _OTHER_FIELD.search(title)):
        out["score"] = round(pct * ROLE_FACTOR)
        out["title_mismatch"] = f"Job title ({title.strip()}) doesn't match your experience or target roles – skills alone would be {round(pct)}%"
    return out


def stamp(jobs, resume, queries=(), base=None, doc_for=None):
    """Score every job before and after tailoring.

    base: the standard resume document. doc_for(job) -> (document, ready): the tailored one and whether it is already saved.
    ats_prev = before, ats_score = after (the names the apps read), ats_ready = the tailored resume exists,
    ats_added = what tailoring brings in, ats_missing = asked for but nowhere on the resume, ats_dropped = on the master
    resume but left off this document.
    """
    h, master, extra = resume_hash(resume), resume_blob(resume), own_skill_terms(resume)
    mine = my_roles(resume, queries)
    base_blob = doc_blob(base, resume) if base else master
    for j in jobs:
        for k in ("ats_prev", "ats_added", "ats_dropped", "ats_ready", "ats_note"):
            j.pop(k, None)
        desc, title = j.get("description", ""), j.get("title", "")
        before = score(desc, title, resume, extra, base_blob, mine)
        after, ready = before, False
        if before["score"] is not None and doc_for:
            doc, ready = doc_for(j)
            after = score(desc, title, resume, extra, doc_blob(doc, resume), mine)
        j["ats_score"], j["ats_matched"], j["ats_hash"] = after["score"], after["matched"], h
        j["ats_missing"] = [k for k in after["missing"] if not owned(k, master)]
        if before["score"] is not None:
            j["ats_prev"], j["ats_ready"] = before["score"], bool(ready)
            j["ats_added"] = [k for k in after["matched"] if k not in before["matched"]]
            j["ats_dropped"] = [k for k in after["missing"] if owned(k, master)]
        if after.get("note") or after.get("title_mismatch"):
            j["ats_note"] = after.get("note") or after["title_mismatch"]
    return h


if __name__ == "__main__":
    import sys
    res = json.load(open(sys.argv[1]))
    jobs = json.load(open(sys.argv[2]))["jobs"]
    stamp(jobs, res)
    for j in sorted(jobs, key=lambda j: -(j["ats_score"] or -1))[:15]:
        print(j["ats_score"], j["title"][:50], "| missing:", ", ".join(j["ats_missing"][:6]))
