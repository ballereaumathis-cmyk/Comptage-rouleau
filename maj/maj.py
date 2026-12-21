#!/usr/bin/env python3
"""Mise à jour quotidienne du site Outils rayon.

Usage (depuis la racine du dépôt) :
  python3 maj/maj.py catalogue CHEMIN/index.html   recopie le catalogue tenu à jour dans le dépôt Mproject
  python3 maj/maj.py ops                           reprend dans promos/promos.json les offres « En ce moment » du catalogue
  python3 maj/maj.py promos                        vérifie promos/promos.json et retire les offres finies

Dans promos/promos.json, les offres « source": "catalogue" » sont réécrites par « ops » ;
celles « source": "releve" » (autres rayons) sont tenues par la tâche quotidienne.

Les prix du catalogue ne sont pas relevés ici : ils viennent du dépôt Mproject,
mis à jour chaque matin par sa propre tâche (règles de prix strictes).
"""
import json, re, sys, datetime, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "catalogue" / "index.html"
PROMOS = ROOT / "promos" / "promos.json"

BRAND = '<span class="brand">Osons Casto · GoodHome</span>'
MENU = '<a class="brand" href="../" style="text-decoration:none">← Menu</a>'
CNT = '<small id="cnt0"></small></div>'
NOTE = ('<small id="cnt0"></small></div><p class="g" style="margin:0 0 8px;font-size:12px;color:var(--mut)">'
        'Outil non officiel · prix relevés sur castorama.fr, à vérifier en magasin.</p>')

def catalogue(src):
    s = pathlib.Path(src).read_text(encoding="utf-8")
    for need in ("var PX={", "var D={", "var OPS=[", BRAND, CNT):
        if need not in s:
            raise SystemExit(f"catalogue source inattendu : « {need} » introuvable, rien n'est copié")
    if s.count(BRAND) != 1 or s.count(CNT) != 1:
        raise SystemExit("catalogue source inattendu (en-tête en double), rien n'est copié")
    s = s.replace(BRAND, MENU).replace(CNT, NOTE)
    if "Osons Casto" in s:
        raise SystemExit("la mention « Osons Casto » est encore présente, rien n'est copié")
    old = CATALOGUE.read_text(encoding="utf-8") if CATALOGUE.exists() else ""
    if old == s:
        print("catalogue : inchangé"); return
    CATALOGUE.write_text(s, encoding="utf-8")
    m = re.search(r"Relevé sur castorama\.fr le (\d{2}/\d{2}/\d{4})", s)
    print("catalogue : recopié" + (f" (relevé du {m.group(1)})" if m else ""))

def js_to_json(t):
    out, i, n = [], 0, len(t)
    while i < n:
        c = t[i]
        if c == '"':
            j = i + 1
            while t[j] != '"':
                j += 2 if t[j] == "\\" else 1
            out.append(t[i:j + 1]); i = j + 1
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (t[j].isalnum() or t[j] == "_"): j += 1
            word = t[i:j]
            k = j
            while k < n and t[k] in " \t\n": k += 1
            out.append(f'"{word}"' if k < n and t[k] == ":" else word); i = j
        else:
            out.append(c); i += 1
    return json.loads("".join(out))

CARTES = {"c": "C-Casto", "m": "C-Casto Max", "p": "Casto Pro"}

def rayon_of(o):
    t = (o.get("t", "") + " " + o.get("sm", "")).lower()
    if "cuisine" in t: return "Cuisine"
    if "placard" in t: return "Rangement"
    if re.search(r"\bsol\b|dalle|lame|parquet|carrelage|faïence", t): return "Sol"
    return "Salle de bain" if o.get("g") == "ba" else "Tous rayons"

def ops():
    s = CATALOGUE.read_text(encoding="utf-8")
    i = s.index("var OPS=[") + len("var OPS=")
    j = s.index("];", i) + 1
    lst = js_to_json(s[i:j])
    off = []
    for o in lst:
        off.append({"source": "catalogue", "rayon": rayon_of(o), "remise": o.get("big", ""),
                    "titre": o.get("t", ""), "detail": o.get("d") or (o.get("sm", "")[:1].upper() + o.get("sm", "")[1:]),
                    "conditions": o.get("fine", ""), "cartes": " · ".join(CARTES[c] for c in o.get("cards", []) if c in CARTES),
                    "debut": o.get("s", ""), "fin": o.get("e", ""),
                    "url": o.get("ext", "") if str(o.get("ext", "")).startswith("https://www.castorama.fr/") else "",
                    "lien": ("../catalogue/" + o["go"]) if str(o.get("go", "")).startswith("#") else "",
                    "lien_texte": o.get("gl", "")})
    data = json.loads(PROMOS.read_text(encoding="utf-8"))
    data["offres"] = off + [o for o in data["offres"] if o.get("source") != "catalogue"]
    m = re.search(r"Relevé sur castorama\.fr le (\d{2})/(\d{2})/(\d{4})", s)
    if m: data["maj_catalogue"] = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    PROMOS.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"ops : {len(off)} offre(s) reprises du catalogue")

def promos():
    data = json.loads(PROMOS.read_text(encoding="utf-8"))
    t = datetime.date.today().isoformat(); keep = []
    for o in data["offres"]:
        for k in ("rayon", "titre"):
            if not o.get(k): raise SystemExit(f"offre sans {k} : {o}")
        for k in ("debut", "fin"):
            if o.get(k) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", o[k]):
                raise SystemExit(f"date {k} mal écrite : {o}")
        if o.get("fin") and o["fin"] < t:
            continue
        if o.get("source") not in ("catalogue", "releve"):
            raise SystemExit(f"source manquante (catalogue ou releve) : {o}")
        if o.get("url") and not o["url"].startswith("https://www.castorama.fr/"):
            raise SystemExit(f"lien refusé : {o['url']}")
        keep.append(o)
    data["offres"] = sorted(keep, key=lambda o: (o["rayon"], o.get("fin") or "9999"))
    PROMOS.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"promos : {len(keep)} offre(s) en cours")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "catalogue" and len(sys.argv) > 2: catalogue(sys.argv[2])
    elif cmd == "ops": ops()
    elif cmd == "promos": promos()
    else: print(__doc__)
