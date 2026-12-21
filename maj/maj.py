#!/usr/bin/env python3
"""Mise à jour quotidienne des prix du catalogue et des promos.

Usage (depuis la racine du dépôt) :
  python3 maj/maj.py extraire FICHIER...   lit des pages ou résultats de recherche castorama.fr
                                           (JSON Firecrawl ou markdown) et note les prix trouvés
  python3 maj/maj.py a_relire N            liste les N références dont le prix est le plus ancien
  python3 maj/maj.py appliquer             reporte les prix relevés dans catalogue/index.html
  python3 maj/maj.py promos                vérifie promos/promos.json et retire les offres finies
  python3 maj/maj.py sources N             donne les N pages catégories les moins récemment lues
  python3 maj/maj.py url EAN URL           mémorise l'adresse de la fiche produit d'une référence

Fichiers :
  maj/prix.json     un prix par code EAN, avec la date où il a été vu
  maj/releves.json  prix trouvés par « extraire », pas encore appliqués
  maj/rapport.md    compte rendu du dernier « appliquer »
"""
import json, re, sys, datetime, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PRIX = ROOT / "maj" / "prix.json"
RELEVES = ROOT / "maj" / "releves.json"
RAPPORT = ROOT / "maj" / "rapport.md"
CATALOGUE = ROOT / "catalogue" / "index.html"
PROMOS = ROOT / "promos" / "promos.json"
SOURCES = ROOT / "maj" / "sources.json"

def today():
    return datetime.date.today().isoformat()

