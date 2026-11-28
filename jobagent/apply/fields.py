"""Pure form logic (no browser): classify each form control by its label, then plan what to fill.
Rules: facts only; protected characteristics and unknown required fields become blockers for a human;
the plan never contains a click on Submit."""
import re

# Runs inside the page. Tags every real control with data-ja-idx and returns its label/type/options/state.
JS_EXTRACT = r"""() => {
  document.querySelectorAll('[data-ja-idx]').forEach(x => x.removeAttribute('data-ja-idx'));
  const forms = Array.from(document.querySelectorAll('form'));
  const root = forms.find(f => f.querySelector('input[type=file], input[type=email]')) || document;
  const els = Array.from(root.querySelectorAll('input, textarea, select'));
  const txt = (n) => ((n && (n.innerText || n.textContent)) || '').replace(/\s+/g, ' ').trim();
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return s.visibility !== 'hidden' && s.display !== 'none' && r.width > 0 && r.height > 0; };
  const labelFor = (e) => {
    let t = '';
    if (e.id) { const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]'); if (l) t = txt(l); }
    if (!t) { const l = e.closest('label'); if (l) t = txt(l); }
    if (!t) { const ids = (e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean);
      if (ids.length) t = ids.map(i => txt(document.getElementById(i))).join(' ').trim(); }
    if (!t) t = e.getAttribute('aria-label') || '';
    return t;
  };
  const groupLabel = (e) => {
    const fs = e.closest('fieldset'); if (fs) { const lg = fs.querySelector('legend'); if (lg) return txt(lg); }
    const g = e.closest('[role=radiogroup], [role=group]');
    if (g) { const id = g.getAttribute('aria-labelledby'); if (id) return txt(document.getElementById(id));
             const al = g.getAttribute('aria-label'); if (al) return al; }
    let p = e.parentElement;
    for (let i = 0; i < 5 && p; i++, p = p.parentElement) {
      const l = p.querySelector(':scope > label, :scope > legend, :scope > [class*=label]');
      if (l && !l.contains(e)) return txt(l);
    }
    return '';
  };
  const out = []; let n = 0;
  for (const e of els) {
    const type = (e.getAttribute('type') || e.tagName).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset'].includes(type)) continue;
    if (type !== 'file' && !vis(e)) continue;
    const choice = (type === 'radio' || type === 'checkbox');
    let label = labelFor(e);
    const group = choice ? groupLabel(e) : '';
    if (!label && !choice) label = groupLabel(e);
    const idx = n++;
    e.setAttribute('data-ja-idx', String(idx));
    const req = e.required || e.getAttribute('aria-required') === 'true' || /\*|\(required\)/i.test(label + ' ' + group);
    out.push({ idx, tag: e.tagName.toLowerCase(), type, name: e.getAttribute('name') || '', id: e.id || '',
      label, group, required: !!req,
      options: e.tagName === 'SELECT' ? Array.from(e.options).map(o => txt(o)) : [],
      role: e.getAttribute('role') || '', popup: e.getAttribute('aria-haspopup') || e.getAttribute('aria-autocomplete') || '',
      placeholder: e.getAttribute('placeholder') || '', value: (e.value || ''), checked: !!e.checked,
      hasFile: type === 'file' ? ((e.files && e.files.length) > 0) : false });
  }
  return out;
}"""

_PLACEHOLDER_OPT = re.compile(r"^\s*(select|choose|please|--|—|-)\b.*$|^\s*$", re.I)
_PROTECTED = re.compile(
    r"gender|\brace\b|racial|ethnic|hispanic|latino|veteran|disabilit|sexual orientation|pronoun|transgender|"
    r"self[- ]identify|date of birth|\bage\b|marital|religio", re.I)


def _t(c: dict) -> str:
    return " ".join([c.get("label") or "", c.get("group") or "", c.get("name") or "", c.get("placeholder") or ""]).lower()


