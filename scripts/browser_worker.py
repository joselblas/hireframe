#!/usr/bin/env python3
"""Persistent Playwright browser worker for Hireframe.

Runs in the detected Playwright Python interpreter as a subprocess.
Communicates via line-delimited JSON-RPC over stdin/stdout.
Never reads or returns cookies, storageState, localStorage, or password values.
"""
import argparse
import base64
import json
import re
import sys

from playwright.sync_api import sync_playwright

_CHALLENGE_RE = re.compile(
    r"(verify you are human|just a moment\.\.\.|cloudflare|checking your browser|cf-turnstile|hcaptcha|g-recaptcha)",
    re.I,
)
_SUBMIT_RE = re.compile(
    r'(type\s*=\s*["\']?submit|\bsubmit\b|\benviar\b|\bpostular\b|\bpay\b|\bpagar\b|\bcheckout\b|\bdelete\b)',
    re.I,
)


def _detect_challenge(p):
    try:
        title = p.title() or ""
        text = p.evaluate("() => (document.body && (document.body.innerText || '') || '').slice(0, 1500)") or ""
        m = _CHALLENGE_RE.search(title + "\n" + text)
        if m:
            return True, f"Human verification challenge detected ({m.group(1)})."
    except Exception:
        pass
    return False, ""


def _resolve_tab(context, cur_page, cargs):
    pages = [p for p in context.pages if not p.is_closed()]
    tid = cargs.get("tab_id") if cargs.get("tab_id") is not None else cargs.get("tab_index")
    if tid is not None:
        idx = int(tid)
        if 0 <= idx < len(pages):
            return pages[idx], idx
        raise ValueError("Invalid tab_id: %s" % tid)
    idx = pages.index(cur_page) if cur_page in pages else (0 if pages else -1)
    return cur_page, idx

