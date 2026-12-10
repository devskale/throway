#!/usr/bin/env python3
"""check-slugwords.py — Wächter für die kuratierten Listen in
throway/slugid.py (1.68.0).

Die Listen (ADJECTIVES × SCENES × ANIMALS) sind Hand-Kuration im Code —
so wie Docker/petname/friendly-words es halten. Dieses Skript prüft sie
nach jeder Änderung und berichtet den Adressraum:

  1. Import (wirft bei verletzter Invariante: Format ^[a-z]{3,11}$,
     keine Duplikate über alle Listen, Denylist, Mindestgröße).
  2. Optional --dictionary <words_alpha.txt>: jedes Wort muss dort
     vorkommen (fängt Tippfehler), abzüglich KNOWN_COMPOUNDS.
  3. Zählt, Entropie in bit, Stichprobe.

Usage:
    python scripts/check-slugwords.py [--dictionary /path/words_alpha.txt]
                                       [--sample 12]
Exit 0 = grün. Wörterbuch-Download (einmalig, dev only):
    curl -o /tmp/words_alpha.txt https://raw.githubusercontent.com/dwyl/\\
english-words/master/words_alpha.txt
"""
import argparse
import os
import random
import sys
import tempfile

os.environ.setdefault("THROWAWAY_ROOT", tempfile.mkdtemp(prefix="check-slugwords-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from throway import slugid                      # noqa: E402

# Echte Wörter, die dwyl/english-words nicht kennt (Komposita, Tiernamen).
KNOWN_COMPOUNDS = frozenset("""
tidepool clifftop icefield treeline quoll akita guineafowl pufferfish
clownfish blobfish anglerfish pillbug hoverfly
""".split())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dictionary", help="Wörterbuch (ein Wort pro Zeile)")
    ap.add_argument("--sample", type=int, default=12)
    args = ap.parse_args()

    total = 1
    for name, words in slugid.LISTS:
        print(f"{name:10s} {len(words):4d} Wörter")
        total *= len(words)
    print(f"Adressraum: {total:,} = 2^{slugid.bits():.1f} bit")

    rc = 0
    if args.dictionary:
        with open(args.dictionary, encoding="utf-8", errors="ignore") as f:
            d = {ln.strip() for ln in f if ln.strip()}
        for name, words in slugid.LISTS:
            miss = [w for w in words if w not in d and w not in KNOWN_COMPOUNDS]
            if miss:
                print(f"FAIL {name}: nicht im Wörterbuch: {miss}")
                rc = 1
        if not rc:
            print("dictionary: OK (alle Wörter belegt)")
    rng = random.Random(1)
    print("Stichprobe:", ", ".join(slugid.new_id() for _ in range(args.sample)))
    print("check-slugwords:", "OK" if rc == 0 else "FAIL")
    return rc


if __name__ == "__main__":
    sys.exit(main())