def classify(c: dict) -> str:
    t, typ = _t(c), c.get("type", "")
    if typ == "file":
        return "cover_letter" if "cover" in t else "resume"
    if _PROTECTED.search(t):
        return "protected"
    if typ == "checkbox":
        return "consent" if re.search(r"agree|consent|acknowledge|privacy|terms|certif|confirm|accept", t) else "unknown"
    if re.search(r"first[\s_-]*name|given[\s_-]*name|\bfname\b", t):
        return "first_name"
    if re.search(r"last[\s_-]*name|family[\s_-]*name|surname|\blname\b", t):
        return "last_name"
    if re.search(r"^\s*(full\s+|legal\s+|preferred\s+)?name\b|full[\s_-]*name|your name|candidate name", (c.get("label") or "").lower()) \
            or (c.get("name") or "").lower() == "name":
        return "full_name"
    if typ == "email" or re.search(r"e-?mail", t):
        return "email"
    if typ == "tel" or re.search(r"phone|mobile|contact number", t):
        return "phone"
    if "linkedin" in t:
        return "linkedin"
    if "github" in t:
        return "github"
    if "twitter" in t:
        return "twitter"
    if re.search(r"website|portfolio|personal site|personal url|other website", t):
        return "website"
    if re.search(r"current (company|employer|organi[sz]ation)", t) or (c.get("name") or "").lower() == "org":
        return "current_company"
    if re.search(r"current (title|role|position)|job title", t):
        return "current_title"
    if re.search(r"authori[sz]ed to work|legally (authori[sz]ed|eligible|able)|right to work|eligible to work|work permit|work authori[sz]ation", t):
        return "work_authorization"
    if re.search(r"sponsor|visa", t):
        return "sponsorship"
    if re.search(r"relocat", t):
        return "relocate"
    if re.search(r"salary|compensation|\bctc\b|pay expectation|expected pay", t):
        return "salary"
    if re.search(r"notice period|\bnotice\b|available to start|start date|earliest start|when can you start|availability", t):
        return "notice_period"
    if re.search(r"years? of (relevant |professional |total |work |industry )?experience|how many years|years of exp", t):
        return "years_experience"
    if re.search(r"why .*(leaving|looking to leave|looking for a (new|change))", t):
        return "why_leaving"
    if re.search(r"why .*(interested|apply|want to work|this role|this position|this opportunity)|what (excites|interests) you", t):
        return "why_interested"
    if re.search(r"why .*(company|\bus\b|join|work (here|for))", t):
        return "why_company"
    if re.search(r"how did you (hear|find)|where did you (hear|find)|referral source", t):
        return "how_heard"
    if re.search(r"additional (information|info)|anything else|comments", t):
        return "additional_info"
    if re.search(r"citizen|nationalit|permanent residen", t):
        return "citizenship"        # never answered automatically: it is YOUR legal status
    lab = re.sub(r"[\s*✱:]+", " ", (c.get("label") or c.get("group") or "").lower()).strip()
    # Only a bare 'Country' field is the country of residence. Longer questions that merely contain the word are not.
    if re.fullmatch(r"(your |current )?country( ?/ ?region| of residence| of current residence| code)?", lab) \
            or (not lab and re.search(r"\bcountry\b", t)):
        return "country_residence"
    if re.search(r"current location|location \(city\)|^location\b|\bcity\b|where are you (based|located)|city, state", t) \
            or (c.get("name") or "").lower() == "location":
        return "location"
    return "unknown"


def yes_no(text):
    m = re.match(r"\s*(yes|no)\b", (text or "").lower())
    return m.group(1) if m else None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower()).strip()


def choose_option(options: list[str], desired: str, extras: list[str] | None = None, yn: bool = False):
    opts = [o for o in options if not _PLACEHOLDER_OPT.match(o or "")]
    d = _norm(desired)
    if yn:
        for o in opts:
            first = _norm(o).split(" ")[0] if _norm(o) else ""
            if first == d:
                return o
        return None
    for o in opts:
        if _norm(o) == d:
            return o
    for cand in [d, *[_norm(x) for x in (extras or [])]]:
        if not cand:
            continue
        for o in opts:
            if _norm(o).startswith(cand) or cand in _norm(o):
                return o
    return None


def _load_standing() -> list:
    """The user's standing answers, from their profile."""
    from ..profile import load_profile
    try:
        items = load_profile().get("standing_answers") or []
    except Exception:
        return []
    out = []
    for e in items:
        try:
            out.append((re.compile(e["when"], re.I | re.S), str(e["answer"])))
        except Exception:
            continue
    return out


