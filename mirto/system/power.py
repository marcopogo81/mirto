# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Impedisce la sospensione del computer mentre Mirto è attivo.

* macOS: ``caffeinate -i -m -s -w <pid>`` (si chiude da solo quando Mirto termina).
  **È una richiesta, non una garanzia**: con il coperchio chiuso e a batteria il Mac si
  sospende lo stesso, e il 12/12/2026 l'ha fatto ventinove volte mentre caffeinate teneva le
  sue tre richieste. Chi vuole sapere se ha dormito davvero non lo chiede al sistema: lo
  misura, in ``system/sonno.py``.
* Windows: ``SetThreadExecutionState`` (va chiamato dal thread principale).
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys

log = logging.getLogger(__name__)

_proc: subprocess.Popen | None = None


def prevent_sleep(enable: bool) -> bool:
    global _proc
    try:
        if sys.platform == "darwin":
            if enable and _proc is None:
                _proc = subprocess.Popen(["caffeinate", "-i", "-m", "-s", "-w", str(os.getpid())])
                # **Non si dice «disattivata»: si dice che l'abbiamo chiesto.** La notte fra il
                # 12 e il 13/12/2026 questa riga c'era, caffeinate teneva le sue tre richieste con
                # tanto di «THE CAFFEINATE TOOL IS PREVENTING SLEEP», e il Mac ha dormito ventinove
                # volte col coperchio chiuso e a batteria. Il registro diceva il contrario di quello
                # che stava succedendo, e in un programma di sorveglianza una rassicurazione falsa
                # costa una notte che nessuno ha guardato. Chi vuole sapere com'e' andata davvero
                # guarda system/sonno.py, che non chiede: misura.
                log.info("Chiesto a macOS di non sospendersi. Attenzione: col coperchio chiuso e a "
                         "batteria il Mac si sospende lo stesso")
            elif not enable and _proc is not None:
                _proc.terminate()
                _proc = None
            return True
        if sys.platform.startswith("win"):
            import ctypes  # noqa: PLC0415

            es_continuous, es_system_required = 0x80000000, 0x00000001
            flags = es_continuous | (es_system_required if enable else 0)
            ctypes.windll.kernel32.SetThreadExecutionState(flags)
            return True
    except Exception as exc:
        log.warning("Impossibile gestire la sospensione: %s", exc)
    return False
