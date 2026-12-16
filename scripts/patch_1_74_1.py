#!/usr/bin/env python3
"""1.74.1 — Client-Abbruch mid-Stream ist kein Server-Fehler (StoreServer.handle_error).

Jeder Anker muss exakt 1x vorkommen; das Ergebnis wird im Speicher
kompiliert, bevor geschrieben wird (CODING_RULES Edit-Disziplin).
Ausfuehren:  python3 scripts/patch_1_74_1.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch import apply  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

apply(os.path.join(HERE, "store.py"), [
    ("import socket\nimport zipfile\n",
     "import socket\nimport sys\nimport zipfile\n",
     "import sys"),
    ('''    request_queue_size = 128


if __name__ == "__main__":
''',
     '''    request_queue_size = 128

    def handle_error(self, request, client_address):
        """1.74.1: Ein Client, der mitten im Stream aufgibt (Browser-Seek,
        Tab zu, Download abgebrochen), ist kein Server-Fehler — kein
        Traceback ins Journal (Retro 1.74.0: drei Sekunden nach dem Deploy
        fuellte ein Video-Abort 20 Zeilen; Inline-Video macht Abbrueche
        zur Routine, und das Journal ist das Health-Signal). ConnectionError
        = genau ConnectionResetError / BrokenPipeError /
        ConnectionAbortedError. Alles andere bleibt laut."""
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
''',
     "StoreServer.handle_error"),
    ('VERSION = "1.74.0"\n', 'VERSION = "1.74.1"\n', "VERSION"),
])
print("1.74.1: gepatcht")