def build_context(job: dict, ident: dict, answers: dict, resume_path: str) -> dict:
    parts = ident["name"].split()
    return {"first_name": parts[0], "last_name": " ".join(parts[1:]), "full_name": ident["name"],
            "email": ident["email"], "phone": ident["phone"], "location": ident["location"],
            "linkedin": ident["linkedin"], "github": ident["github"],
            "current_company": "Ernst & Young GDS", "current_title": "Advanced Analyst",
            "answers": answers, "resume_path": resume_path,
            "india": job.get("visa_status") == "NOT_REQUIRED" or job.get("country") == "India",
            "country": job.get("country") or "", "standing": _load_standing()}


DIRECT = ["first_name", "last_name", "full_name", "email", "phone", "linkedin", "github", "location",
          "current_company", "current_title"]
NOTICE_EXTRAS = ["1 month", "one month", "30 days", "30", "1 months"]


def _resolve(key: str, c: dict, ctx: dict) -> dict:
    """What should go in this field? Returns {'mode': text|yesno|choice|check|skip|block, 'value': str, 'reason': str}."""
    ans = ctx["answers"]
    req = bool(c.get("required"))
    if key in DIRECT:
        return {"mode": "text", "value": ctx[key]}
    if key == "website":
        return {"mode": "text", "value": ctx["github"]} if req else {"mode": "skip", "reason": "optional website left blank"}
    if key in ("twitter", "cover_letter", "additional_info", "how_heard"):
        return {"mode": "block", "reason": f"required but not provided: {key}"} if req else {"mode": "skip", "reason": f"optional {key} left blank"}
    if key == "protected":
        return {"mode": "block", "reason": "protected characteristic: needs your own input"} if req else {"mode": "skip", "reason": "protected (optional) left untouched"}
    if key == "consent":
        return {"mode": "check"} if req else {"mode": "skip", "reason": "optional consent left unticked"}
    if key == "work_authorization" and c.get("tag") != "select" and c.get("type") != "radio" and re.search(r"countr", _t(c)):
        return {"mode": "text", "value": "India"}   # 'In what countries do you have the right to work?' (free text)
    if key in ("work_authorization", "sponsorship", "relocate"):
        yn = yes_no(ans.get(key))
        return {"mode": "yesno", "value": yn} if yn else {"mode": "block", "reason": f"no yes/no answer on record for {key}"}
    if key == "salary":
        if not ctx["india"]:
            return {"mode": "block", "reason": "international salary expectation not provided"}
        if c.get("type") == "number":
            return {"mode": "block", "reason": "numeric salary field: enter the amount/currency yourself"}
        return {"mode": "text", "value": ans["salary"]} if ans.get("salary") else {"mode": "block", "reason": "no salary answer on record"}
    if key == "notice_period":
        return {"mode": "choice", "value": ans.get("notice_period", "One month"), "extras": NOTICE_EXTRAS}
    if key == "years_experience":
        if c.get("type") == "number":
            return {"mode": "text", "value": "2", "note": "numeric years = 2 (combined professional + internship)"}
        return {"mode": "text", "value": ans.get("years_experience", "")} if ans.get("years_experience") else {"mode": "block", "reason": "no experience answer on record"}
    if key in ("why_interested", "why_company", "why_leaving"):
        return {"mode": "text", "value": ans[key]} if ans.get(key) else {"mode": "block", "reason": f"no answer on record for {key}"}
    if key == "country_residence":
        return {"mode": "choice", "value": "India", "extras": ["IN", "IND"]}
    if key == "citizenship":
        return {"mode": "block", "reason": "citizenship/residency: needs your own answer"} if req else {"mode": "skip", "reason": "citizenship (optional) left blank"}
    return {"mode": "block", "reason": "required field not recognised"} if req else {"mode": "skip", "reason": "optional unrecognised field"}


def _saved(label: str, ctx: dict):
    """An answer YOU saved for this exact question (dashboard), if any. Keyed by the normalised first 90 chars."""
    hit = (ctx.get("answers_by_label") or {}).get(_norm((label or "")[:90]))
    if hit:
        return hit
    for rx, ans in ctx.get("standing") or []:      # profile/standing_answers.yaml: rules you approved once
        if rx.search(label or ""):
            return ans
    return None


TEXT_TYPES = {"text", "textarea", "email", "tel", "url", "number", "search", "input", ""}