def load(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default

def save(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")

def num(s):
    return float(re.sub(r"[\s\u202f\u00a0]", "", s).replace(",", "."))

def fr(x):
    s = f"{x:,.2f}".replace(",", " ").replace(".", ",")
    return s

PRICE = r"(\d{1,3}(?:[ \u202f\u00a0]?\d{3})*,\d{2}|\d+)\s*€"
BLOCKED = re.compile(r"temporairement indisponible|site en maintenance", re.I)

# ---------------------------------------------------------------- catalogue
def obj_span(s, name):
    key = "\nvar " + name + "={"
    i = s.index(key) + len(key) - 1
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{": depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return i, j + 1
    raise ValueError(name)

ROW = re.compile(r'\["([^"]*)","(\d{8,14})","((?:[^"\\]|\\.)*)","((?:[^"\\]|\\.)*)","((?:[^"\\]|\\.)*)","([^"]*)","([^"]*)"\]')

def catalogue_refs(s):
    """Renvoie {ean: {"type": "unite"|"m2", "prix", "ancien"}} d'après le HTML du catalogue."""
    refs = {}
    a, b = obj_span(s, "PX"); px = json.loads(s[a:b])
    a, b = obj_span(s, "PXO"); pxo = json.loads(s[a:b])
    for e, v in px.items():
        refs[e] = {"type": "unite", "prix": v.replace(" €", "").strip(), "ancien": pxo.get(e, "").replace(" €", "").strip()}
    i = s.index("\nvar D={"); j = s.index("\nvar CHIPS")
    for r in ROW.finditer(s, i, j):
        refs.setdefault(r.group(2), {"type": "m2", "prix": r.group(6), "ancien": r.group(7)})
    return refs

# ---------------------------------------------------------------- extraire
def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values(): yield from strings(v)
    elif isinstance(x, list):
        for v in x: yield from strings(v)

def jsonld_products(x):
    if isinstance(x, dict):
        if x.get("@type") == "Product" and x.get("gtin13"):
            yield x
        for v in x.values(): yield from jsonld_products(v)
    elif isinstance(x, list):
        for v in x: yield from jsonld_products(v)

ENTRY_END = re.compile(r"\]\(https://www\.castorama\.fr/[^)\s]*?(\d{8,14})_CAFR\.prd[^)]*\)")

def parse_text(t):
    """Trouve les fiches produit d'une page liste : texte, puis lien vers EAN_CAFR.prd."""
    out = {}
    if BLOCKED.search(t[:400]):
        return out
    for m in ENTRY_END.finditer(t):
        ean = m.group(1)
        start = max(t.rfind("\n- [", 0, m.start()), t.rfind("](", 0, m.start()), m.start() - 2000)
        chunk = t[start:m.start()]
        if "**" in chunk:
            chunk = chunk[chunk.rfind("**") + 2:]
        orig = re.search(r"Prix d.origine\s*" + PRICE + r"\s*(/\s*m[²2])?[^~]*~~[^~]*~~\s*" + PRICE + r"\s*(/\s*m[²2])?", chunk, re.I)
        if orig:
            old, unit_o, new, unit = orig.group(1), orig.group(2), orig.group(3), orig.group(4)
            unit = unit or unit_o
        else:
            p = None
            for pm in re.finditer(PRICE + r"\s*(/\s*m[²2])?", chunk, re.I):
                before = chunk[max(0, pm.start() - 6):pm.start()].lower()
                if "soit" in before or "économ" in before:
                    continue
                p = pm; break
            if not p:
                continue
            old, new, unit = "", p.group(1), p.group(2)
        out[ean] = {"prix": fr(num(new)), "ancien": fr(num(old)) if old else "", "m2": bool(unit)}
    return out

def extraire(files):
    rel = load(RELEVES, {})
    n = 0
    for f in files:
        raw = pathlib.Path(f).read_text(encoding="utf-8", errors="replace")
        found = {}
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if data is not None:
            for prod in jsonld_products(data):
                off = prod.get("offers") or {}
                if isinstance(off, list): off = off[0] if off else {}
                if off.get("price"):
                    found[str(prod["gtin13"])] = {"prix": fr(float(off["price"])), "ancien": "", "m2": None}
            texts = list(strings(data))
        else:
            texts = [raw]
        for t in texts:
            for e, v in parse_text(t).items():
                if e in found and found[e]["m2"] is None:
                    found[e]["ancien"] = v["ancien"] or found[e]["ancien"]
                    found[e]["m2"] = v["m2"]
                else:
                    found.setdefault(e, v)
        for e, v in found.items():
            v["date"] = today(); v["source"] = pathlib.Path(f).name
            rel[e] = v; n += 1
    save(RELEVES, rel)
    print(f"{n} prix lus dans {len(files)} fichier(s) ; {len(rel)} en attente dans maj/releves.json")

# ---------------------------------------------------------------- a_relire
def a_relire(n):
    prix = load(PRIX, {})["articles"]
    order = sorted(prix.items(), key=lambda kv: (kv[1].get("vu", ""), kv[0]))
    for e, v in order[:n]:
        print(e, v.get("vu", "?"), v.get("url", ""))

# ---------------------------------------------------------------- appliquer
def appliquer():
    s = CATALOGUE.read_text(encoding="utf-8")
    refs = catalogue_refs(s)
    base = load(PRIX, {"maj": "", "articles": {}})
    arts = base["articles"]
    rel = load(RELEVES, {})
    faits, doutes, hors = [], [], 0
    for e, v in rel.items():
        if e not in refs:
            hors += 1; continue
        r = refs[e]
        if r["type"] == "m2" and v.get("m2") is False:
            doutes.append((e, "prix à l'unité, le catalogue attend un prix au m²", v)); continue
        try:
            newp = num(v["prix"])
            oldp = num(arts.get(e, {}).get("prix") or r["prix"]) if (arts.get(e, {}).get("prix") or r["prix"]) else None
        except ValueError:
            doutes.append((e, "prix illisible", v)); continue
        if oldp and (newp > oldp * 1.5 or newp < oldp / 1.5):
            doutes.append((e, f"écart trop grand ({fr(oldp)} → {v['prix']})", v)); continue
        a = arts.setdefault(e, {})
        if a.get("prix") != v["prix"] or a.get("ancien", "") != v.get("ancien", ""):
            faits.append((e, a.get("prix", r["prix"]), a.get("ancien", r["ancien"]), v["prix"], v.get("ancien", "")))
        a.update({"prix": v["prix"], "ancien": v.get("ancien", ""), "vu": v["date"]})
    # report dans le HTML
    a0, b0 = obj_span(s, "PX"); px = json.loads(s[a0:b0])
    a1, b1 = obj_span(s, "PXO"); pxo = json.loads(s[a1:b1])
    for e, a in arts.items():
        if e in px and a.get("prix"):
            px[e] = a["prix"] + " €"
            if a.get("ancien") and num(a["ancien"]) > num(a["prix"]):
                pxo[e] = a["ancien"] + " €"
            else:
                pxo.pop(e, None)
    dump = lambda d: json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    # remplacer PXO puis PX (PXO est avant PX dans le fichier)
    a1, b1 = obj_span(s, "PXO"); s = s[:a1] + dump(pxo) + s[b1:]
    a0, b0 = obj_span(s, "PX"); s = s[:a0] + dump(px) + s[b0:]
    def row(m):
        e = m.group(2); a = arts.get(e)
        if not a or not a.get("prix"): return m.group(0)
        anc = a.get("ancien", "")
        if anc and num(anc) <= num(a["prix"]): anc = ""
        return '["%s","%s","%s","%s","%s","%s","%s"]' % (m.group(1), e, m.group(3), m.group(4), m.group(5), a["prix"], anc)
    i = s.index("\nvar D={"); j = s.index("\nvar CHIPS")
    s = s[:i] + ROW.sub(row, s[i:j]) + s[j:]
    d = datetime.date.today().strftime("%d/%m/%Y")
    if rel:
        s = re.sub(r"(?:Prix relevés|Relevé|Dernière mise à jour des prix) sur castorama\.fr le \d{2}/\d{2}/\d{4}", "Dernière mise à jour des prix sur castorama.fr le " + d, s)
        base["maj"] = today()
    CATALOGUE.write_text(s, encoding="utf-8")
    save(PRIX, base)
    save(RELEVES, {})
    vus = sum(1 for a in arts.values() if a.get("vu", "") >= (datetime.date.today() - datetime.timedelta(days=7)).isoformat())
    lines = [f"# Mise à jour du {d}", "",
             f"- Prix relevés aujourd'hui : {len(rel)} ({hors} hors catalogue)",
             f"- Prix modifiés : {len(faits)}",
             f"- Mis de côté (à vérifier) : {len(doutes)}",
             f"- Références vues ces 7 derniers jours : {vus} sur {len(refs)}", ""]
    if faits:
        lines += ["## Prix modifiés", ""] + [f"- {e} : {o or '?'}{' (barré ' + oa + ')' if oa else ''} → {n}{' (barré ' + na + ')' if na else ''}" for e, o, oa, n, na in faits] + [""]
    if doutes:
        lines += ["## À vérifier", ""] + [f"- {e} : {why}" for e, why, v in doutes] + [""]
    RAPPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:7]))

