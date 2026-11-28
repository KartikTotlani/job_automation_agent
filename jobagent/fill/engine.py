"""Playwright form filler. It reads the live form (labels, types, options), decides each field with fields.decide(),
fills what is safe, and reports the rest. It NEVER clicks a submit button and never touches CAPTCHAs."""
from .fields import CAPTCHA_SELECTOR, choose_option, decide, norm

ENUM_JS = r"""
() => {
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
                      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const labelOf = el => {
    let t = '';
    if (el.id) { const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]'); if (l) t = l.innerText; }
    if (!t) { const lb = el.getAttribute('aria-labelledby');
              if (lb) t = lb.split(/\s+/).map(i => { const n = document.getElementById(i); return n ? n.innerText : ''; }).join(' '); }
    if (!t) t = el.getAttribute('aria-label') || '';
    if (!t) { const w = el.closest('label'); if (w) t = w.innerText; }
    if (!t) { const c = el.closest('fieldset, [class*="field"], [class*="Field"], [class*="question"], [class*="Question"], li');
              if (c) { const l = c.querySelector('legend, label, [class*="label"], [class*="Label"]'); if (l) t = l.innerText; } }
    if (!t) t = el.getAttribute('placeholder') || el.getAttribute('name') || '';
    return clean(t);
  };
  const groupLabel = el => {
    const fs = el.closest('fieldset');
    if (fs) { const lg = fs.querySelector('legend'); if (lg) return clean(lg.innerText); }
    const c = el.closest('[class*="field"], [class*="Field"], [class*="question"], [class*="Question"], li, div');
    if (c) { const l = c.querySelector('legend, [class*="label"], [class*="Label"], label'); if (l && !l.contains(el)) return clean(l.innerText); }
    return clean(el.name || '');
  };
  const out = []; const radios = {}; let idx = 0;
  for (const el of Array.from(document.querySelectorAll('input, textarea, select'))) {
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || (tag === 'input' ? 'text' : tag)).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset'].includes(type)) continue;
    if (type !== 'file' && !vis(el)) {
      if (!(type === 'radio' || type === 'checkbox')) continue;
      const lab = el.closest('label') || (el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]'));
      if (!lab || !vis(lab)) continue;
    }
    el.setAttribute('data-kja-idx', String(idx));
    const lbl = labelOf(el);
    const required = !!(el.required || el.getAttribute('aria-required') === 'true' || /[*✱]/.test(lbl));
    if (type === 'radio') {
      const name = el.name || ('r' + idx);
      if (!radios[name]) { radios[name] = {idx: idx, kind: 'radio', inputType: 'radio', label: groupLabel(el), required: required,
                                             options: [], option_idx: []}; out.push(radios[name]); }
      radios[name].options.push(lbl); radios[name].option_idx.push(idx);
      radios[name].required = radios[name].required || required;
    } else if (type === 'checkbox') {
      out.push({idx: idx, kind: 'checkbox', inputType: type, label: lbl, required: required, options: []});
    } else if (type === 'file') {
      out.push({idx: idx, kind: 'file', inputType: type, label: lbl, required: required, options: []});
    } else if (tag === 'select') {
      out.push({idx: idx, kind: 'select', inputType: 'select', label: lbl, required: required,
                options: Array.from(el.options).map(o => clean(o.text))});
    } else {
      const combo = el.getAttribute('role') === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox';
      out.push({idx: idx, kind: combo ? 'combobox' : (tag === 'textarea' ? 'textarea' : 'text'), inputType: type,
                label: lbl, required: required, options: []});
    }
    idx += 1;
  }
  return out;
}
"""

FIELD_COUNT_JS = "() => document.querySelectorAll('input:not([type=hidden]), textarea, select').length"


def _count(scope) -> int:
    try:
        return int(scope.evaluate(FIELD_COUNT_JS))
    except Exception:
        return 0


def find_scope(page):
    """The page or the iframe that actually holds the application form."""
    best, best_n = page, _count(page)
    for fr in page.frames[1:]:
        n = _count(fr)
        if n > best_n:
            best, best_n = fr, n
    return best, best_n


