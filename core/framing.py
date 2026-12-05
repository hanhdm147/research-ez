"""Research EZ Scout, Screen 3: lit review table, author-stated gap leads, Gap Framing cards, exports.
No UI text: column titles and labels come from the caller (APP / ui translate them); English defaults.

Gap Framing card = 2-3 verified quotes the user picks + four boxes:
  known         "What is known": the AI may draft 2 sentences from the SELECTED QUOTES ONLY (one call);
  observed gap  the quotes themselves, each with its PDF page (no text to write);
  rq_scope      "RQ & scope": written by the user, never by the AI;
  contribution  "Contribution": one sentence, written by the user, never by the AI.
weak_gap(): a warning (no AI) when every quote of a card comes from the same paper.
"""

from __future__ import annotations

import html
import io
import json
import re
from datetime import date
from typing import Callable, Dict, List, Optional

from pydantic import BaseModel

from core import lit_export
from core import scout_store as store

RESULT_SIGN = {"supported": "✓", "not_supported": "✗", "partial": "◐", "unclear": "?"}
DEFAULT_LABELS = {
    "citation": "Citation", "journal": "Journal / tier", "motivation": "Motivation", "rq": "Research question",
    "hypotheses": "Key hypotheses & results", "method": "Method", "limitations": "Limitations",
    "future": "Future research", "curiosity": "Why I picked it", "doi": "DOI",
    "known": "What is known", "observed": "Observed gap", "rq_scope": "RQ & scope", "contribution": "Contribution",
    "card": "Gap framing card", "quote": "Quote", "page": "PDF page", "paper": "Paper", "kind": "Kind",
    "verify": "Quote check", "log": "Search & screening log", "count": "Count", "step": "Step",
    "packet_title": "Advisor meeting packet", "generated": "Generated", "weak": "All quotes come from one paper.",
    "key": "Key paper", "from_abstract": "AI draft from the abstract, not checked against the PDF",
}
LOG_KEYS = ("n_returned", "n_unique", "n_after_tier", "n_shown", "n_kept", "n_snow_found", "n_snow_shown",
            "n_snow_kept", "n_with_pdf", "n_read", "n_key")


def _lab(labels: Optional[Dict], key: str) -> str:
    return (labels or {}).get(key) or DEFAULT_LABELS.get(key, key)


def citation(item: Dict) -> str:
    first = item.get("first_author") or "?"
    n_auth = len([a for a in (item.get("authors") or "").split(";") if a.strip()])
    who = first if n_auth <= 1 else f"{first} & {(item.get('authors') or '').split(';')[1].strip().split()[-1]}" \
        if n_auth == 2 else f"{first} et al."
    return f"{who} ({item.get('year') or 'n.d.'})"


def _apa_name(full: str) -> str:
    """'Berkeley J. Dietvorst' -> 'Dietvorst, B. J.'"""
    parts = [p for p in full.replace(",", " ").split() if p]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    initials = " ".join(p[0].upper() + "." for p in parts[:-1] if p[0].isalpha())
    return f"{parts[-1]}, {initials}".strip(", ")


def apa7(item: Dict) -> str:
    """APA 7 reference from the shortlist metadata: authors (up to 20), year, title, journal, volume(issue),
    pages, DOI URL. Plain text (no italics), ready to paste."""
    names = [_apa_name(a.strip()) for a in (item.get("authors") or "").replace(" et al.", "").split(";") if a.strip()]
    names = [n for n in names if n]
    if not names:
        who = item.get("first_author") or ""
    elif len(names) == 1:
        who = names[0]
    elif len(names) <= 20:
        who = ", ".join(names[:-1]) + ", & " + names[-1]
    else:
        who = ", ".join(names[:19]) + ", . . . " + names[-1]
    title = (item.get("title") or "").strip().rstrip(".")
    out = f"{who} ({item.get('year') or 'n.d.'}). {title}. {item.get('journal') or ''}".strip()
    if item.get("volume"):
        out += f", {item['volume']}" + (f"({item['issue']})" if item.get("issue") else "")
    if item.get("pages"):
        out += f", {item['pages']}"
    out += "."
    if item.get("doi"):
        out += f" https://doi.org/{item['doi']}"
    return out