# ---------------------------------------------------------------- promos
def promos():
    data = load(PROMOS, {"maj": "", "offres": []})
    t = today(); keep = []
    for o in data["offres"]:
        for k in ("rayon", "titre"):
            if not o.get(k): raise SystemExit(f"offre sans {k} : {o}")
        if o.get("fin") and o["fin"] < t:
            continue
        if o.get("url") and not o["url"].startswith("https://www.castorama.fr/"):
            raise SystemExit(f"lien refusé : {o['url']}")
        keep.append(o)
    data["offres"] = sorted(keep, key=lambda o: (o["rayon"], o.get("fin") or "9999"))
    save(PROMOS, data)
    print(f"{len(keep)} offre(s) en cours dans promos/promos.json")

def sources(n):
    d = load(SOURCES, {"pages": []})
    pages = sorted(d["pages"], key=lambda p: (p.get("lu", ""), d["pages"].index(p)))[:n]
    for p in pages:
        print(p["url"]); p["lu"] = today()
    save(SOURCES, d)

def url(ean, u):
    if not re.match(r"https://www\.castorama\.fr/[^\s]*_CAFR\.prd", u):
        raise SystemExit("adresse refusée")
    d = load(PRIX, {"maj": "", "articles": {}})
    if ean not in d["articles"]:
        raise SystemExit("référence absente du catalogue")
    d["articles"][ean]["url"] = u.split("?")[0]
    save(PRIX, d)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "extraire": extraire(sys.argv[2:])
    elif cmd == "a_relire": a_relire(int(sys.argv[2]) if len(sys.argv) > 2 else 30)
    elif cmd == "appliquer": appliquer()
    elif cmd == "promos": promos()
    elif cmd == "sources": sources(int(sys.argv[2]) if len(sys.argv) > 2 else 12)
    elif cmd == "url": url(sys.argv[2], sys.argv[3])
    else: print(__doc__)
