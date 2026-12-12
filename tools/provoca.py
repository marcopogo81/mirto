#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Provoca una mutazione per volta e pretende di vedere la prova diventare rossa.

Una prova non si crede finché non si è vista fallire: è la regola di casa, e finora la applicavo a
mano, riscrivendo ogni volta tre righe di shell. Il 12/12/2026 quelle tre righe mi hanno mentito due
volte in mezz'ora, in due modi diversi, e **nessuno dei due si vedeva dall'uscita**:

1. **Lanciavo le prove con un filtro che non le selezionava.** Una prova nuova era rossa dal primo
   istante, e io ho provocato mutazioni per mezz'ora leggendo «22 passed» di altre prove. Un filtro
   che non seleziona niente non è una verifica permissiva: è una verifica che non esiste.
2. **`250` e `900` sono lunghi uguali.** Ripristinando il file nello stesso secondo della mutazione,
   Python ha riusato il bytecode **mutato**: valida il `.pyc` su data e dimensione, e le due erano
   identiche. La suite ha detto verde su codice mutato e rosso su codice sano, nello stesso giro.

Da qui i quattro controlli che questo strumento fa e che una riga di shell non fa:

* **il bersaglio deve selezionare qualcosa**, e dice quante prove sono;
* **verde prima**, altrimenti si ferma: su una prova già rossa una mutazione non dimostra niente;
* **la cache del bytecode si svuota attorno a ogni corsa**, prima e dopo;
* **si stampa l'elenco intero** delle prove cadute, non la prima (cap. 34: un nome solo nasconde
  quanto è sicuro), e il file si ripristina in un `finally` (cap. 38).

Uso::

    python tools/provoca.py tests/test_actions.py::DiagnosiNodoTest mirto/actions/diagnosi.py \\
        -m "RITARDO_ROTTO = 1000 => RITARDO_ROTTO = 5000" \\
        -m "dillo(ERRORE => dillo(AVVISO"

Il bersaglio è un percorso di pytest — un file o un ``file::Classe`` — **non** un filtro ``-k``
scritto a mano: è il filtro che il 12/12 ha guardato altrove. Il file mutato può essere qualunque
cosa, anche un copione di shell: la sostituzione è testuale e deve corrispondere **una volta sola**.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
CADUTA = re.compile(r"^FAILED ([^\s:]+(?:::[^\s:]+)*)", re.M)
QUANTE = re.compile(r"(\d+) (?:passed|failed|error)")


def svuota_la_cache(radice: Path) -> None:
    """Via tutti i ``__pycache__``.

    Non è prudenza: è la correzione di un difetto visto. Python valida il bytecode su (data,
    dimensione) del sorgente, quindi una mutazione della stessa lunghezza ripristinata nello stesso
    secondo lascia in giro un `.pyc` che non corrisponde a nessuno dei due file.
    """
    for c in radice.rglob("__pycache__"):
        shutil.rmtree(c, ignore_errors=True)


def corri(bersaglio: str) -> tuple[int, int, list[str], str]:
    """Lancia pytest sul bersaglio. Torna (raccolte, codice, prove cadute, uscita intera)."""
    svuota_la_cache(RADICE)
    res = subprocess.run([sys.executable, "-m", "pytest", "-q", bersaglio],
                         capture_output=True, text=True, cwd=RADICE)
    svuota_la_cache(RADICE)
    fuori = res.stdout + res.stderr
    raccolte = sum(int(n) for n in QUANTE.findall(fuori))
    return raccolte, res.returncode, CADUTA.findall(fuori), fuori


def una_mutazione(percorso: Path, vecchio: str, nuovo: str, bersaglio: str) -> bool:
    """Mette la mutazione, lancia, ripristina. Vero se la prova è caduta — cioè se vale qualcosa."""
    testo = percorso.read_text(encoding="utf-8")
    if testo.count(vecchio) != 1:
        print(f"  ✗ il testo da mutare compare {testo.count(vecchio)} volte, ne serve una sola")
        return False
    try:
        percorso.write_text(testo.replace(vecchio, nuovo, 1), encoding="utf-8")
        _, codice, cadute, fuori = corri(bersaglio)
        if codice == 0:
            print("  ✗ VERDE con la mutazione dentro: questa prova non prova quello che dice")
            return False
        print(f"  ✓ rossa · {len(cadute)} prove cadute:")
        for nome in cadute:
            print(f"      {nome}")
        if not cadute:
            print("    (nessun FAILED nell'uscita: guardare a mano)\n" + fuori[-800:])
        return True
    finally:
        percorso.write_text(testo, encoding="utf-8")
        svuota_la_cache(RADICE)


def main(argomenti=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bersaglio", help="percorso pytest: file oppure file::Classe (non un filtro -k)")
    p.add_argument("file", help="il file da mutare")
    p.add_argument("-m", "--mutazione", action="append", required=True, metavar="VECCHIO => NUOVO",
                   help="la sostituzione da provocare; ripetibile, una per volta")
    a = p.parse_args(argomenti)

    if "-k" in a.bersaglio or " " in a.bersaglio:
        print("Il bersaglio è un percorso pytest, non un filtro: è il filtro che il 12/12 ha "
              "guardato altrove.")
        return 2
    percorso = Path(a.file)
    if not percorso.is_absolute():
        percorso = RADICE / percorso
    if not percorso.is_file():
        print(f"Non trovo {percorso}")
        return 2

    print(f"Prima di tutto: {a.bersaglio} è verde?")
    raccolte, codice, cadute, fuori = corri(a.bersaglio)
    if raccolte == 0:
        print("  ✗ il bersaglio non seleziona nessuna prova. Una verifica che non gira non esiste.")
        return 2
    if codice != 0:
        print(f"  ✗ già rossa prima di mutare ({len(cadute)} cadute). Su una prova rossa una "
              f"mutazione non dimostra niente — prima si capisce perché:")
        for nome in cadute:
            print(f"      {nome}")
        return 2
    print(f"  ✓ verde, {raccolte} prove\n")

    buone = 0
    for grezza in a.mutazione:
        if "=>" not in grezza:
            print(f"✗ mutazione senza «=>»: {grezza}")
            continue
        vecchio, nuovo = (pezzo.strip() for pezzo in grezza.split("=>", 1))
        print(f"• {vecchio[:70]}  →  {nuovo[:70]}")
        buone += una_mutazione(percorso, vecchio, nuovo, a.bersaglio)

    quante = len(a.mutazione)
    print(f"\n{buone}/{quante} mutazioni viste rosse.")
    return 0 if buone == quante else 1


if __name__ == "__main__":
    raise SystemExit(main())
