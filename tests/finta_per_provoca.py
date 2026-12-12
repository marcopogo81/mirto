# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Un modulo finto che esiste **solo per essere mutato** da `tools/provoca.py`.

Il nome non comincia per `test_`, quindi la scoperta automatica non lo raccoglie e questa prova non
gira mai nella suite: la lancia solo `provoca.py`, con il bersaglio `tests.finta_per_provoca.FintaTest`
(`unittest` sa eseguire un percorso puntato anche su un modulo che la scoperta ignora).

**Perché esiste.** La prima stesura del guardiano di `provoca.py` faceva mutare un file vero —
`mirto/actions/node_cameras.py` — con un bersaglio vero. La sera del 12/12 quel giro ha lasciato il
file **mutato sul disco**, con dentro un `if False:`, e per cinque minuti ho creduto di avere
riprodotto un difetto di Mirto che non esisteva: misuravo codice guastato da me. *Un attrezzo che
muta un file vero e non lo ripristina trasforma ogni misura successiva in una bugia.*

Qui il peggio che può capitare è che resti mutato questo file, che nessuno importa e che non prova
niente di Mirto.
"""

from __future__ import annotations

import unittest

# Il valore che `provoca.py` muta. Due cifre della stessa lunghezza di proposito: è la trappola del
# bytecode del 12/12 (Python valida il `.pyc` su data e dimensione, e `10` e `11` sono lunghi uguali),
# quindi mutarlo prova anche che la cache viene svuotata attorno a ogni corsa.
SOGLIA = 10

# Una riga che si può cambiare senza cambiare il comportamento: serve a provare che lo strumento
# denuncia una mutazione **sopravvissuta**, cioè una prova che non prova quello che dice.
NOTA = "una nota che non conta"


class FintaTest(unittest.TestCase):
    """Verde finché `SOGLIA` vale dieci. Non prova niente di Mirto: prova lo strumento."""

    def test_la_soglia_e_dieci(self):
        self.assertEqual(SOGLIA, 10)