def _first(fields: List[Dict], name: str) -> Dict:
    return next((f for f in fields if f["field"] == name), {})


def table_rows(items: Optional[List[Dict]] = None) -> List[Dict]:
    """One row per shortlisted paper (starred first): the ~7-column lit review table + extras."""
    items = items if items is not None else store.list_shortlist()
    allf = store.reader_fields()
    by_item: Dict[str, List[Dict]] = {}
    for f in allf:
        by_item.setdefault(f["item_id"], []).append(f)
    out = []
    for it in items:
        fs = by_item.get(it["item_id"], [])
        mot, rq, meth = _first(fs, "motivation"), _first(fs, "rq"), _first(fs, "method")
        hyps = [f for f in fs if f["field"] == "hypothesis"]
        out.append({
            "item_id": it["item_id"], "citation": citation(it), "journal": it.get("journal") or "",
            "tier": it.get("tier") or 0, "tier_badges": it.get("tier_badges") or [], "starred": bool(it.get("starred")),
            "motivation": mot.get("text") or it.get("motivation_draft") or "",
            "motivation_page": mot.get("page"), "motivation_from": "pdf" if mot else ("abstract" if it.get("motivation_draft") else ""),
            "rq": rq.get("text") or it.get("rq_draft") or "", "rq_page": rq.get("page"),
            "rq_from": "pdf" if rq else ("abstract" if it.get("rq_draft") else ""),
            "hypotheses": "; ".join(f"{h.get('label') or 'H'} {RESULT_SIGN.get(h.get('result'), '?')}" for h in hyps),
            "n_hyp": len(hyps), "n_supported": sum(1 for h in hyps if h.get("result") == "supported"),
            "method": meth.get("text") or "",
            "limitations": " | ".join(f["text"] for f in fs if f["field"] == "limitation"),
            "future": " | ".join(f["text"] for f in fs if f["field"] == "future"),
            "curiosity": it.get("curiosity") or "", "doi": it.get("doi") or "", "read": bool(it.get("read_at")),
            "citekey": it.get("citekey") or "",
        })
    return out


def gap_leads(items: Optional[List[Dict]] = None) -> List[Dict]:
    """Author-stated limitations and future-research lines (verbatim quotes with pages), paper by paper."""
    items = {i["item_id"]: i for i in (items if items is not None else store.list_shortlist())}
    out = []
    for f in store.reader_fields(fields=store.GAP_FIELDS):
        it = items.get(f["item_id"])
        if not it:
            continue
        out.append(dict(f, ref=store.ref(f), citation=citation(it), citekey=it.get("citekey") or "",
                        starred=bool(it.get("starred"))))
    out.sort(key=lambda f: (not f["starred"], f["citation"], f["field"], f["idx"]))
    return out


# ------------------------------------------------------------------ hypothesis lookup (KG review 04/12, option 4)
ANY = "*"   # "any construct" in the lookup


def construct_key(name: str) -> str:
    """Case, spaces and a trailing plural 's' do not make two constructs ("Trust" = "trust " = "Trusts")."""
    k = " ".join((name or "").casefold().replace("-", " ").split())
    return k[:-1] if len(k) > 3 and k.endswith("s") and not k.endswith("ss") else k


