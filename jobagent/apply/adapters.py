"""Per-ATS details: where the application form lives. The generic field engine does the rest."""
import re

SUPPORTED = ("greenhouse", "lever", "ashby")
CLOSED_RX = re.compile(
    r"no longer (open|available|accepting)|position has been (filled|closed)|job (is )?(not found|closed|expired)|"
    r"this job (has )?(expired|closed)|page you were looking for|no longer exists", re.I)
CAPTCHA_SELECTOR = ('iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="turnstile"], '
                    '.g-recaptcha, .h-captcha, [data-sitekey]')
SUBMIT_SELECTOR = 'button[type="submit"], input[type="submit"], button:has-text("Submit")'


def resolve(job: dict, companies: list[dict]):
    """Returns (ats, apply_url) or None when the job's ATS/ids cannot be determined."""
    src, url = job["source"], job.get("url") or ""
    if src == "lever":
        m = re.search(r"jobs\.lever\.co/([^/]+)/([0-9a-f-]{36})", url)
        return (src, f"https://jobs.lever.co/{m.group(1)}/{m.group(2)}/apply") if m else None
    if src == "ashby":
        m = re.search(r"jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})", url)
        return (src, f"https://jobs.ashbyhq.com/{m.group(1)}/{m.group(2)}/application") if m else None
    if src == "greenhouse":
        token = next((c["token"] for c in companies if c["ats"] == "greenhouse" and c["name"] == job["company"]), None)
        m = re.search(r"gh_jid=(\d+)", url) or re.search(r"/jobs/(\d+)", url)
        if token and m:
            # Standalone Greenhouse form. The /{token}/jobs/{id} page redirects to the company's own site for many
            # customers (e.g. Elastic), where the form sits inside an iframe the filler cannot see.
            return src, f"https://job-boards.greenhouse.io/embed/job_app?for={token}&token={m.group(1)}"
    return None
