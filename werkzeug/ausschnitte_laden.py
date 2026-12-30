"""Lädt Ausschnitte und Seiten zu den erfassten Stempelabdrucken herunter.

Aufruf (im Ordner, in dem die CSV liegt):
    python ausschnitte_laden.py SA_Stempel_Abdrucke.csv

Ergebnis:
    Ausschnitte/<datei>.jpg   Stempel mit etwas Rand, volle Auflösung
    Seiten/<datei>_seite.jpg  ganze Seite, volle Auflösung (nur wenn --seiten)

Bereits vorhandene Dateien werden übersprungen. Zwischen den Anfragen
wird gewartet, damit der Bildserver der Staatsbibliothek nicht überlastet wird.
Nur Standardbibliothek, keine Installation nötig.
"""
import csv
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PAUSE = 3          # Sekunden zwischen zwei Anfragen
VERSUCHE = 5       # Wiederholungen bei "429 Too Many Requests"
HEADER = {"User-Agent": "SA-Stempel-Erfassung/1.0 (Bachelorarbeit FH Potsdam)"}


def laden(url, ziel):
    if ziel.exists() and ziel.stat().st_size > 0:
        print("vorhanden:", ziel.name)
        return True
    warte = PAUSE
    for versuch in range(1, VERSUCHE + 1):
        try:
            req = urllib.request.Request(url, headers=HEADER)
            with urllib.request.urlopen(req, timeout=120) as r:
                daten = r.read()
            ziel.write_bytes(daten)
            print("geladen:", ziel.name, f"({len(daten) // 1024} KB)")
            time.sleep(PAUSE)
            return True
        except urllib.error.HTTPError as e:
            if e.code == 429 and versuch < VERSUCHE:
                warte *= 2
                print(f"429 – warte {warte} s …")
                time.sleep(warte)
                continue
            print("Fehler", e.code, url)
            return False
        except Exception as e:  # Netzwerkfehler
            print("Fehler", e, url)
            time.sleep(warte)
    return False


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    mit_seiten = "--seiten" in sys.argv
    csv_pfad = Path(args[0] if args else "SA_Stempel_Abdrucke.csv")
    if not csv_pfad.exists():
        sys.exit(f"CSV nicht gefunden: {csv_pfad}")
    basis = csv_pfad.parent
    (basis / "Ausschnitte").mkdir(exist_ok=True)
    if mit_seiten:
        (basis / "Seiten").mkdir(exist_ok=True)

    with csv_pfad.open(encoding="utf-8-sig", newline="") as f:
        zeilen = list(csv.DictReader(f, delimiter=";"))
    print(len(zeilen), "Abdrucke in", csv_pfad.name)

    fehler = 0
    seiten_fertig = set()
    for z in zeilen:
        name = z.get("datei") or z.get("id")
        if z.get("url_ausschnitt"):
            fehler += not laden(z["url_ausschnitt"], basis / "Ausschnitte" / f"{name}.jpg")
        if mit_seiten and z.get("url_seite") and z["url_seite"] not in seiten_fertig:
            seiten_fertig.add(z["url_seite"])
            fehler += not laden(z["url_seite"], basis / "Seiten" / f"{name}_seite.jpg")
    print("Fertig." if not fehler else f"Fertig, {fehler} Datei(en) nicht geladen – Skript einfach noch einmal starten.")


if __name__ == "__main__":
    main()