def tested_hypotheses(items: Optional[List[Dict]] = None) -> List[Dict]:
    """Hypotheses of the key papers that name both an X and a Y (reads with the sentence-id reader; older
    reads have no X / Y and are left out). Each row: the reader field + citation, citekey, xk, yk."""
    items = {i["item_id"]: i for i in (items if items is not None else store.list_shortlist())}
    out = []
    for f in store.reader_fields(fields=["hypothesis"]):
        it = items.get(f["item_id"])
        xk, yk = construct_key(f.get("x") or ""), construct_key(f.get("y") or "")
        if not it or not xk or not yk:
            continue
        out.append(dict(f, ref=store.ref(f), citation=citation(it), citekey=it.get("citekey") or "", xk=xk, yk=yk))
    out.sort(key=lambda f: (f["citation"], f["idx"]))
    return out


def construct_options(hyps: List[Dict], side: str, x_key: Optional[str] = None) -> List[Dict]:
    """Constructs for the X (side "x") or Y (side "y") list: [{key, name, papers}], most papers first.
    For Y with an x_key (not ANY), only the constructs tested with that X. name = the most used spelling."""
    names: Dict[str, Dict[str, int]] = {}
    papers: Dict[str, set] = {}
    for h in hyps:
        if side == "y" and x_key and x_key != ANY and h["xk"] != x_key:
            continue
        k, raw = (h["xk"], h.get("x")) if side == "x" else (h["yk"], h.get("y"))
        raw = " ".join((raw or "").split())
        names.setdefault(k, {})[raw] = names.setdefault(k, {}).get(raw, 0) + 1
        papers.setdefault(k, set()).add(h["item_id"])
    out = [{"key": k, "name": max(v, key=lambda n: (v[n], n != n.lower(), -len(n))), "papers": len(papers[k])} for k, v in names.items()]
    out.sort(key=lambda o: (-o["papers"], o["name"].casefold()))
    return out


def lookup(hyps: List[Dict], x_key: str, y_key: str) -> List[Dict]:
    """The tested hypotheses X -> Y (either side may be ANY). Empty = no key paper has tested it."""
    return [h for h in hyps if (x_key == ANY or h["xk"] == x_key) and (y_key == ANY or h["yk"] == y_key)]


def weak_gap(quotes: List[Dict]) -> bool:
    """True when a card has 2+ quotes and every one comes from the same paper."""
    return len(quotes) >= 2 and len({q.get("item_id") for q in quotes}) == 1


PHRASE_STOP = {"a", "an", "and", "the", "of", "in", "on", "for", "to", "with", "by", "at", "from", "as", "or", "is",
               "are", "was", "were", "be", "been", "this", "that", "these", "those", "it", "its", "their", "our", "we",
               "future", "research", "study", "studies", "paper", "papers", "should", "could", "would", "may",
               "might", "can", "also", "further", "more", "other", "such", "however", "limitation", "limitations",
               "therefore", "thus", "hence", "role", "effect", "effects", "impact", "whether", "how", "why", "what",
               "which", "previous", "prior", "new", "using", "based", "shown", "show", "demonstrating", "demonstrate",
               "among", "results", "findings", "examine", "investigate", "explore", "work", "only", "one", "not", "than"}


def phrase_keywords(text: str, n: int = 6) -> str:
    """The first `n` content words of a quote, as a Scout topic ("Scout this phrase"; no AI)."""
    import re
    out: List[str] = []
    for w in re.findall(r"[A-Za-z][A-Za-z\-]+", text or ""):
        lw = w.lower()
        if len(lw) >= 3 and lw not in PHRASE_STOP and lw not in out:
            out.append(lw)
        if len(out) >= n:
            break
    return " ".join(out)


def resolve_quotes(refs: List[str]) -> List[Dict]:
    allf = {store.ref(f): f for f in store.reader_fields()}
    items = {i["item_id"]: i for i in store.list_shortlist(True)}
    out = []
    for r in refs:
        f = allf.get(r)
        if f:
            out.append(dict(f, ref=r, citation=citation(items.get(f["item_id"], {})),
                            citekey=(items.get(f["item_id"]) or {}).get("citekey") or ""))
    return out


class Known(BaseModel):
    sentences: List[str] = []


