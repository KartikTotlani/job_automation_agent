"""Playwright driver. FILL-ONLY: this module never clicks Submit. It opens the form, uploads the tailored resume,
fills what the plan says, screenshots the result, and reports what still needs a human.
No CAPTCHA solving, no anti-bot evasion: if a challenge appears, a human handles it.

open_and_fill() leaves the page open (the guarded submit in submit.py reuses it); fill_one() closes it."""
import re
from pathlib import Path

from . import adapters
from .fields import JS_EXTRACT, choose_option, empty_required, plan


def _loc(page, idx):
    return page.locator(f'[data-ja-idx="{idx}"]').first


def _do(page, a: dict) -> None:
    loc, k = _loc(page, a["idx"]), a["kind"]
    if k == "file":
        loc.set_input_files(a["value"])
    elif k == "text":
        loc.fill(a["value"])
    elif k == "select":
        loc.select_option(label=a["value"])
    elif k in ("radio", "check"):
        try:
            loc.check(timeout=4000)
        except Exception:
            loc.check(force=True)  # visually hidden native input
    elif k == "combobox":
        loc.click()
        if a.get("mode") == "typeahead":
            loc.fill(a["value"])
            page.wait_for_timeout(1000)
            page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
        else:
            loc.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            try:
                loc.press_sequentially(str(a["value"])[:30], delay=40)   # react-select filters its list as you type
            except Exception:
                pass
            page.wait_for_timeout(600)
            opts = page.locator('[role="option"]')
            texts = [t.strip() for t in opts.all_inner_texts()]
            chosen = choose_option(texts, a["value"], a.get("extras"), yn=a.get("yn", False))
            if not chosen:
                page.keyboard.press("Escape")
                raise RuntimeError(f"no dropdown option matches {a['value']!r} (saw {texts[:6]})")
            exact = re.compile(r"^\s*" + re.escape(chosen) + r"\s*$", re.I)
            try:
                opts.filter(has_text=exact).first.click(timeout=6000)
            except Exception:
                # fallback: walk the highlight down to the wanted option with the keyboard, then Enter
                for _ in range(len(texts) + 2):
                    cur = page.evaluate("() => { const f = document.querySelector('[role=option][aria-selected=true], "
                                        "[role=option][class*=focused]'); return f ? f.innerText.trim() : ''; }")
                    if cur == chosen:
                        break
                    page.keyboard.press("ArrowDown")
                    page.wait_for_timeout(120)
                page.keyboard.press("Enter")
    else:
        raise RuntimeError(f"unknown action kind {k}")


def _run(page, a: dict, report: dict) -> None:
    try:
        _do(page, a)
        v = a["value"] if a["kind"] != "file" else "(tailored resume PDF)"
        if a["kind"] == "combobox" and a.get("mode") == "typeahead":
            try:
                v = _loc(page, a["idx"]).input_value() or v   # what the autocomplete actually settled on
            except Exception:
                pass
        report["filled"].append({"label": a["label"], "key": a["key"], "value": (v or "")[:70]})
    except Exception as e:
        report["failed"].append(f"{a['label']}: {type(e).__name__}: {str(e)[:120]}")
        report.setdefault("failed_labels", []).append(a["label"])


def open_and_fill(browser, apply_url: str, ctx: dict, shot_path):
    """Opens the form and fills it. Returns (context, page, report). The CALLER must close the context."""
    report = {"apply_url": apply_url, "filled": [], "skipped": [], "blockers": [], "failed": [], "notes": [],
              "issues": [], "empty_required": [], "captcha": False, "submit_button": False, "screenshot": None}
    context = browser.new_context(viewport={"width": 1280, "height": 1700})
    page = context.new_page()
    page.set_default_timeout(25000)
    try:
        page.goto(apply_url, wait_until="domcontentloaded")
        try:
            page.wait_for_selector('input[type="email"], input[type="file"], input[name="email"]', timeout=25000)
        except Exception:
            pass
        if adapters.CLOSED_RX.search(page.inner_text("body")[:6000]):
            report["issues"].append("job_closed")
            return context, page, report
        controls = page.evaluate(JS_EXTRACT)
        if not controls:
            report["issues"].append("no_form: no application form found on the page")
            return context, page, report

        # pass 1: upload the resume first (many ATSs parse it and pre-fill fields), then re-read the form
        uploaded = False
        for a in plan(controls, ctx)["actions"]:
            if a["kind"] == "file":
                _run(page, a, report)
                uploaded = True
        if uploaded:
            page.wait_for_timeout(5000)

        # pass 2: fill everything else (overwrites any parser pre-fill with our verified facts)
        controls = page.evaluate(JS_EXTRACT)
        p2 = plan(controls, ctx, include_files=False)
        for a in p2["actions"]:
            _run(page, a, report)
        report["blockers"], report["skipped"], report["notes"] = p2["blockers"], p2["skipped"], p2["notes"]

        if report.get("failed_labels"):
            # A re-render (e.g. after choosing the phone-country dropdown) drops our element tags: re-read the form, retry once.
            wanted = set(report["failed_labels"])
            report["failed"], report["failed_labels"] = [], []
            page.wait_for_timeout(1200)
            for a in plan(page.evaluate(JS_EXTRACT), ctx, include_files=False)["actions"]:
                if a["label"] in wanted:
                    _run(page, a, report)

        page.wait_for_timeout(800)
        empties = empty_required(page.evaluate(JS_EXTRACT))
        if any(f["key"] == "resume" for f in report["filled"]):
            # Some forms (Ashby) hide the file input after upload and show the file name instead.
            try:
                body = page.inner_text("body")
            except Exception:
                body = ""
            if Path(str(ctx["resume_path"])).name in body:
                empties = [e for e in empties if "(file not attached)" not in e]
        report["empty_required"] = empties
        report["captcha"] = page.locator(adapters.CAPTCHA_SELECTOR).count() > 0
        report["submit_button"] = page.locator(adapters.SUBMIT_SELECTOR).count() > 0   # count only: never clicked here
        page.screenshot(path=str(shot_path), full_page=True)
        report["screenshot"] = str(shot_path)
    except Exception as e:
        report["issues"].append(f"error: {type(e).__name__}: {str(e)[:200]}")
        try:
            page.screenshot(path=str(shot_path), full_page=True)
            report["screenshot"] = str(shot_path)
        except Exception:
            pass
    return context, page, report


def fill_one(browser, apply_url: str, ctx: dict, shot_path) -> dict:
    context, _page, report = open_and_fill(browser, apply_url, ctx, shot_path)
    context.close()
    return report