INSPECT_JS = """() => {
  const clean = (s, max) => String(s || "").replace(/\\s+/g, " ").trim().slice(0, max);
  const headings = [];
  document.querySelectorAll("h1, h2, h3").forEach((el) => {
    if (headings.length >= 20) return;
    const t = clean(el.innerText || el.textContent, 160);
    if (t) headings.push({ tag: el.tagName.toLowerCase(), text: t });
  });

  const links = [];
  const seenHref = new Set();
  const applyLinkRx = /\\b(apply|aplicar|solicitar|postular|inscribir)\\b|\\/applications\\/new|\\/apply\\b/i;
  document.querySelectorAll("a[href]").forEach((a) => {
    const href = a.href || "";
    if (!/^https?:\\/\\//i.test(href) || seenHref.has(href)) return;
    const text = clean(a.innerText || a.textContent || a.getAttribute("aria-label"), 120);
    if (!text) return;
    const isApply = applyLinkRx.test(text) || applyLinkRx.test(href);
    if (links.length >= 80 && !isApply) return;
    seenHref.add(href);
    links.push({ text, href });
  });

  const cssEsc = (v) => String(v || "").replace(/\\\\/g, "\\\\\\\\").replace(/"/g, '\\\\"');
  const buildSelector = (el, idx) => {
    if (el.id) return (window.CSS && CSS.escape) ? "#" + CSS.escape(el.id) : "#" + cssEsc(el.id);
    const tag = el.tagName.toLowerCase();
    const name = el.getAttribute("name");
    if (name) return tag + '[name="' + cssEsc(name) + '"]';
    const aria = el.getAttribute("aria-label");
    if (aria) return tag + '[aria-label="' + cssEsc(aria) + '"]';
    const type = el.getAttribute("type");
    if (type) return tag + '[type="' + cssEsc(type) + '"]:nth-of-type(' + (idx + 1) + ")";
    return tag;
  };

  const labelFor = (el) => {
    const aria = el.getAttribute("aria-label");
    if (aria) return clean(aria, 100);
    const labelledBy = el.getAttribute("aria-labelledby");
    if (labelledBy) {
      const parts = labelledBy.split(/\\s+/).map((id) => {
        const ref = document.getElementById(id);
        return ref ? clean(ref.innerText || ref.textContent, 60) : "";
      }).filter(Boolean);
      if (parts.length) return clean(parts.join(" "), 100);
    }
    if (el.id) {
      const lbl = document.querySelector('label[for="' + cssEsc(el.id) + '"]');
      if (lbl) return clean(lbl.innerText || lbl.textContent, 100);
    }
    const parentLabel = el.closest("label");
    if (parentLabel) return clean(parentLabel.innerText || parentLabel.textContent, 100);
    const wrap = el.closest('.field, .form-group, [class*="field"]') || el.parentElement;
    if (wrap && wrap.querySelectorAll("input, textarea, select").length === 1) {
      const sibLbl = wrap.querySelector("label");
      if (sibLbl) return clean(sibLbl.innerText || sibLbl.textContent, 100);
    }
    return clean(el.getAttribute("placeholder") || el.getAttribute("name") || "", 100);
  };

  const forms = [];
  document.querySelectorAll("form").forEach((form, fIdx) => {
    if (forms.length >= 10) return;
    const fields = [];
    form.querySelectorAll("input, textarea, select, button").forEach((el, idx) => {
      if (fields.length >= 35) return;
      const tag = el.tagName.toLowerCase();
      const type = (el.getAttribute("type") || (tag === "button" ? "submit" : tag)).toLowerCase();
      if (type === "hidden") return;
      const isSubmit = type === "submit" || (tag === "button" && type !== "button" && type !== "reset");
      const textVal = tag === "button" ? clean(el.innerText || el.textContent, 80) : "";
      const val = type === "password" ? "" : (tag === "button" ? textVal : clean(el.value || "", 120));
      fields.push({
        selector: buildSelector(el, idx),
        tag,
        type,
        name: clean(el.getAttribute("name") || "", 80),
        label: labelFor(el) || textVal,
        placeholder: clean(el.getAttribute("placeholder") || "", 80),
        required: !!el.required,
        is_submit: isSubmit,
        value: val
      });
    });
    const submitBtns = [];
    form.querySelectorAll('button[type="submit"], button:not([type]), input[type="submit"]').forEach((b) => {
      const t = clean(b.innerText || b.textContent || b.value || "", 60);
      if (t) submitBtns.push(t);
    });
    forms.push({
      index: fIdx,
      id: clean(form.id || "", 80),
      action: clean(form.getAttribute("action") || "", 200),
      submit_text: clean(submitBtns.join(" "), 80),
      fields
    });
  });

  if (forms.length === 0) {
    const loose = [];
    document.querySelectorAll("input, textarea, select").forEach((el, idx) => {
      if (loose.length >= 25) return;
      const tag = el.tagName.toLowerCase();
      const type = (el.getAttribute("type") || tag).toLowerCase();
      if (type === "hidden") return;
      loose.push({
        selector: buildSelector(el, idx),
        tag,
        type,
        name: clean(el.getAttribute("name") || "", 80),
        label: labelFor(el),
        placeholder: clean(el.getAttribute("placeholder") || "", 80),
        required: !!el.required,
        is_submit: type === "submit",
        value: type === "password" ? "" : clean(el.value || "", 120)
      });
    });
    if (loose.length) forms.push({ index: 0, fields: loose });
  }

  const bodyText = clean(document.body ? (document.body.innerText || document.body.textContent) : "", 8000);
  const lower = bodyText.toLowerCase();
  const hasCaptcha = !!(
    document.querySelector('iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="turnstile"], .g-recaptcha, .h-captcha, [data-sitekey]') ||
    /verify you are human|complete the captcha|are you a robot|security check/i.test(lower)
  );
  const hasPassword = !!document.querySelector('input[type="password"]');
  const hasLoginText = /sign in to continue|log in to continue|iniciar sesi[oó]n para|forgot password/i.test(lower);

  return {
    url: location.href,
    title: clean(document.title, 200),
    headings,
    text_excerpt: bodyText,
    links,
    forms,
    signals: {
      captcha_detected: hasCaptcha,
      login_detected: hasPassword || hasLoginText
    }
  };
}"""