def known_prompt(quotes: List[Dict]) -> str:
    lines = [f"[{q['citation']}, p.{q.get('page') or '?'}] \"{q.get('quote') or q.get('text')}\"" for q in quotes]
    return (
        "Write AT MOST 2 sentences that summarise what is already known, using ONLY the quoted sentences below.\n"
        "Cite each claim as (Author, year). Add nothing that is not in the quotes: no other studies, no numbers,\n"
        "no new claims, no gap statement and no research question.\n"
        'Answer as JSON: {"sentences": ["...", "..."]}\n\n' + "\n".join(lines))


def draft_known(quotes: List[Dict], ask: Callable) -> str:
    ans = ask(known_prompt(quotes), Known)
    return " ".join(" ".join(s.split()) for s in (ans.sentences or [])[:2])


# ------------------------------------------------------------------ exports
def screening_rows(labels: Optional[Dict] = None) -> List[Dict]:
    log = store.screening_log()
    return [{"key": k, "count": log.get(k, 0)} for k in LOG_KEYS] + \
        [{"key": "runs", "count": len(log["runs"])}]


def to_xlsx(labels: Optional[Dict] = None, log_labels: Optional[Dict] = None) -> bytes:
    import pandas as pd
    rows = table_rows()
    t = pd.DataFrame([{
        _lab(labels, "citation"): r["citation"], _lab(labels, "journal"): r["journal"],
        _lab(labels, "motivation"): r["motivation"], _lab(labels, "rq"): r["rq"],
        _lab(labels, "hypotheses"): r["hypotheses"], _lab(labels, "method"): r["method"],
        _lab(labels, "limitations"): r["limitations"], _lab(labels, "future"): r["future"],
        _lab(labels, "curiosity"): r["curiosity"], _lab(labels, "key"): "★" if r["starred"] else "",
        _lab(labels, "doi"): r["doi"]} for r in rows])
    leads = pd.DataFrame([{_lab(labels, "paper"): g["citation"], _lab(labels, "kind"): g["field"],
                           _lab(labels, "quote"): g["quote"] or g["text"], _lab(labels, "page"): g["page"],
                           _lab(labels, "verify"): g["verify"]} for g in gap_leads()])
    cards = []
    for c in store.list_cards():
        qs = resolve_quotes(c["quotes"])
        cards.append({_lab(labels, "card"): c.get("title") or f"#{c['card_id']}", _lab(labels, "known"): c["known"],
                      _lab(labels, "observed"): "\n".join(f"{q['citation']}, p.{q.get('page')}: \"{q['quote']}\""
                                                          for q in qs),
                      _lab(labels, "rq_scope"): c["rq_scope"], _lab(labels, "contribution"): c["contribution"]})
    log = store.screening_log()
    runs = pd.DataFrame([{"run": r["run_id"], "topic": r["topic"], "queries": " | ".join(r.get("queries") or []),
                          "years": f"{r.get('year_from') or ''}-{r.get('year_to') or ''}", "min_tier": r.get("min_tier"),
                          **{k: r.get(k) for k in LOG_KEYS if k in r}, "cost_usd": r.get("cost_usd"),
                          "date": (r.get("created_at") or "")[:10]} for r in log["runs"]])
    totals = pd.DataFrame([{_lab(labels, "step"): (log_labels or {}).get(k, k), _lab(labels, "count"): log.get(k, 0)}
                           for k in LOG_KEYS])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        t.to_excel(xw, sheet_name="Lit review", index=False)
        leads.to_excel(xw, sheet_name="Gap leads", index=False)
        pd.DataFrame(cards).to_excel(xw, sheet_name="Gap framing", index=False)
        totals.to_excel(xw, sheet_name="Screening log", index=False)
        runs.to_excel(xw, sheet_name="Search runs", index=False)
    return buf.getvalue()


