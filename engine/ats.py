"""ATS keyword score: how much of what a job description asks for is on the resume.

Reads the whole description, finds the skills, tools, frameworks and certifications it names (from a broad
vocabulary plus the person's own resume skills), and checks which of those the resume mentions.
Score = share of the job's terms found on the resume. No AI involved.
"""
import hashlib
import json
import re

# canonical name: other ways postings write it
VOCAB = {
    # SIEM / analytics
    "SIEM": ["siem"], "Splunk": ["splunk"], "Splunk Enterprise Security": ["splunk es", "splunk enterprise security"],
    "Microsoft Sentinel": ["microsoft sentinel", "azure sentinel", "sentinel"], "QRadar": ["qradar"], "LogRhythm": ["logrhythm"],
    "Elastic / ELK": ["elastic", "elk", "elasticsearch", "kibana"], "Google SecOps / Chronicle": ["chronicle", "google secops"],
    "Sumo Logic": ["sumo logic"], "ArcSight": ["arcsight"], "Exabeam": ["exabeam"], "Securonix": ["securonix"],
    # SOAR / automation
    "SOAR": ["soar"], "Splunk SOAR": ["splunk soar", "phantom"], "Azure Logic Apps": ["logic apps", "logic app"],
    "Cortex XSOAR": ["xsoar"], "Tines": ["tines"], "Automation": ["automation", "automate", "automating"],
    "Playbooks": ["playbook", "playbooks", "runbook", "runbooks"],
    # EDR / XDR
    "EDR": ["edr", "endpoint detection"], "XDR": ["xdr"], "CrowdStrike Falcon": ["crowdstrike", "falcon"],
    "Defender for Endpoint": ["defender for endpoint", "mde"], "Microsoft Defender XDR": ["defender xdr", "microsoft defender", "m365 defender", "microsoft 365 defender"],
    "SentinelOne": ["sentinelone"], "Carbon Black": ["carbon black"], "Cortex XDR": ["cortex xdr"], "Tanium": ["tanium"],
    # query / scripting
    "KQL": ["kql", "kusto"], "SPL": ["spl"], "Python": ["python"], "PowerShell": ["powershell"], "Bash": ["bash", "shell scripting"],
    "SQL": ["sql"], "REST APIs": ["rest api", "rest apis", "apis"], "Regex": ["regex", "regular expressions"],
    "YARA": ["yara"], "Sigma": ["sigma rules", "sigma"], "Snort": ["snort"], "Suricata": ["suricata"], "Zeek": ["zeek", "bro ids"],
    # frameworks / standards
    "MITRE ATT&CK": ["mitre att&ck", "mitre attack", "att&ck", "mitre"], "NIST": ["nist"], "ISO 27001": ["iso 27001", "iso/iec 27001"],
    "PCI DSS": ["pci dss", "pci-dss", "pci"], "SOC 2": ["soc 2", "soc2"], "CIS Controls": ["cis controls", "cis benchmarks"],
    "Cyber Kill Chain": ["kill chain"], "OWASP": ["owasp"],
    # practice areas
    "SOC": ["soc", "security operations center", "security operations centre"], "Incident Response": ["incident response", "incident handling"],
    "Threat Hunting": ["threat hunting", "threat hunt"], "Threat Intelligence": ["threat intelligence", "cti", "threat intel"],
    "Digital Forensics": ["forensics", "forensic", "dfir"], "Malware Analysis": ["malware analysis", "malware"],
    "Phishing": ["phishing"], "Email Security": ["email security", "email threats", "bec"],
    "Vulnerability Management": ["vulnerability management", "vulnerability scanning", "vulnerabilities"],
    "Penetration Testing": ["penetration testing", "pen testing", "pentest"], "Detection Engineering": ["detection engineering", "detection rules", "detection content", "use cases"],
    "Log Analysis": ["log analysis", "log review", "logs"], "Root Cause Analysis": ["root cause"], "Triage": ["triage"],
    "Containment": ["containment", "contain"], "IOCs": ["ioc", "iocs", "indicators of compromise"], "Threat Modeling": ["threat modeling", "threat modelling"],
    "Risk Assessment": ["risk assessment", "risk assessments"], "Security Monitoring": ["security monitoring", "monitoring"],
    "Alert Tuning": ["tuning", "false positives", "false positive"], "Threat Detection": ["threat detection"],
    "Data Loss Prevention": ["dlp", "data loss prevention"], "Identity Threat Detection": ["identity threat", "itdr"],
    # cloud / identity
    "Azure": ["azure"], "AWS": ["aws", "amazon web services"], "GCP": ["gcp", "google cloud"],
    "Entra ID / Azure AD": ["entra", "azure ad", "azure active directory"], "Active Directory": ["active directory"],
    "IAM": ["iam", "identity and access management"], "Conditional Access": ["conditional access"], "Okta": ["okta"],
    "Zero Trust": ["zero trust"], "Cloud Security": ["cloud security"], "CSPM": ["cspm"], "GuardDuty": ["guardduty"],
    "CloudTrail": ["cloudtrail"], "Kubernetes": ["kubernetes", "k8s"], "Docker": ["docker", "containers"],
    "Terraform": ["terraform"], "Git": ["git", "github", "gitlab"], "CI/CD": ["ci/cd", "cicd", "pipelines"],
    # network
    "Firewalls": ["firewall", "firewalls"], "IDS/IPS": ["ids/ips", "ids", "ips", "intrusion detection", "intrusion prevention"],
    "Palo Alto": ["palo alto"], "Fortinet": ["fortinet", "fortigate"], "Zscaler": ["zscaler"], "Proxy": ["proxy"],
    "DNS": ["dns"], "TCP/IP": ["tcp/ip", "tcp"], "VPN": ["vpn"], "Network Traffic Analysis": ["network traffic", "packet analysis", "pcap"],
    "Wireshark": ["wireshark"],
    # platforms / tools
    "Windows": ["windows"], "Linux": ["linux"], "macOS": ["macos", "mac os"], "Microsoft 365": ["office 365", "o365", "m365", "microsoft 365"],
    "Proofpoint": ["proofpoint"], "Mimecast": ["mimecast"], "Abnormal Security": ["abnormal security"],
    "ServiceNow": ["servicenow"], "Jira": ["jira"],
    # certifications
    "CISSP": ["cissp"], "CISM": ["cism"], "Security+": ["security+", "security plus"], "CySA+": ["cysa+", "cysa"],
    "GCIH": ["gcih"], "GCIA": ["gcia"], "GCFA": ["gcfa"], "OSCP": ["oscp"], "SC-200": ["sc-200", "sc200"],
    "AZ-500": ["az-500", "az500"], "CEH": ["ceh"], "CCSP": ["ccsp"],
}
_RX = {k: re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(a) for a in v) + r")(?![a-z0-9])") for k, v in VOCAB.items()}
# words that only count where the context is about security tooling (avoid "monitoring the budget", "logs of meetings")
_WEAK = {"Security Monitoring", "Log Analysis", "Automation", "Containment", "Proxy", "Windows", "Git", "Docker"}
MIN_DESC = 600  # a job board's short preview can't be scored fairly


