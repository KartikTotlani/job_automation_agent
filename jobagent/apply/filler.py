"""Playwright form filler for Greenhouse / Lever / Ashby (generic, label-driven).

Safety rules (enforced here and in runner.py):
 - fill_application(submit=False) NEVER clicks submit.
 - Submit is clicked at most ONCE per call (no retries, so no double submissions).
 - No CAPTCHA solving, no verification-code bypass, no anti-bot tricks. If a CAPTCHA or an emailed security code
   appears, the run reports NEEDS_HUMAN and (in headed mode) waits for YOU to complete it in the open browser.
 - Unknown required fields are never guessed: they are reported and block the application."""
import re
import time
from pathlib import Path

from .fields import pick_option, resolve

CLOSED_RX = re.compile(r"no longer (open|available|accepting)|position (has been|is) (filled|closed)|"
                       r"job (not found|is closed)|page you('| a)re looking for", re.I)
SUCCESS_RX = re.compile(r"thank you for (applying|your application|your interest)|application (has been )?(submitted|received)|"
                        r"we('ve| have) received your application|successfully submitted|thanks for applying", re.I)
CODE_RX = re.compile(r"security code|verification code|enter the code|one[- ]time (code|passcode)", re.I)

SCAN_JS = r"""
() => {
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = el => ((el && (el.innerText || el.textContent)) || '').replace(/\s+/g, ' ').trim();
  const labelOf = el => {
    let t = el.getAttribute('aria-label'); if (t) return t.trim();
    const lb = el.getAttribute('aria-labelledby');
    if (lb) { const s = lb.split(/\s+/).map(i => txt(document.getElementById(i))).join(' ').trim(); if (s) return s; }
    if (el.id) { const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]'); if (l) return txt(l); }
    const pl = el.closest('label'); if (pl) return txt(pl);
    return '';
  };
  const groupLabel = el => {
    const fs = el.closest('fieldset');
    if (fs) { const lg = fs.querySelector('legend'); if (lg) return txt(lg); }
    const grp = el.closest('[role=group],[role=radiogroup]');
    if (grp) { const a = grp.getAttribute('aria-label'); if (a) return a;
      const lb = grp.getAttribute('aria-labelledby'); if (lb) return txt(document.getElementById(lb)); }
    let p = el.parentElement;
    const same = el.getAttribute('name') ? document.querySelectorAll('[name="' + CSS.escape(el.getAttribute('name')) + '"]').length : 1;
    for (let i = 0; i < 5 && p; i++, p = p.parentElement) {
      if (p.tagName === 'FORM' || p.querySelectorAll('input,textarea,select').length > same) break;
      const l = p.querySelector(':scope > label, :scope > legend, :scope > .label, :scope > [class*=label]');
      if (l && !l.contains(el)) { const t = txt(l); if (t) return t; }
    }
    return '';
  };
  const out = []; let n = 0;
  document.querySelectorAll('input, textarea, select').forEach(el => {
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset'].includes(type) || el.disabled) return;
    const tag = el.tagName.toLowerCase();
    const loose = ['file', 'radio', 'checkbox'].includes(type);
    if (!loose && !vis(el)) return;
    el.setAttribute('data-jaid', String(n)); const id = n++;
    let ftype;
    if (tag === 'textarea') ftype = 'textarea';
    else if (tag === 'select') ftype = 'select';
    else if (type === 'file') ftype = 'file';
    else if (type === 'radio') ftype = 'radio';
    else if (type === 'checkbox') ftype = 'checkbox';
    else if (el.getAttribute('role') === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox') ftype = 'combobox';
    else if (['email', 'tel', 'number', 'date', 'url'].includes(type)) ftype = type;
    else ftype = 'text';
    const label = labelOf(el);
    const group = groupLabel(el);
    const shown = (label || group || el.getAttribute('placeholder') || '');
    const required = !!(el.required || el.getAttribute('aria-required') === 'true' || /[*✱]/.test(label) || /[*✱]\s*$/.test(group));
    const options = tag === 'select' ? Array.from(el.options).map(o => (o.text || '').trim()).filter(t => t) : [];
    out.push({id, ftype, name: el.getAttribute('name') || '', label: ftype === 'radio' || ftype === 'checkbox' ? '' : shown,
              optlabel: ftype === 'radio' || ftype === 'checkbox' ? label : '', group, value: el.value || '',
              placeholder: el.getAttribute('placeholder') || '', required, options});
  });
  return out;
}
"""


