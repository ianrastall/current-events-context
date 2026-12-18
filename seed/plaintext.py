"""Plain-text rendering of markup that extraction retains, for distribution only.

Deterministic and offline: templates show their own arguments (no live
expansion, no unit conversion); maintenance tags and comments are dropped.
Text without markup is returned unchanged.
"""
from __future__ import annotations

import datetime as dt
import re

import mwparserfromhell as mw
from mwparserfromhell import nodes

from seed.extract import fragment

_MARKUP = re.compile(r"\{\{|\}\}|\[\[|''|<!--|</?[a-zA-Z]")
_DROP = {"dead link", "webarchive", "citation needed", "cn", "dn", "what?", "which?", "clarify",
         "weasel-inline", "rs", "rs?", "sic", "disambiguation needed", "dubious", "contradict-inline",
         "wikispore-event", "in lang", "ipa", "circular reference", "unreliable inline", "better source needed", "failed verification"}
_SHIP_PREFIX = {"uss", "uscgc", "hms", "hdms", "ins", "rms", "ss", "ms", "mv"}
_YEAR = {"mlby", "nfly", "nhly", "nbay", "escyr", "bhofy"}
_FIXED = {"nbsp": " ", "spaced ndash": " \u2013 ", "snd": " \u2013 ", "ndash": "\u2013", "mdash": "\u2014",
          "'s": "'s", "co2": "CO2", "l4": "L4", "l5": "L5",
          "'": "'", "'-": "'", "endash": "\u2013", "afl gee": "Geelong", "afl mel": "Melbourne"}
_CURRENCY = {"euro": "\u20ac", "eur": "\u20ac", "\u20ac": "\u20ac", "gbp": "\u00a3", "usd": "US$", "us$": "US$",
             "renminbi": "CN\u00a5", "inr": "\u20b9", "indian rupee": "\u20b9", "jpy": "\u00a5",
             "\u00a5": "\u00a5", "cny": "CN\u00a5", "philippine peso": "\u20b1", "hkd": "HK$", "bdt": "BDT "}
_UNITS = {"C": "\u00b0C", "F": "\u00b0F", "C-change": "\u00b0C", "F-change": "\u00b0F", "oilbbl": "barrels",
          "e6km2": "million km2", "e6m3": "million m3", "e6ha": "million ha", "e6acre": "million acres"}
_SCALE = {"c": " crore", "l": " lakh", "m": " million", "b": " billion"}
_LAST = {"lang", "transl", "transliteration", "nowrap", "nobr", "small", "resize"}
_RANGE = {"to": " to ", "and": " and ", "-": "\u2013", "\u2013": "\u2013", "x": " \u00d7 ", "by": " by ", "+/-": " \u00b1 "}


def _render(code):
    out = []
    for node in code.nodes:
        if isinstance(node, nodes.Template):
            out.append(_template(node))
        elif isinstance(node, nodes.Wikilink):
            out.append(_render(mw.parse(str(node.text if node.text is not None else node.title))))
        elif isinstance(node, nodes.Tag):
            if str(node.tag).lower() == "ref":
                continue
            out.append("" if node.contents is None else _render(node.contents))
        elif isinstance(node, nodes.Comment):
            continue
        else:
            out.append(str(node))
    return "".join(out)


def _age(values):
    try:
        start = dt.date(*map(int, values[0:3]))
        end = dt.date(*map(int, values[3:6]))
        years = end.year - start.year - ((end.month, end.day) < (start.month, start.day))
        try:
            anniversary = start.replace(year=start.year + years)
        except ValueError:  # 29 February
            anniversary = dt.date(start.year + years, 3, 1)
        return f"{years} years and {(end - anniversary).days} days"
    except (ValueError, TypeError):
        return ""