def _write_resp(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _ensure_page(context):
    for p in context.pages:
        if not p.is_closed():
            return p
    return context.new_page()


def main():
    ap = argparse.ArgumentParser(description="Hireframe persistent Playwright browser worker")
    ap.add_argument("--profile", default="", help="Persistent browser profile directory")
    ap.add_argument("--cdp-url", default="", help="Existing Chrome DevTools Protocol URL")
    ap.add_argument("--headless", action="store_true", help="Run Chromium in headless mode")
    args = ap.parse_args()
    if not args.profile and not args.cdp_url:
        raise SystemExit("Either --profile or --cdp-url is required.")

    with sync_playwright() as pw:
        browser_conn = None
        created_pages = []
        if args.cdp_url:
            browser_conn = pw.chromium.connect_over_cdp(args.cdp_url)
            context = browser_conn.contexts[0] if browser_conn.contexts else browser_conn.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()
            created_pages.append(page)
        else:
            launch_args = ["--disable-gpu"] if args.headless else []
            context = pw.chromium.launch_persistent_context(
                user_data_dir=args.profile,
                headless=bool(args.headless),
                viewport={"width": 1280, "height": 800},
                args=launch_args,
            )
            page = _ensure_page(context)
        try:
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    continue
                req_id = None
                try:
                    req = json.loads(line)
                    req_id = req.get("id")
                    cmd = req.get("cmd")
                    cargs = req.get("args") or {}
                except Exception as e:
                    _write_resp({"id": req_id, "ok": False, "error": "Invalid JSON request: %s" % str(e)[:200]})
                    continue

                try:
                    if cmd == "ping":
                        _write_resp({"id": req_id, "ok": True, "result": {"pong": True}})
                    elif cmd == "close":
                        _write_resp({"id": req_id, "ok": True, "result": {"closed": True}})
                        break
                    else:
                        if page is None or page.is_closed():
                            page = _ensure_page(context)
                        if cmd == "new_tab":
                            url = str(cargs.get("url") or "about:blank")
                            timeout_ms = int(cargs.get("timeout_ms") or 25000)
                            page = context.new_page()
                            created_pages.append(page)
                            if url and url != "about:blank":
                                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                            pages = [p for p in context.pages if not p.is_closed()]
                            idx = pages.index(page) if page in pages else len(pages) - 1
                            _write_resp({"id": req_id, "ok": True, "result": {"tab_index": idx, "url": page.url, "title": page.title()}})
                        elif cmd == "list_tabs":
                            pages = [p for p in context.pages if not p.is_closed()]
                            tabs = [{"tab_id": i, "tab_index": i, "url": p.url, "title": p.title(), "active": p == page} for i, p in enumerate(pages)]
                            _write_resp({"id": req_id, "ok": True, "result": {"tabs": tabs}})
                        elif cmd == "get_tab":
                            tp, tidx = _resolve_tab(context, page, cargs)
                            hv, hv_reason = _detect_challenge(tp)
                            _write_resp({"id": req_id, "ok": True, "result": {"tab_id": tidx, "tab_index": tidx, "url": tp.url, "title": tp.title(), "active": tp == page, "human_verification_required": hv, "challenge_reason": hv_reason}})
                        elif cmd in ("switch_tab", "select_tab"):
                            pages = [p for p in context.pages if not p.is_closed()]
                            raw_idx = cargs.get("tab_id") if cargs.get("tab_id") is not None else cargs.get("tab_index")
                            idx = int(raw_idx or 0)
                            if idx < 0 or idx >= len(pages):
                                _write_resp({"id": req_id, "ok": False, "error": "Invalid tab_id: %d" % idx})
                            else:
                                page = pages[idx]
                                page.bring_to_front()
                                _write_resp({"id": req_id, "ok": True, "result": {"tab_id": idx, "tab_index": idx, "url": page.url, "title": page.title()}})
                        elif cmd == "upload_file":
                            sel = str(cargs.get("selector") or "")
                            fpath = str(cargs.get("file_path") or "")
                            fidx = int(cargs.get("frame_index") or 0)
                            target = page.frames[fidx] if 0 <= fidx < len(page.frames) else page
                            loc = target.locator(sel).first
                            loc.set_input_files(fpath, timeout=8000)
                            files = loc.evaluate("el => Array.from(el.files || []).map(f => f.name)")
                            expected_name = fpath.replace("\\", "/").split("/")[-1]
                            if expected_name not in files:
                                _write_resp({"id": req_id, "ok": False, "error": "File upload verification failed: %s not in %s" % (expected_name, files)})
                            else:
                                _write_resp({"id": req_id, "ok": True, "result": {"selector": sel, "uploaded": True, "verified": True, "files": files}})
                        elif cmd == "render_pdf":
                            # Render supplied HTML in a throwaway page; never the person's open tab.
                            out_p = str(cargs.get("output_path") or "")
                            tmp_page = context.new_page()
                            try:
                                tmp_page.set_content(str(cargs.get("html") or ""), wait_until="load")
                                tmp_page.pdf(path=out_p, format="A4", print_background=True)
                            finally:
                                tmp_page.close()
                            _write_resp({"id": req_id, "ok": True, "result": {"output_path": out_p}})
                        elif cmd == "export_pdf":
                            out_p = str(cargs.get("output_path") or "")
                            page.pdf(path=out_p, format="A4", print_background=True)
                            _write_resp({"id": req_id, "ok": True, "result": {"output_path": out_p}})
                        elif cmd == "navigate":
                            tp, tidx = _resolve_tab(context, page, cargs)
                            page = tp
                            url = str(cargs.get("url") or "")
                            timeout_ms = int(cargs.get("timeout_ms") or 25000)
                            resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                            hv, hv_reason = _detect_challenge(page)
                            _write_resp({
                                "id": req_id,
                                "ok": True,
                                "result": {
                                    "tab_id": tidx,
                                    "url": page.url,
                                    "title": page.title(),
                                    "http_status": resp.status if resp else None,
                                    "human_verification_required": hv,
                                    "challenge_reason": hv_reason,
                                },
                            })
                        elif cmd == "back":
                            page.go_back(wait_until="domcontentloaded", timeout=15000)
                            _write_resp({"id": req_id, "ok": True, "result": {"url": page.url, "title": page.title()}})
                        elif cmd == "forward":
                            page.go_forward(wait_until="domcontentloaded", timeout=15000)
                            _write_resp({"id": req_id, "ok": True, "result": {"url": page.url, "title": page.title()}})
                        elif cmd == "reload":
                            page.reload(wait_until="domcontentloaded", timeout=20000)
                            _write_resp({"id": req_id, "ok": True, "result": {"url": page.url, "title": page.title()}})
                        elif cmd == "inspect":
                            data = page.evaluate(INSPECT_JS)
                            for fm in data.get("forms") or []:
                                fm["frame_index"] = 0
                                for fld in fm.get("fields") or []:
                                    fld["frame_index"] = 0
                            for fidx, fr in enumerate(page.frames):
                                if fidx == 0 or fr.is_detached():
                                    continue
                                f_url = fr.url or ""
                                if not f_url or f_url == "about:blank":
                                    continue
                                try:
                                    fdata = fr.evaluate(INSPECT_JS)
                                    for fm in fdata.get("forms") or []:
                                        fm["frame_index"] = fidx
                                        for fld in fm.get("fields") or []:
                                            fld["frame_index"] = fidx
                                        data.setdefault("forms", []).append(fm)
                                except Exception:
                                    pass
                            _write_resp({"id": req_id, "ok": True, "result": data})
                        elif cmd == "fill":
                            sel = str(cargs.get("selector") or "")
                            val = str(cargs.get("value") or "")
                            fidx = int(cargs.get("frame_index") or 0)
                            target = page.frames[fidx] if 0 <= fidx < len(page.frames) else page
                            loc = target.locator(sel).first
                            itype = (loc.get_attribute("type", timeout=3000) or "").lower()
                            if itype == "password":
                                _write_resp({"id": req_id, "ok": False, "error": "Password fields cannot be filled by automation."})
                            else:
                                loc.fill(val, timeout=8000)
                                actual = loc.input_value(timeout=3000)
                                if actual != val:
                                    _write_resp({"id": req_id, "ok": False, "error": "Post-fill verification mismatch"})
                                else:
                                    _write_resp({"id": req_id, "ok": True, "result": {"selector": sel, "filled": True, "verified": True, "actual_value": actual}})
                        elif cmd == "click":
                            tp, tidx = _resolve_tab(context, page, cargs)
                            page = tp
                            sel = str(cargs.get("selector") or "")
                            loc = page.locator(sel).first
                            el_text = ""
                            try:
                                el_text = (loc.inner_text(timeout=1500) or "") + " " + (loc.get_attribute("type", timeout=1500) or "")
                            except Exception:
                                pass
                            if _SUBMIT_RE.search(sel) or _SUBMIT_RE.search(el_text):
                                _write_resp({"id": req_id, "ok": False, "error": "Refused: click targets a Submit or irreversible action."})
                            else:
                                before_pages = [p for p in context.pages if not p.is_closed()]
                                loc.click(timeout=8000)
                                page.wait_for_timeout(350)
                                after_pages = [p for p in context.pages if not p.is_closed()]
                                new_pages = [p for p in after_pages if p not in before_pages]
                                res_obj = {"selector": sel, "tab_id": tidx, "url": page.url, "title": page.title()}
                                if new_pages:
                                    page = new_pages[-1]
                                    new_idx = after_pages.index(page)
                                    res_obj["new_tab_id"] = new_idx
                                    res_obj["new_tab_url"] = page.url
                                    res_obj["new_tab_title"] = page.title()
                                _write_resp({"id": req_id, "ok": True, "result": res_obj})
                        elif cmd == "type":
                            tp, tidx = _resolve_tab(context, page, cargs)
                            page = tp
                            sel = str(cargs.get("selector") or "")
                            val = str(cargs.get("text") or cargs.get("value") or "")
                            loc = page.locator(sel).first
                            loc.click(timeout=5000)
                            loc.type(val, delay=int(cargs.get("delay_ms") or 10))
                            _write_resp({"id": req_id, "ok": True, "result": {"selector": sel, "tab_id": tidx, "typed": True}})
                        elif cmd == "select_option":
                            tp, tidx = _resolve_tab(context, page, cargs)
                            page = tp
                            sel = str(cargs.get("selector") or "")
                            val = str(cargs.get("value") or "")
                            loc = page.locator(sel).first
                            chosen = loc.select_option(val, timeout=8000)
                            _write_resp({"id": req_id, "ok": True, "result": {"selector": sel, "tab_id": tidx, "selected": chosen}})
                        elif cmd == "wait":
                            tp, tidx = _resolve_tab(context, page, cargs)
                            sel = str(cargs.get("selector") or "")
                            ms = int(cargs.get("timeout_ms") or 1500)
                            if sel:
                                tp.locator(sel).first.wait_for(state="visible", timeout=ms)
                            else:
                                tp.wait_for_timeout(ms)
                            _write_resp({"id": req_id, "ok": True, "result": {"tab_id": tidx, "waited": True}})
                        elif cmd == "snapshot":
                            png = page.screenshot(type="png")
                            _write_resp({"id": req_id, "ok": True, "result": {"png_b64": base64.b64encode(png).decode("ascii")}})
                        elif cmd == "bring_to_front":
                            page.bring_to_front()
                            _write_resp({"id": req_id, "ok": True, "result": {"url": page.url, "title": page.title()}})
                        else:
                            _write_resp({"id": req_id, "ok": False, "error": "Unknown command: %s" % cmd})
                except Exception as e:
                    _write_resp({"id": req_id, "ok": False, "error": str(e)[:300]})
        finally:
            if args.cdp_url:
                for cp in created_pages:
                    try:
                        if not cp.is_closed():
                            cp.close()
                    except Exception:
                        pass
            else:
                try:
                    context.close()
                except Exception:
                    pass


if __name__ == "__main__":
    main()