def group_fields(raw: list[dict]) -> list[dict]:
    out, groups = [], {}
    for f in raw:
        t = f["ftype"]
        if t in ("radio", "checkbox") and f.get("name"):
            key = (t, f["name"])
            g = groups.get(key)
            if g is None:
                g = {"ftype": t, "label": f.get("group") or "", "required": False, "options": [], "ids": []}
                groups[key] = g
                out.append(g)
            g["options"].append(f.get("optlabel") or f.get("value") or "")
            g["ids"].append(f["id"])
            g["required"] = g["required"] or f["required"]
            if not g["label"]:
                g["label"] = f.get("optlabel") or ""
        elif t in ("radio", "checkbox"):
            lab = " ".join(x for x in [f.get("group"), f.get("optlabel")] if x).strip()
            out.append({"ftype": t, "label": lab, "required": f["required"], "options": [f.get("optlabel") or ""],
                        "ids": [f["id"]]})
        else:
            lab = f.get("label") or f.get("group") or f.get("placeholder") or f.get("name") or ""
            out.append({"ftype": t, "label": lab, "required": f["required"], "options": f.get("options") or [],
                        "ids": [f["id"]]})
    for g in out:
        if g["ftype"] == "checkbox":
            if len(g["ids"]) > 1:
                g["ftype"] = "checkbox_group"
            elif g["options"] and g["options"][0] not in g["label"]:
                g["label"] = (g["label"] + " " + g["options"][0]).strip()
    return out


def _display(ftype: str, value) -> str:
    if ftype == "file":
        return Path(str(value)).name
    return str(value)[:200]


def _combo(page, el, text: str) -> None:
    def attempt(t: str) -> bool:
        el.click(timeout=5000)
        el.press_sequentially(t, delay=25)
        page.wait_for_timeout(600)
        opts = page.locator('[role="option"]').filter(has_text=re.compile(re.escape(t), re.I))
        if opts.count() == 0:
            return False
        opts.first.click(timeout=4000)
        return True

    if attempt(text):
        return
    el.fill("")
    short = text.split(",")[0].strip()
    if short and short != text and attempt(short):
        return
    raise RuntimeError(f"no dropdown option matched '{text}'")


def _fill_one(page, g: dict, value) -> None:
    t, ids = g["ftype"], g["ids"]
    loc = lambda i: page.locator(f'[data-jaid="{i}"]')  # noqa: E731
    if t == "file":
        loc(ids[0]).set_input_files(str(value))
    elif t in ("text", "email", "tel", "url", "number", "textarea", "date"):
        el = loc(ids[0])
        el.fill(str(value))
        if el.input_value().strip() != str(value).strip():
            raise RuntimeError("value did not stick")
    elif t == "select":
        el = loc(ids[0])
        el.select_option(label=str(value))
    elif t == "radio":
        idx = g["options"].index(value)
        loc(ids[idx]).check(force=True)
        if not loc(ids[idx]).is_checked():
            raise RuntimeError("radio did not select")
    elif t == "checkbox":
        loc(ids[0]).check(force=True)
        if not loc(ids[0]).is_checked():
            raise RuntimeError("checkbox did not tick")
    elif t == "checkbox_group":
        for v in value:
            opt = pick_option(g["options"], v)
            if opt is None:
                raise RuntimeError(f"no checkbox '{v}'")
            loc(ids[g["options"].index(opt)]).check(force=True)
    elif t == "combobox":
        _combo(page, loc(ids[0]), str(value))
    else:
        raise RuntimeError(f"unsupported field type {t}")


def _dismiss_cookies(page) -> None:
    try:
        page.get_by_role("button", name=re.compile(r"^(accept all( cookies)?|accept|got it|allow all)$", re.I)).first.click(timeout=1500)
    except Exception:
        pass