def plan(controls: list[dict], ctx: dict, include_files: bool = True) -> dict:
    actions, blockers, skipped, notes = [], [], [], []
    radios: dict[str, list[dict]] = {}
    cbgroups: dict[str, list[dict]] = {}
    # Greenhouse-style dropdowns render a visible combobox plus a hidden 'required' helper input with the SAME label.
    combo_labels = {_norm(x.get("label") or "") for x in controls
                    if x.get("role") == "combobox" or x.get("popup") in ("listbox", "list", "true") or x.get("tag") == "select"}

    def block(c, reason):
        lab = (c.get("label") or c.get("group") or c.get("name") or "(unlabelled)")[:90]
        if not any(b["label"] == lab for b in blockers):      # one entry per question
            blockers.append({"label": lab, "reason": reason})

    for c in controls:
        typ = c["type"]
        if typ == "radio":
            radios.setdefault(c.get("name") or c.get("group") or str(c["idx"]), []).append(c)
            continue
        if typ == "checkbox" and c.get("name") and sum(1 for x in controls if x["type"] == "checkbox" and x.get("name") == c.get("name")) > 1:
            cbgroups.setdefault(c["name"], []).append(c)   # 'select all that apply' group
            continue
        key = classify(c)
        label = (c.get("label") or c.get("name") or "")[:90]
        if typ == "file":
            if key == "resume" and include_files:
                actions.append({"idx": c["idx"], "kind": "file", "value": ctx["resume_path"], "label": label or "Resume", "key": "resume"})
            elif key == "cover_letter":
                (block(c, "cover letter required") if c.get("required") else skipped.append({"label": label, "reason": "optional cover letter"}))
            continue
        nl = _norm(c.get("label") or "")
        if (nl and nl in combo_labels and typ in TEXT_TYPES and c.get("role") != "combobox"
                and c.get("popup") not in ("listbox", "list", "true") and c["tag"] != "select"):
            skipped.append({"label": label, "reason": "hidden helper input of a dropdown"})
            continue
        saved = _saved(c.get("label") or c.get("group") or "", ctx)
        if saved and typ != "checkbox":
            is_choice = c["tag"] == "select" or c.get("role") == "combobox" or c.get("popup") in ("listbox", "list", "true")
            r = {"mode": "choice" if is_choice else "text", "value": saved}
        else:
            r = _resolve(key, c, ctx)
        if r["mode"] == "skip":
            skipped.append({"label": label, "reason": r["reason"]})
            continue
        if r["mode"] == "block":
            block(c, r["reason"])
            continue
        if r.get("note"):
            notes.append(r["note"])
        if r["mode"] == "check":
            actions.append({"idx": c["idx"], "kind": "check", "value": "", "label": label, "key": key})
            notes.append(f"ticked required consent: {label[:60]}")
            continue
        desired = ("Yes" if r["value"] == "yes" else "No") if r["mode"] == "yesno" else r["value"]
        if c["tag"] == "select":
            chosen = choose_option(c["options"], desired, r.get("extras"), yn=(r["mode"] == "yesno"))
            if chosen:
                actions.append({"idx": c["idx"], "kind": "select", "value": chosen, "label": label, "key": key})
            else:
                (block(c, f"no matching option for '{desired}'") if c.get("required") else skipped.append({"label": label, "reason": "no matching option"}))
        elif c.get("role") == "combobox" or c.get("popup") in ("listbox", "list", "true"):
            actions.append({"idx": c["idx"], "kind": "combobox", "value": desired, "label": label, "key": key,
                            "mode": "typeahead" if key == "location" else "choice", "extras": r.get("extras") or [],
                            "yn": r["mode"] == "yesno"})
        elif typ in TEXT_TYPES or c["tag"] == "textarea":
            actions.append({"idx": c["idx"], "kind": "text", "value": desired, "label": label, "key": key})
        else:
            skipped.append({"label": label, "reason": f"unsupported control type {typ}"})

    for name, group in radios.items():
        q = group[0].get("group") or group[0].get("label") or name
        probe = {"label": q, "group": q, "name": name, "type": "radio", "placeholder": "", "required": any(x.get("required") for x in group)}
        key = classify(probe)
        saved = _saved(q, ctx)
        r = {"mode": "choice", "value": saved} if saved else _resolve(key, probe, ctx)
        if r["mode"] in ("skip",):
            skipped.append({"label": q[:90], "reason": r["reason"]})
            continue
        if r["mode"] == "block":
            block(probe, r["reason"])
            continue
        desired = ("Yes" if r["value"] == "yes" else "No") if r["mode"] == "yesno" else r["value"]
        labels = [x.get("label") or "" for x in group]
        chosen = choose_option(labels, desired, r.get("extras"), yn=(r["mode"] == "yesno"))
        if chosen is None:
            block(probe, f"no matching option for '{desired}'")
            continue
        target = next(x for x in group if (x.get("label") or "") == chosen)
        actions.append({"idx": target["idx"], "kind": "radio", "value": chosen, "label": q[:90], "key": key})
    for name, group in cbgroups.items():
        q = group[0].get("group") or group[0].get("label") or name
        req = any(x.get("required") for x in group)
        saved = _saved(q, ctx)
        if not saved:
            if req:
                block({"label": q}, "choose which options apply: save an answer for this question")
            else:
                skipped.append({"label": q[:90], "reason": "optional checkbox group left untouched"})
            continue
        labels = [x.get("label") or "" for x in group]
        sn = _norm(saved)
        # an option counts as chosen when its name appears in your answer, so 'Through my email' ticks 'Email'
        picked = [o for o in labels if _norm(o) and re.search(r"\b" + re.escape(_norm(o)) + r"\b", sn)]
        for w in ([] if picked else [p.strip() for p in re.split(r"[;,/]", saved) if p.strip()]):
            opt = choose_option(labels, w)
            if opt is not None and opt not in picked:
                picked.append(opt)
        if not picked:
            block({"label": q}, f"no checkbox matches '{saved[:40]}'")
            continue
        for opt in picked:
            actions.append({"idx": group[labels.index(opt)]["idx"], "kind": "check", "value": "", "label": q[:90], "key": "checkbox_group"})
    return {"actions": actions, "blockers": blockers, "skipped": skipped, "notes": notes}