def to_bib() -> str:
    papers = []
    for it in store.list_shortlist():
        papers.append({"citekey": it.get("citekey") or f"{(it.get('first_author') or 'paper')}_{it.get('year') or 'nd'}",
                       "authors": it.get("authors"), "first_author": it.get("first_author"), "title": it.get("title"),
                       "journal": it.get("journal"), "year": it.get("year"), "doi": it.get("doi")})
    return lit_export.papers_to_bibtex(papers)


def advisor_packet(labels: Optional[Dict] = None, log_labels: Optional[Dict] = None, topic: str = "",
                   prisma_svg: str = "") -> str:
    """One printable HTML page: screening counts (+ the PRISMA 2020 diagram when given, FB-71), key papers
    with curiosity notes, gap framing cards with page provenance. Print to PDF from the browser."""
    e = html.escape
    log = store.screening_log()
    rows = table_rows()
    key = [r for r in rows if r["starred"]] or rows[:6]
    parts = [f"<h1>{e(_lab(labels, 'packet_title'))}</h1>",
             f"<p class='sub'>{e(topic)} · {e(_lab(labels, 'generated'))} {date.today().isoformat()}</p>",
             f"<h2>{e(_lab(labels, 'log'))}</h2><table>"]
    for k in LOG_KEYS:
        parts.append(f"<tr><td>{e((log_labels or {}).get(k, k))}</td><td class='n'>{log.get(k, 0)}</td></tr>")
    parts.append("</table>")
    if prisma_svg:   # made by core/screening.py, every text escaped there
        parts.append(f"<div class='prisma'>{prisma_svg}</div>")
    parts.append(f"<h2>{e(_lab(labels, 'key'))}</h2><ul>")
    for r in key:
        cur = f"<br><i>{e(_lab(labels, 'curiosity'))}: {e(r['curiosity'])}</i>" if r["curiosity"] else ""
        src = f" <i>({e(_lab(labels, 'from_abstract'))})</i>" if r.get("rq_from") == "abstract" and r["rq"] else ""
        parts.append(f"<li><b>{e(r['citation'])}</b>, {e(r['journal'])}. {e(_lab(labels, 'rq'))}: {e(r['rq'] or '—')}"
                     f"{' (p.' + str(r['rq_page']) + ')' if r.get('rq_page') else ''}{src}{cur}</li>")
    parts.append("</ul>")
    for c in store.list_cards():
        qs = resolve_quotes(c["quotes"])
        parts.append(f"<h2>{e(_lab(labels, 'card'))}: {e(c.get('title') or '#' + str(c['card_id']))}</h2>")
        if weak_gap(qs):
            parts.append(f"<p class='warn'>⚠ {e(_lab(labels, 'weak'))}</p>")
        parts.append(f"<p><b>{e(_lab(labels, 'known'))}.</b> {e(c['known'] or '—')}</p>")
        parts.append(f"<p><b>{e(_lab(labels, 'observed'))}.</b></p><ul>")
        for q in qs:
            parts.append(f"<li>“{e(q['quote'] or q['text'])}” ({e(q['citation'])}, p.{q.get('page') or '?'}, "
                         f"{e(q.get('verify') or '')})</li>")
        parts.append("</ul>")
        parts.append(f"<p><b>{e(_lab(labels, 'rq_scope'))}.</b> {e(c['rq_scope'] or '—')}</p>")
        parts.append(f"<p><b>{e(_lab(labels, 'contribution'))}.</b> {e(c['contribution'] or '—')}</p>")
    css = ("body{font-family:Segoe UI,Arial,'Microsoft JhengHei',sans-serif;font-size:11px;max-width:780px;margin:auto}"
           "h1{font-size:18px;margin-bottom:0}h2{font-size:13px;border-bottom:1px solid #ccc;margin-top:12px}"
           ".sub{color:#666;margin-top:2px}table{border-collapse:collapse}td{padding:1px 8px}.n{text-align:right}"
           ".warn{color:#a15c00}li{margin-bottom:3px}.prisma svg{max-width:100%;height:auto;margin-top:8px}"
           "@media print{body{margin:0}}")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{e(_lab(labels, 'packet_title'))}</title>"
            f"<style>{css}</style></head><body>" + "".join(parts) + "</body></html>")


