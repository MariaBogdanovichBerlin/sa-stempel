# -*- coding: utf-8 -*-
"""
Erzeugt einen IIIF-Manifest (Presentation API 3) für die erfassten Stempelabdrucke.

Eingabe (im Ordner data/ neben diesem Ordner):
  SA_Stempel_Abdrucke.csv  – ein Datensatz je Abdruck (Seite, Bildgröße, Rahmen in Bildpixeln)
  SA_Stempel_Formen.csv    – eine Zeile je Stempelform (Reihenfolge = Reihenfolge im Manifest)
Ausgabe:
  data/SA_Stempel_Manifest.json

Prinzip:
  - Bilder werden nicht kopiert; jede Seite verweist auf den IIIF-Bildserver der Staatsbibliothek zu Berlin.
  - Jede Seite (Canvas) hat die Pixelgröße des Bildes, daher gelten die Rahmen x, y, w, h ohne Umrechnung.
  - Eine Seite mit zwei Stempeln erscheint einmal, mit zwei Rahmen.
  - Die Seiten sind nach Stempelformen geordnet; zusätzlich gibt es je Form einen Eintrag im Inhaltsverzeichnis (structures).
  - Die Annotationen im Manifest sind vereinfachte Kopien für Bildbetrachter (ein Ziel: Rahmen auf der Seite;
    Text als lesbare Notiz). Maßgeblich bleibt data/SA_Stempel_Annotationen.jsonld.

Aufruf (im Ordner, der data/ und werkzeug/ enthält):
  python werkzeug/manifest_erzeugen.py
Nur Standardbibliothek, keine Internetverbindung nötig.
"""
import csv
import html
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

# ---------------------------------------------------------------- Einstellungen
SEITE = "https://mariabogdanovichberlin.github.io/sa-stempel/"
MANIFEST_ID = SEITE + "data/SA_Stempel_Manifest.json"
ANNOTATIONEN_ID = SEITE + "data/SA_Stempel_Annotationen.jsonld"
TITEL = "Stempelabdrucke im Archiv der Sing-Akademie zu Berlin"
DIGITALISATE = "Staatsbibliothek zu Berlin – Preußischer Kulturbesitz"
ERFASSUNG = "Maria Bogdanovich"
LIZENZEN = {"Public Domain Mark 1.0": "http://creativecommons.org/publicdomain/mark/1.0/"}

DATEN = Path(__file__).resolve().parent.parent / "data"
ABDRUCKE = DATEN / "SA_Stempel_Abdrucke.csv"
FORMEN = DATEN / "SA_Stempel_Formen.csv"
AUSGABE = DATEN / "SA_Stempel_Manifest.json"


def ende(text, fehler=False):
    print(text)
    try:
        input("\nEnter drücken zum Schließen …")
    except EOFError:
        pass
    sys.exit(1 if fehler else 0)


def lesen(pfad):
    if not pfad.exists():
        ende("FEHLER: Datei nicht gefunden: " + str(pfad), True)
    with open(pfad, encoding="utf-8-sig", newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in z.items() if k} for z in csv.DictReader(f, delimiter=";")]


def form_schluessel(a):
    """Stempelform eines Abdrucks, so wie sie in SA_Stempel_Formen.csv (Spalte form) steht."""
    st, v = a["stempel"], a["variante"]
    if st == "Sing-Akademie":
        return v[:1]  # "A: Harfe …" -> "A", "B: Lyra …" -> "B"
    if st == "Nicolai, Friedrich":
        art = "Sinfonie" if v.startswith("Sinfonie") else "Trio" if v.startswith("Trio") else ""
        name = next((n for n in ("NICOLAJ", "NICOLIA", "NICOLAI") if n in v), "")
        return (art + " " + name).strip()
    return ""