def _template(node):
    name = str(node.name).strip().lower().replace("_", " ")
    named, args = {}, []
    for param in node.params:
        value = _render(param.value).strip()
        if param.showkey:
            named[str(param.name).strip().lower()] = value
        else:
            args.append(value)
    first = args[0] if args else ""
    if name in _DROP:
        return ""
    if name in _FIXED:
        return _FIXED[name]
    if name in ("convert", "conv", "cvt"):
        if len(args) >= 4 and args[1] in _RANGE:
            return f"{args[0]}{_RANGE[args[1]]}{args[2]} {_UNITS.get(args[3], args[3])}"
        return " ".join([first, *(_UNITS.get(unit, unit) for unit in args[1:2])])
    if name == "height":
        return " ".join(f"{named[unit]} {unit}" for unit in ("ft", "in", "m", "cm") if named.get(unit))
    if name == "dollarsign":
        return {"CAD": "CA$", "AUD": "A$", "USD": "US$"}.get(first, "$")
    if name == "inrconvert":
        return "\u20b9" + first + _SCALE.get(args[1] if len(args) > 1 else "", "")
    if name == "fxconvert":
        amount = args[1] if len(args) > 1 else ""
        return named.get("cursign", "") + amount
    if name.startswith("#expr:"):
        value = str(node.name).split(":", 1)[1].strip()
        return value if value.isdigit() else ""
    if name == "uci team code":
        return first
    if name == "m":
        return f"M{first} {args[1] if len(args) > 1 else ''}".strip()
    if name in ("ill", "interlanguage link", "interlanguage link multi"):
        return named.get("lt") or first
    if name in _SHIP_PREFIX:
        hull = args[1] if len(args) > 1 else ""
        return f"{name.upper()} {first}" + (f" ({hull})" if hull and not hull.isdigit() else "")
    if name == "ship":
        return " ".join(a for a in args[:2] if a)
    if name == "sclass":
        return f"{first}-class {args[1] if len(args) > 1 else ''}".strip()
    if name in _YEAR:
        return first
    if name in _CURRENCY:
        return _CURRENCY[name] + first
    if name in _LAST:
        return args[-1] if args else ""
    if name == "currency":
        return " ".join(args[:2])
    if name == "mpl":
        return "".join(args[:2])
    if name == "val":
        number = first + (f"\u00b1{args[1]}" if len(args) > 1 else "")
        unit = named.get("u") or named.get("ul") or ""
        return f"{number} {unit}".strip()
    if name == "chem":
        return "".join(args)
    if name == "frac":
        if len(args) == 3:
            return f"{args[0]} {args[1]}/{args[2]}"
        return "/".join(args)
    if name == "circa":
        return f"c. {first}".strip() if first else "c."
    if name == "mp":
        return "".join(args)
    if name == "ov":
        return f"OV-{first}"
    if name == "as of":
        return "as of " + " ".join(args)
    if name == "doi-inline":
        return args[1] if len(args) > 1 else ""
    if name == "nihongo":
        return first + (f" ({args[1]})" if len(args) > 1 else "")
    if name == "age in years and days":
        return _age(args)
    if name == "twitter":
        return f"@{first}"
    # Unknown template: keep what it was given rather than its markup.
    return " ".join(a for a in args if a)


def plain(text):
    if not text or not _MARKUP.search(text):
        return text
    value = _render(mw.parse(re.sub(r"<!--(?:(?!-->).)*$", "", text, flags=re.S)))
    value = re.sub(r"<!--.*?(?:-->|$)", "", value, flags=re.S)
    value = re.sub(r"\{\{|\}\}|\[\[|\]\]|''+", "", value)
    value = re.sub(r"\(\s*\)", "", value)
    value = re.sub(r"\s+", " ", value).strip()
    return re.sub(r" +([,.;:])", r"\1", value)


def entry_text(entry, *, wikitext=True):
    """(text, links) for one extracted entry.

    The pinned extractor erases templates inside link labels and italics, so
    entries that use templates are projected again from their retained source
    line, with templates rendered first. Others pass through unchanged.
    """
    raw = entry.get("raw") or ""
    links = [{"text": plain(x["surface"]), "target": x["target"]} for x in entry["links"]]
    if not wikitext or "{{" not in raw:
        return plain(entry["text"]), links
    code = mw.parse(re.sub(r"^\s*[*:]+\s*", "", raw))
    # Outer templates come first; anything nested in one is gone once it is rendered.
    for template in code.filter_templates(recursive=True):
        name = str(template.name).strip().lower()
        citation = name == "citation" or name.startswith("cite ")
        try:
            code.replace(template, "" if citation else _template(template))
        except ValueError:
            continue
    text, found, _, _ = fragment(str(code))
    return plain(text), [{"text": plain(x["surface"]), "target": x["target"]} for x in found]