def cards_json() -> str:
    return json.dumps(store.list_cards(), ensure_ascii=False, indent=1)


# ------------------------------------------------------------------ Markdown / Obsidian notes (FB-65)
MD_SECTIONS = (("motivation", "motivation"), ("rq", "rq"), ("method", "method"), ("hypothesis", "hypotheses"),
               ("limitation", "limitations"), ("future", "future"))
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f\[\]#^]')


def safe_name(text: str, fallback: str = "note") -> str:
    """A file name Windows, macOS and Obsidian accept (no reserved characters, no trailing dot)."""
    name = _UNSAFE.sub("", text or "").strip().rstrip(". ")
    return (name or fallback)[:80]


def _yaml_str(v) -> str:
    return json.dumps("" if v is None else str(v), ensure_ascii=False)   # a JSON string is valid YAML


def note_name(item: Dict) -> str:
    return safe_name(item.get("citekey") or f"{item.get('first_author') or 'Paper'}_{item.get('year') or 'nd'}")


def paper_note(item: Dict, fields: List[Dict], labels: Optional[Dict] = None) -> str:
    """One Markdown note: YAML front matter, the reader fields with their quotes and PDF pages, the note."""
    front = ["---", f"title: {_yaml_str(item.get('title'))}", f"authors: {_yaml_str(item.get('authors'))}",
             f"year: {_yaml_str(item.get('year'))}", f"journal: {_yaml_str(item.get('journal'))}",
             f"doi: {_yaml_str(item.get('doi'))}", f"tier: {int(item.get('tier') or 0)}",
             f"status: {_yaml_str(item.get('read_status') or 'unread')}",
             f"key_paper: {'true' if item.get('starred') else 'false'}",
             "tags: [research-ez]", "---", ""]
    body = [f"# {citation(item)} {item.get('title') or ''}".rstrip(), ""]
    if item.get("doi"):
        body += [f"https://doi.org/{item['doi']}", ""]
    if item.get("curiosity"):
        body += [f"**{_lab(labels, 'curiosity')}:** {item['curiosity']}", ""]
    for field, lab in MD_SECTIONS:
        fs = [f for f in fields if f["field"] == field]
        if not fs:
            continue
        body.append(f"## {_lab(labels, lab)}")
        for f in fs:
            head = f"{f.get('label') or ''} {RESULT_SIGN.get(f.get('result'), '') if field == 'hypothesis' else ''}"
            body.append(f"- {(head.strip() + ' ') if head.strip() else ''}{f.get('text') or ''}")
            if f.get("quote"):
                page = f.get("verified_page") or f.get("page")
                body.append(f"  > {f['quote']} (p.{page or '?'}, {f.get('verify') or '?'})")
        body.append("")
    if item.get("note"):
        body += ["## Notes", item["note"], ""]
    return "\n".join(front + body)


def cards_note(labels: Optional[Dict] = None, names: Optional[Dict[str, str]] = None) -> str:
    """All gap framing cards in one note; every quoted paper is a [[wikilink]] to its own note."""
    names = names or {}
    out = [f"# {_lab(labels, 'card')}", ""]
    for c in store.list_cards():
        out.append(f"## {c.get('title') or '#' + str(c['card_id'])}")
        out.append(f"**{_lab(labels, 'known')}:** {c.get('known') or '—'}")
        out.append(f"**{_lab(labels, 'observed')}:**")
        for q in resolve_quotes(c["quotes"]):
            link = names.get(q.get("item_id")) or q.get("citation")
            out.append(f"- [[{link}]] \u201c{q.get('quote') or q.get('text')}\u201d (p.{q.get('page') or '?'})")
        out.append(f"**{_lab(labels, 'rq_scope')}:** {c.get('rq_scope') or '—'}")
        out.append(f"**{_lab(labels, 'contribution')}:** {c.get('contribution') or '—'}")
        out.append("")
    return "\n".join(out)