def resume_blob(resume):
    parts = [resume.get("summary_base", ""), " ".join(resume.get("summary_facts", []) or []), " ".join(resume.get("headlines", []) or [])]
    for g in (resume.get("skills") or {}).values():
        parts += list(g)
    for e in resume.get("experience", []):
        parts += [e.get("title", "")] + list(e.get("core", [])) + [f.get("text", "") if isinstance(f, dict) else str(f) for f in e.get("flex", [])]
    parts += [p.get("text", "") for p in resume.get("projects", []) or [] if isinstance(p, dict)]
    parts += list(resume.get("certifications", []) or [])
    return " ".join(str(p) for p in parts).lower()


def resume_hash(resume):
    return hashlib.sha1(resume_blob(resume).encode()).hexdigest()[:12]


def _terms(text, extra):
    t = (text or "").lower()
    found = [k for k, rx in _RX.items() if rx.search(t)]
    weak_ok = [k for k in found if k not in _WEAK or len(found) >= 6]
    own = [k for k in extra if k not in VOCAB and re.search(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", t)]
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


def score(description, title, resume, extra=None, blob=None):
    """{'score': 0-100 or None, 'matched': [...], 'missing': [...]}"""
    if len((description or "").strip()) < MIN_DESC:
        return {"score": None, "matched": [], "missing": [], "note": "Only a short preview of this job – open the posting or paste the full description"}
    extra = extra if extra is not None else own_skill_terms(resume)
    blob = blob if blob is not None else resume_blob(resume)
    asked = _terms(f"{title}\n{description}", extra)
    if len(asked) < 4:
        return {"score": None, "matched": [], "missing": [], "note": "The description names too few skills to score"}
    have = [k for k in asked if (k in _RX and _RX[k].search(blob)) or (k not in _RX and k.lower() in blob)]
    missing = [k for k in asked if k not in have]
    return {"score": round(100 * len(have) / len(asked)), "matched": have, "missing": missing}


def stamp(jobs, resume):
    """Add ats_score / ats_matched / ats_missing to every job; keep the score from the previous resume as ats_prev."""
    h, blob, extra = resume_hash(resume), resume_blob(resume), own_skill_terms(resume)
    for j in jobs:
        r = score(j.get("description", ""), j.get("title", ""), resume, extra, blob)
        if j.get("ats_hash") and j.get("ats_hash") != h and j.get("ats_score") is not None:
            j["ats_prev"] = j["ats_score"]  # what this job scored against the resume before the latest change
        j["ats_score"], j["ats_matched"], j["ats_missing"], j["ats_hash"] = r["score"], r["matched"], r["missing"], h
        if r.get("note"):
            j["ats_note"] = r["note"]
        else:
            j.pop("ats_note", None)
    return h


if __name__ == "__main__":
    import sys
    res = json.load(open(sys.argv[1]))
    jobs = json.load(open(sys.argv[2]))["jobs"]
    stamp(jobs, res)
    for j in sorted(jobs, key=lambda j: -(j["ats_score"] or -1))[:15]:
        print(j["ats_score"], j["title"][:50], "| missing:", ", ".join(j["ats_missing"][:6]))