def sortier_signatur(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def de(text):
    return {"de": [text]}


def link(url, text):
    return '<a href="%s">%s</a>' % (html.escape(url), html.escape(text))


def notiz(a, form):
    """Lesbarer Text der Annotation (HTML, wird von Bildbetrachtern angezeigt)."""
    teile = ["<p><b>%s</b>%s</p>" % (html.escape(a["stempel"]),
                                     " – " + html.escape(a["variante"]) if a["variante"] else "")]
    teile.append("<p>Stempelform: %s</p>" % html.escape(form["form_id"]))
    if a["lesung"]:
        teile.append("<p>Lesung: %s</p>" % html.escape(a["lesung"]))
    besch = []
    for feld, name in (("form", "Form"), ("farbe", "Farbe"), ("technik", "Technik"), ("motiv", "Motiv")):
        if a[feld]:
            besch.append("%s: %s" % (name, a[feld]))
    if a["mm_b"] and a["mm_h"]:
        besch.append("Größe: ca. %s × %s mm" % (a["mm_b"], a["mm_h"]))
    for feld, name in (("lage", "Lage"), ("zustand", "Zustand")):
        if a[feld]:
            besch.append("%s: %s" % (name, a[feld]))
    if besch:
        teile.append("<p>%s</p>" % html.escape("; ".join(besch)))
    bew = []
    if a["sicherheit"]:
        bew.append("Zuordnung: " + a["sicherheit"])
    if a["vergleich"]:
        bew.append("Katalog: " + a["vergleich"])
    if bew:
        teile.append("<p>%s</p>" % html.escape("; ".join(bew)))
    if a["kommentar"]:
        teile.append("<p>Kommentar: %s</p>" % html.escape(a["kommentar"]).replace("\n", "<br>"))
    links = []
    if a["rism_id"]:
        links.append(link("https://rism.online/sources/" + a["rism_id"], "RISM"))
    if a["gnd_besitzer"]:
        links.append(link("https://d-nb.info/gnd/" + a["gnd_besitzer"], "GND Besitzer"))
    if a["gnd_stempel"]:
        links.append(link("https://d-nb.info/gnd/" + a["gnd_stempel"], "GND Stempel"))
    if links:
        teile.append("<p>%s</p>" % " · ".join(links))
    return "".join(teile)


def hauptprogramm():
    try:
        sys.stdout.reconfigure(errors="replace")  # Windows-Konsole: Sonderzeichen nicht abbrechen lassen
    except AttributeError:
        pass
    abdrucke = lesen(ABDRUCKE)
    formen = lesen(FORMEN)
    print("Gelesen: %d Abdrucke, %d Stempelformen" % (len(abdrucke), len(formen)))

    nach_schluessel = {(f["stempel"], f["form"]): f for f in formen}
    rang = {f["form_id"]: i for i, f in enumerate(formen)}

    # 1. Jedem Abdruck seine Stempelform zuordnen
    fehler = []
    for a in abdrucke:
        f = nach_schluessel.get((a["stempel"], form_schluessel(a)))
        if f is None:
            fehler.append("%s (%s | %s)" % (a["datei"], a["stempel"], a["variante"]))
        a["_form"] = f
    if fehler:
        ende("FEHLER: Keine Stempelform gefunden für:\n  " + "\n  ".join(fehler), True)

    # 2. Reihenfolge: nach Form, darin Referenzabdruck zuerst, dann nach Signatur und Seite
    abdrucke.sort(key=lambda a: (rang[a["_form"]["form_id"]],
                                 a["datei"] != a["_form"]["referenzabdruck"],
                                 sortier_signatur(a["signatur"]), int(a["seite_nr"] or 0)))

    # 3. Seiten bilden (eine Seite je Canvas der Staatsbibliothek)
    seiten = OrderedDict()
    for a in abdrucke:
        seiten.setdefault(a["canvas"], []).append(a)

    items, canvas_von = [], {}
    for n, (stabi_canvas, liste) in enumerate(seiten.items(), start=1):
        a0 = liste[0]
        W, H = int(float(a0["bild_w"])), int(float(a0["bild_h"]))
        dienst = a0["url_seite"].split("/full/")[0]
        seite = re.sub(r"\s+", " ", a0["seite"]).strip().lstrip("- ").strip()
        cid = "%s/canvas/%d" % (MANIFEST_ID, n)
        canvas_von[stabi_canvas] = cid
        stempel = "; ".join(OrderedDict.fromkeys(
            a["stempel"] + (" (" + a["_form"]["form"] + ")" if a["_form"]["form"] else "") for a in liste))

        anno = []
        for a in liste:
            x, y, w, h = (int(float(a[k])) for k in ("x", "y", "w", "h"))
            if x < 0 or y < 0 or x + w > W or y + h > H:
                ende("FEHLER: Rahmen außerhalb des Bildes: " + a["datei"], True)
            anno.append({
                "id": "%s/annotation/%s" % (MANIFEST_ID, a["id"]),
                "type": "Annotation",
                "motivation": "commenting",
                "created": a["erfasst"],
                "creator": {"type": "Person", "name": a["bearbeitet"] or ERFASSUNG},
                "body": [
                    {"type": "TextualBody", "purpose": "tagging", "value": a["stempel"], "language": "de"},
                    {"type": "TextualBody", "value": notiz(a, a["_form"]), "format": "text/html", "language": "de"},
                ],
                "target": "%s#xywh=%d,%d,%d,%d" % (cid, x, y, w, h),
            })

        canvas = OrderedDict([
            ("id", cid),
            ("type", "Canvas"),
            ("label", de("%s, %s" % (a0["signatur"], seite))),
            ("width", W),
            ("height", H),
            ("metadata", [
                {"label": de("Stempel"), "value": de(stempel)},
                {"label": de("Signatur"), "value": de(a0["signatur"])},
                {"label": de("Seite"), "value": de(seite)},
                {"label": de("Digitalisat"), "value": de(link(a0["manifest"], "IIIF-Manifest der Staatsbibliothek"))},
            ]),
            ("partOf", [{"id": a0["manifest"], "type": "Manifest"}]),
            ("items", [{
                "id": cid + "/seite",
                "type": "AnnotationPage",
                "items": [{
                    "id": cid + "/seite/bild",
                    "type": "Annotation",
                    "motivation": "painting",
                    "target": cid,
                    "body": {
                        "id": dienst + "/full/full/0/default.jpg",
                        "type": "Image",
                        "format": "image/jpeg",
                        "width": W,
                        "height": H,
                        "service": [{"@id": dienst, "@type": "ImageService2",
                                     "profile": "http://iiif.io/api/image/2/level2.json"}],
                    },
                }],
            }]),
            ("annotations", [{"id": cid + "/stempel", "type": "AnnotationPage", "items": anno}]),
        ])
        if a0["lizenz"] in LIZENZEN:
            canvas["rights"] = LIZENZEN[a0["lizenz"]]
        items.append(canvas)

    # 4. Inhaltsverzeichnis: je Stempelform ein Eintrag mit ihren Seiten
    structures = []
    for f in formen:
        eigene = [a for a in abdrucke if a["_form"] is f]
        if not eigene:
            continue
        cids = list(OrderedDict.fromkeys(canvas_von[a["canvas"]] for a in eigene))
        name = f["stempel"] + (" – " + f["form"] if f["form"] else "")
        structures.append({
            "id": "%s/range/%s" % (MANIFEST_ID, f["form_id"]),
            "type": "Range",
            "label": de("%s (%d)" % (name, len(eigene))),
            "items": [{"id": c, "type": "Canvas"} for c in cids],
        })

    manifest = OrderedDict([
        ("@context", "http://iiif.io/api/presentation/3/context.json"),
        ("id", MANIFEST_ID),
        ("type", "Manifest"),
        ("label", de(TITEL)),
        ("summary", de("%d Abdrucke von %d Stempelformen auf %d Seiten. Bilder: Bildserver der %s (IIIF). "
                       "Rahmen und Beschreibungen: %s." % (len(abdrucke), len(structures), len(items),
                                                           "Staatsbibliothek zu Berlin", ERFASSUNG))),
        ("requiredStatement", {"label": de("Digitalisate"), "value": de(DIGITALISATE)}),
        ("homepage", [{"id": SEITE, "type": "Text", "label": de("Projektseite"), "format": "text/html"}]),
        ("seeAlso", [{"id": ANNOTATIONEN_ID, "type": "Dataset", "label": de("Annotationen (W3C Web Annotation)"),
                      "format": "application/ld+json"}]),
        ("behavior", ["individuals"]),
        ("items", items),
        ("structures", structures),
    ])

    with open(AUSGABE, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print("Geschrieben: %s" % AUSGABE)
    print("  Seiten: %d   Rahmen: %d   Formen im Inhaltsverzeichnis: %d"
          % (len(items), sum(len(c["annotations"][0]["items"]) for c in items), len(structures)))
    print("\nSeiten:")
    for c in items:
        print("  %-3s %-22s %s" % (c["id"].rsplit("/", 1)[1], c["label"]["de"][0], c["metadata"][0]["value"]["de"][0]))
    ende("\nFertig.")


if __name__ == "__main__":
    hauptprogramm()
