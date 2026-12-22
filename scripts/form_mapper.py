#!/usr/bin/env python3
"""Decide, for one application-form field, whether Hireframe may fill it, and with what.

Pure functions, no browser, no I/O. The rule is conservative on purpose: a field is filled
only when the label or type identifies it exactly AND the person's verified profile holds
a non-empty value for it. Everything else is left empty and explained, so a human sees
exactly what still needs them. Standard library only, Python 3.8+.
"""
import re

import browser_runtime

TEXT_TYPES = {"text", "email", "tel", "url", "search", "input", "textarea", ""}


def _hay(field):
    raw = " ".join(str(field.get(k) or "") for k in ("name", "label", "placeholder"))
    return " " + re.sub(r"[^a-z0-9áéíóúñü]+", " ", raw.lower()).strip() + " "


_NOT_PERSON_NAME = re.compile(r"company|employer|organi[sz]ation|last|first|sur|family|given|father|mother|user|file|reference|referr|manager|school|university|pronoun|preferred")
_RULES = (
    # (key, profile field, regex on haystack, optional required input type)
    ("email", "email", re.compile(r" e ?mail | correo( electr[oó]nico)? "), "email"),
    ("linkedin", "linkedin", re.compile(r" linkedin "), None),
    ("portfolio", "portfolio", re.compile(r" (portfolio|portafolio|personal (site|website)|website|web ?site|sitio web|url del portfolio) "), None),
    ("location", "location", re.compile(r" (city|ciudad|location|ubicaci[oó]n|current location|where are you (based|located)|town) "), None),
)
_FULL_NAME = re.compile(r" (full name|your name|nombre completo|nombre y apellidos?|name|nombre) ")
_FIRST = re.compile(r" (first name|given name|nombre de pila) ")
_LAST = re.compile(r" (last name|family name|surname|apellidos?) ")
_CV_FILE = re.compile(r" (resume|r[eé]sum[eé]|cv|curriculum|curr[ií]culum) ")
_COVER = re.compile(r" cover letter|carta de presentaci")


def _skip(reason, kind="needs_you"):
    return {"action": "skip", "kind": kind, "reason": reason, "value": "", "source": ""}


def map_field(field, profile, cv_path=""):
    """Return {action: fill|upload_cv|skip, value, source, reason, kind}.

    kind (for skips): needs_you (required or sensitive), optional_blank (left empty, not required),
    submit (never touched)."""
    sel = field.get("selector") or ""
    label = field.get("label") or field.get("name") or sel
    ftype = (field.get("type") or "").lower()
    required = bool(field.get("required"))
    if field.get("is_submit") or ftype in ("submit", "button", "image", "reset"):
        return _skip("submit and action buttons are never clicked by Hireframe", "submit")
    if browser_runtime.is_sensitive_field(sel, field):
        return _skip("sensitive field (password, code, payment or token): only you may fill it")
    if browser_runtime.is_judgement_field(sel, field):
        return _skip("needs your own answer (consent, legal, salary, eligibility or free-text motivation)")
    if ftype in ("checkbox", "radio", "select", "select-one", "select-multiple", "range", "date"):
        return _skip("%s choices are not filled automatically: a wrong click is a false declaration" % (ftype or "choice"))
    hay = _hay(field)
    if ftype == "file":
        if _COVER.search(hay):
            return _skip("cover letters are written by you")
        if _CV_FILE.search(hay) or not hay.strip():
            if cv_path:
                return {"action": "upload_cv", "value": cv_path, "source": "generated CV", "reason": "", "kind": ""}
            return _skip("no verified CV is available for this listing")
        return _skip("unrecognised file upload")
    if ftype not in TEXT_TYPES:
        return _skip("field type %r is not supported" % ftype)

    for key, pfield, rx, want_type in _RULES:
        if rx.search(hay) or (want_type and ftype == want_type):
            val = str(profile.get(pfield) or "").strip()
            if val:
                return {"action": "fill", "value": val, "source": "profile." + pfield, "reason": "", "kind": ""}
            return _skip("your profile has no verified %s" % pfield, "needs_you" if required else "optional_blank")
    if _FIRST.search(hay) or _LAST.search(hay):
        is_first = bool(_FIRST.search(hay))
        explicit = str(profile.get("first_name" if is_first else "last_name") or "").strip()
        if explicit:
            return {"action": "fill", "value": explicit, "source": "profile." + ("first_name" if is_first else "last_name"), "reason": "", "kind": ""}
        parts = str(profile.get("name") or "").split()
        if len(parts) == 2:
            val = parts[0] if is_first else parts[1]
            return {"action": "fill", "value": val, "source": "profile.name", "reason": "", "kind": ""}
        return _skip("your name is not exactly two words, so splitting it would be a guess", "needs_you" if required else "optional_blank")
    if _FULL_NAME.search(hay) and not _NOT_PERSON_NAME.search(hay):
        val = str(profile.get("name") or "").strip()
        if val:
            return {"action": "fill", "value": val, "source": "profile.name", "reason": "", "kind": ""}
        return _skip("your profile has no verified name")
    if re.search(r" (phone|tel[eé]fono|mobile|m[oó]vil|telephone) ", hay):
        pval = str(profile.get("phone") or "").strip()
        if pval:
            return {"action": "fill", "value": pval, "source": "profile.phone", "reason": "", "kind": ""}
        return _skip("no verified phone number in your profile", "needs_you" if required else "optional_blank")
    return _skip("not recognised; left empty rather than guessed", "needs_you" if required else "optional_blank")