def _find_submit(page):
    for sel in ('form button[type="submit"]', 'form input[type="submit"]'):
        loc = page.locator(sel)
        if loc.count():
            return loc.last
    loc = page.get_by_role("button", name=re.compile(r"^(submit( application)?|send application)$", re.I))
    return loc.last if loc.count() else None


def fill_page(page, ctx: dict, submit: bool = False, headed: bool = False, shot: str | None = None) -> dict:
    """Fills the form on an already-loaded page. Returns a report dict."""
    report = {"status": "FILLED", "fields": [], "unresolved_required": [], "consents": [], "screenshot": None}
    _dismiss_cookies(page)
    groups = group_fields(page.evaluate(SCAN_JS))
    for g in groups:
        d = resolve(g["label"], g["ftype"], g["options"], g["required"], ctx)
        entry = {"label": g["label"][:120], "type": g["ftype"], "required": g["required"],
                 "action": d["action"], "why": d["why"]}
        if d["action"] == "fill":
            try:
                _fill_one(page, g, d["value"])
                entry["value"] = _display(g["ftype"], d["value"])
                if d["consent"]:
                    report["consents"].append(g["label"][:100])
            except Exception as e:  # noqa: BLE001
                entry["action"] = "error"
                entry["why"] = f"{type(e).__name__}: {str(e)[:150]}"
                if g["required"]:
                    report["unresolved_required"].append({"label": g["label"][:120], "why": entry["why"]})
        elif d["action"] == "human":
            report["unresolved_required"].append({"label": g["label"][:120], "why": d["why"]})
        report["fields"].append(entry)
    if report["unresolved_required"]:
        report["status"] = "NEEDS_HUMAN"
    if shot:
        try:
            page.screenshot(path=shot, full_page=True)
            report["screenshot"] = shot
        except Exception:  # noqa: BLE001
            pass

    if submit and report["status"] == "FILLED":
        btn = _find_submit(page)
        if btn is None:
            report["status"] = "ERROR"
            report["error"] = "submit button not found"
            return report
        btn.click()  # exactly once
        deadline = time.time() + (300 if headed else 60)
        while time.time() < deadline:
            page.wait_for_timeout(1500)
            try:
                body = page.inner_text("body")
            except Exception:  # noqa: BLE001
                continue
            if SUCCESS_RX.search(body) or re.search(r"/(confirmation|thanks|thank-you|submitted)\b", page.url):
                report["status"] = "SUBMITTED"
                break
            if CODE_RX.search(body):
                report["status"] = "NEEDS_HUMAN"
                report["unresolved_required"].append({"label": "Security code", "why": "an emailed verification code is required"})
                if not headed:
                    break
        else:
            bad = page.locator('[aria-invalid="true"]').count()
            report["status"] = "SUBMIT_FAILED_VALIDATION" if bad else "SUBMIT_UNCONFIRMED"
            report["error"] = f"{bad} field(s) flagged invalid" if bad else "no confirmation page detected"
        if shot:
            try:
                page.screenshot(path=shot.replace(".png", "_after.png"), full_page=True)
            except Exception:  # noqa: BLE001
                pass
    return report


def fill_application(url: str, ctx: dict, submit: bool = False, headed: bool = False,
                     out_dir: str | Path | None = None) -> dict:
    from playwright.sync_api import TimeoutError as PWTimeout
    from playwright.sync_api import sync_playwright

    out = Path(out_dir) if out_dir else Path(".")
    out.mkdir(parents=True, exist_ok=True)
    shot = str(out / "form_filled.png")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 1600}, locale="en-US")
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            try:
                page.wait_for_selector("input, textarea, select", timeout=20000)
            except PWTimeout:
                body = page.inner_text("body")[:2000]
                status = "CLOSED" if CLOSED_RX.search(body) else "NO_FORM"
                return {"status": status, "fields": [], "unresolved_required": [], "consents": [], "screenshot": None,
                        "error": "no application form found on the page"}
            page.wait_for_timeout(800)
            report = fill_page(page, ctx, submit=submit, headed=headed, shot=shot)
            report["url"] = page.url
            return report
        finally:
            browser.close()