def empty_required(controls: list[dict]) -> list[str]:
    """Required controls that still look empty after filling (comboboxes excluded: their value lives elsewhere)."""
    out, radio_groups, cb_groups = [], {}, {}
    combo_labels = {_norm(x.get("label") or "") for x in controls
                    if x.get("role") == "combobox" or x.get("popup") in ("listbox", "list", "true") or x.get("tag") == "select"}
    for c in controls:
        if c.get("role") == "combobox" or c.get("popup") in ("listbox", "list", "true"):
            continue
        nl = _norm(c.get("label") or "")
        if nl and nl in combo_labels and c["type"] in TEXT_TYPES and c.get("tag") != "select":
            continue   # the hidden helper twin of a dropdown: its value lives in the combobox
        typ = c["type"]
        if typ == "radio":
            g = radio_groups.setdefault(c.get("name") or c.get("group"), {"req": False, "any": False, "label": c.get("group") or c.get("label")})
            g["req"] |= bool(c.get("required"))
            g["any"] |= bool(c.get("checked"))
            continue
        if typ == "checkbox" and c.get("name") and sum(1 for x in controls if x["type"] == "checkbox" and x.get("name") == c.get("name")) > 1:
            g = cb_groups.setdefault(c["name"], {"req": False, "any": False, "label": c.get("group") or c.get("label")})
            g["req"] |= bool(c.get("required"))
            g["any"] |= bool(c.get("checked"))
            continue
        if not c.get("required"):
            continue
        label = (c.get("label") or c.get("group") or c.get("name") or "(unlabelled)")[:80]
        if typ == "file" and not c.get("hasFile"):
            out.append(f"{label} (file not attached)")
        elif typ == "checkbox" and not c.get("checked"):
            out.append(f"{label} (unticked)")
        elif typ not in ("file", "checkbox") and not (c.get("value") or "").strip():
            out.append(f"{label} (empty)")
    for g in radio_groups.values():
        if g["req"] and not g["any"]:
            out.append(f"{(g['label'] or '(radio group)')[:80]} (nothing selected)")
    for g in cb_groups.values():
        if g["req"] and not g["any"]:
            out.append(f"{(g['label'] or '(checkbox group)')[:80]} (nothing ticked)")
    return out