def detect_blockers(page, scope) -> dict:
    try:
        captcha = page.locator(CAPTCHA_SELECTOR).count() > 0
    except Exception:
        captcha = False
    try:
        login = scope.locator("input[type=password]").count() > 0 and scope.locator("input[type=file]").count() == 0
    except Exception:
        login = False
    return {"captcha": captcha, "login": login}


def _loc(scope, idx):
    return scope.locator(f'[data-kja-idx="{idx}"]')


def _combobox(page, scope, loc, value: str, key: str | None) -> bool:
    loc.click(timeout=4000)
    searchable = key in ("location", "country")
    if searchable:
        loc.press_sequentially(value.split(",")[0], delay=40)
    page.wait_for_timeout(600)
    texts = [t.strip() for t in scope.locator('[role="option"]').all_inner_texts() if t.strip()]
    chosen = choose_option(texts, value, key) or (texts[0] if searchable and texts else None)
    if not chosen:
        loc.press("Escape")
        return False
    scope.locator('[role="option"]').filter(has_text=chosen).first.click(timeout=4000)
    return True


def _apply(page, scope, it: dict, d: dict) -> tuple[str, str]:
    """Executes a decision. Returns (status, detail). Status: FILLED | HUMAN | FAILED."""
    kind, idx, value, key = it["kind"], it["idx"], d["value"], d["key"]
    loc = _loc(scope, idx)
    try:
        if d["action"] == "upload":
            loc.set_input_files(value, timeout=8000)
            return "FILLED", "uploaded tailored resume"
        if kind in ("text", "textarea"):
            loc.fill(value, timeout=5000)
            got = loc.input_value()
            return ("FILLED", value[:60]) if norm(got)[:20] == norm(value)[:20] else ("FAILED", "value did not stick")
        if kind == "select":
            chosen = choose_option(it["options"], value, key)
            if not chosen:
                return "HUMAN", f"no matching option for '{value[:40]}'"
            loc.select_option(label=chosen, timeout=5000)
            return "FILLED", chosen
        if kind == "radio":
            chosen = choose_option(it["options"], value, key)
            if not chosen:
                return "HUMAN", f"no matching option for '{value[:40]}'"
            _loc(scope, it["option_idx"][it["options"].index(chosen)]).evaluate("el => el.click()")
            return "FILLED", chosen
        if kind == "combobox":
            return ("FILLED", value[:40]) if _combobox(page, scope, loc, value, key) else ("HUMAN", "could not pick an option")
    except Exception as e:  # keep going; one odd field must not stop the others
        return "FAILED", f"{type(e).__name__}: {str(e)[:80]}"
    return "HUMAN", f"unsupported field type {kind}"


def fill_form(page, scope, ctx: dict) -> dict:
    items = scope.evaluate(ENUM_JS)
    items.sort(key=lambda it: 0 if it["kind"] == "file" else 1)  # upload first: Lever re-fills fields from the parsed CV
    fields, blocking, at_submit = [], [], []
    for it in items:
        d = decide(it["label"], it["kind"], it["inputType"], it["required"], ctx)
        rec = {"label": it["label"], "kind": it["kind"], "required": it["required"], "reason": d["reason"],
               "status": "SKIPPED", "detail": ""}
        if d["action"] in ("upload", "value"):
            rec["status"], rec["detail"] = _apply(page, scope, it, d)
            if it["kind"] == "file" and rec["status"] == "FILLED":
                page.wait_for_timeout(4000)
        elif d["action"] == "human":
            rec["status"], rec["detail"] = "HUMAN", d["reason"]
        if rec["status"] in ("HUMAN", "FAILED"):
            if d.get("at_submit"):
                at_submit.append(it["label"])
            elif it["required"] or d.get("blocking"):
                blocking.append(it["label"])
        fields.append(rec)
    return {"fields": fields, "blocking": blocking, "human_at_submit": at_submit}