def to_markdown_zip(labels: Optional[Dict] = None) -> bytes:
    """A .zip for Obsidian / Notion / any Markdown editor: one note per shortlisted paper, Gap cards.md
    and Index.md (links to every note)."""
    import zipfile
    items = store.list_shortlist()
    by_item: Dict[str, List[Dict]] = {}
    for f in store.reader_fields():
        by_item.setdefault(f["item_id"], []).append(f)
    names: Dict[str, str] = {}
    taken: set = set()
    for it in items:
        base = name = note_name(it)
        n = 2
        while name.lower() in taken:
            name = f"{base}_{n}"
            n += 1
        taken.add(name.lower())
        names[it["item_id"]] = name
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for it in items:
            z.writestr(f"Research EZ/{names[it['item_id']]}.md", paper_note(it, by_item.get(it["item_id"], []), labels))
        z.writestr("Research EZ/Gap cards.md", cards_note(labels, names))
        index = ["# Research EZ", ""] + [f"- [[{names[i['item_id']]}]] {citation(i)} {i.get('title') or ''}"
                                         for i in items] + ["", "- [[Gap cards]]"]
        z.writestr("Research EZ/Index.md", "\n".join(index))
    return buf.getvalue()


# ------------------------------------------------------------------ advisor meeting calendar file (FB-67)
def _ics_text(text: str) -> str:
    """RFC 5545 section 3.3.11 TEXT escaping."""
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n") \
        .replace("\n", "\\n")


def _ics_fold(line: str) -> List[str]:
    """RFC 5545 section 3.1: lines of at most 75 octets, continued with CRLF + one space."""
    out, cur = [], ""
    for ch in line:
        limit = 75 if not out else 74          # a continuation line starts with one space
        if len((cur + ch).encode("utf-8")) > limit:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    out.append(cur)
    return [out[0]] + [" " + x for x in out[1:]]


def meeting_agenda(labels: Optional[Dict] = None) -> str:
    rows = table_rows()
    key = [r for r in rows if r["starred"]] or rows[:6]
    lines = [f"{_lab(labels, 'key')}:"]
    lines += [f"- {r['citation']}: {r['rq'] or '—'}" + (f" (p.{r['rq_page']})" if r.get("rq_page") else "")
              for r in key]
    cards = store.list_cards()
    if cards:
        lines.append("")
        lines.append(f"{_lab(labels, 'card')}:")
        lines += [f"- {c.get('title') or '#' + str(c['card_id'])}: {c.get('rq_scope') or '—'}" for c in cards]
    return "\n".join(lines)


def to_ics(start, minutes: int = 60, title: str = "", labels: Optional[Dict] = None,
           now: Optional[object] = None) -> str:
    """One VEVENT (RFC 5545) for the advisor meeting; DTSTART / DTEND are floating local time (the
    calendar app uses the user's own time zone). start: datetime."""
    import uuid
    from datetime import datetime, timedelta, timezone
    end = start + timedelta(minutes=int(minutes))
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    fmt = "%Y%m%dT%H%M%S"
    raw = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Research EZ Scout//Advisor meeting//EN", "CALSCALE:GREGORIAN",
           "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:{uuid.uuid4()}@research-ez.local", f"DTSTAMP:{stamp}",
           f"DTSTART:{start.strftime(fmt)}", f"DTEND:{end.strftime(fmt)}",
           f"SUMMARY:{_ics_text(title or _lab(labels, 'packet_title'))}",
           f"DESCRIPTION:{_ics_text(meeting_agenda(labels))}", "END:VEVENT", "END:VCALENDAR"]
    lines = [part for line in raw for part in _ics_fold(line)]
    return "\r\n".join(lines) + "\r\n"
