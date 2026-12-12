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

**Gira con `unittest`, che è il corridore del progetto.** La prima stesura usava `pytest`, e la sera
del 12/12 la CI è diventata rossa per quello: `pytest` non è una dipendenza di Mirto — esiste nel
container dove scrivo e non dove girano le prove, che installano `requirements.txt` e lanciano
`unittest`. Uno strumento che parla una lingua che il progetto non parla è uno strumento che funziona
solo dove l'ho scritto, e le sue stesse prove non potevano nemmeno partire.

Uso::

    python tools/provoca.py tests.test_actions.DiagnosiNodoTest mirto/actions/diagnosi.py \\
        -m "RITARDO_ROTTO = 1000 => RITARDO_ROTTO = 5000" \\
        -m "dillo(ERRORE => dillo(AVVISO"

Il bersaglio è quello che si passa a `python -m unittest`: un modulo, una classe, un metodo —
**non** un filtro scritto a mano, che è lo strumento con cui il 12/12 mi sono mentito. Il file mutato
può essere qualunque cosa, anche un copione di shell: la sostituzione è testuale e deve corrispondere
**una volta sola**.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
CADUTA = re.compile(r"^(?:FAIL|ERROR): (\S+)(?: \(([^)]+)\))?", re.M)
QUANTE = re.compile(r"^Ran (\d+) tests?", re.M)


def svuota_la_cache(radice: Path) -> None:
    """Via tutti i ``__pycache__``.

    Non è prudenza: è la correzione di un difetto visto. Python valida il bytecode su (data,
    dimensione) del sorgente, quindi una mutazione della stessa lunghezza ripristinata nello stesso
    secondo lascia in giro un `.pyc` che non corrisponde a nessuno dei due file.
    """
    for c in radice.rglob("__pycache__"):
        shutil.rmtree(c, ignore_errors=True)


def corri(bersaglio: str) -> tuple[int, int, list[str], str]:
    """Lancia le prove sul bersaglio. Torna (raccolte, codice, prove cadute, uscita intera)."""
    svuota_la_cache(RADICE)
    res = subprocess.run([sys.executable, "-m", "unittest", *bersaglio.split()],
                         capture_output=True, text=True, cwd=RADICE)
    svuota_la_cache(RADICE)
    # unittest scrive il riassunto su stderr: senza, «Ran N tests» non si trova e il bersaglio
    # sembrerebbe vuoto — cioè la stessa bugia che questo strumento esiste per non raccontare.
    fuori = res.stdout + res.stderr
    quante = QUANTE.search(fuori)
    # `unittest` scrive «FAIL: nome (percorso.completo.nome)»: la parentesi contiene già il metodo,
    # quindi si preferisce quella e il nome nudo serve solo se la parentesi non c'è.
    cadute = [dove or nome for nome, dove in CADUTA.findall(fuori)]
    return (int(quante.group(1)) if quante else 0), res.returncode, cadute, fuori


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
            print("    (nessun FAIL nell'uscita: guardare a mano)\n" + fuori[-800:])
        return True
    finally:
        percorso.write_text(testo, encoding="utf-8")
        svuota_la_cache(RADICE)
        # **Ripristinare non è aver ripristinato.** La sera del 12/12 un giro di questo strumento ha
        # lasciato `mirto/actions/node_cameras.py` mutato sul disco, e per cinque minuti ho creduto
        # di avere riprodotto un difetto di Mirto che non esisteva: misuravo codice guastato da me.
        # Un attrezzo che muta e non rimette trasforma ogni misura successiva in una bugia, e la
        # bugia non si vede — il file sembra solo sbagliato. Quindi si rilegge e si grida.
        if percorso.read_text(encoding="utf-8") != testo:
            print(f"\n  !!! NON RIPRISTINATO: {percorso}")
            print("      Il file è rimasto mutato. Rimettilo a mano prima di qualunque altra misura:")
            print(f"      git checkout -- {percorso.relative_to(RADICE)}")
            raise SystemExit(3)


def main(argomenti=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bersaglio", help="quello che si passa a unittest: modulo, classe o metodo")
    p.add_argument("file", help="il file da mutare")
    p.add_argument("-m", "--mutazione", action="append", required=True, metavar="VECCHIO => NUOVO",
                   help="la sostituzione da provocare; ripetibile, una per volta")
    a = p.parse_args(argomenti)

    if a.bersaglio.startswith("-") or "::" in a.bersaglio or "/" in a.bersaglio:
        print("Il bersaglio e quello che si passa a unittest (tests.test_x.ClasseTest), non un "
              "filtro ne un percorso: e il filtro che il 12/12 ha guardato altrove.")
        return 2
    percorso = Path(a.file)
    if not percorso.is_absolute():
        percorso = RADICE / percorso
    if not percorso.is_file():
        print(f"Non trovo {percorso}")
        return 2

    print(f"Prima di tutto: {a.bersaglio} è verde?")
    raccolte, codice, cadute, fuori = corri(a.bersaglio)
    # **Un bersaglio che non esiste non è una prova rossa, e `unittest` lo racconta come tale.**
    # Davanti a una classe o a un modulo che non trova, il caricatore **fabbrica** una prova finta
    # (`unittest.loader._FailedTest`) e la fa fallire: «Ran 1 test», «FAILED». Senza questa riga lo
    # strumento scriveva «già rossa prima di mutare» e mandava a cercare un difetto nel codice —
    # cioè esattamente la bugia che esiste per non raccontare. L'ha trovato la sua stessa prova.
    if any("_FailedTest" in c for c in cadute):
        print("  ✗ il bersaglio non seleziona nessuna prova: il corridore non lo trova o non riesce "
              "a importarlo. Una verifica che non gira non esiste.")
        for nome in cadute:
            print(f"      {nome}")
        print("    (quello che il corridore ha detto:)\n" + "\n".join(
            f"      {r}" for r in fuori.strip().splitlines()[-6:]))
        return 2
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
