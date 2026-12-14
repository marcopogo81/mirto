# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Le regole della finestra «Disegna il recinto», scritte fuori dalla finestra.

Stanno qui e non in ``gui/recinto_ui.py`` per il motivo di sempre: PySide6 non si installa dove
questo codice viene scritto, quindi quello che sta nella finestra non si può provare, e quello che
non si può provare non si sa se funziona. Qui dentro c'è tutto quello che si può sbagliare in
silenzio — la conversione fra i pixel dello schermo e le coordinate del recinto — e c'è una prova
per ognuno.

Il punto delicato è uno solo: **l'immagine non riempie il riquadro**. Una camera 16:9 dentro una
finestra quadrata lascia due bande nere sopra e sotto, e un clic sulla banda nera non è un punto
dell'immagine. Se si normalizzasse sulla misura del *riquadro* invece che su quella dell'*immagine*
il recinto uscirebbe schiacciato e spostato: disegnato sul cancello, applicato al vialetto. Per
questo `riquadro_immagine` esiste e viene usata da tutte e due le conversioni.
"""

from __future__ import annotations

# Due punti più vicini di così, sul disegno a mano libera, sono lo stesso punto: tenerli tutti
# vorrebbe dire salvare qualche migliaio di coordinate per un recinto che ne vale venti.
PASSO_MINIMO = 0.012


def riquadro_immagine(larghezza: int, altezza: int, img_l: int, img_a: int):
    """Dove sta davvero l'immagine dentro il riquadro: ``(x, y, larghezza, altezza)``.

    L'immagine si allarga finché ci sta tutta e resta centrata, come fa Qt con
    ``KeepAspectRatio``: il resto del riquadro è banda vuota, e non è immagine.
    """
    if larghezza <= 0 or altezza <= 0 or img_l <= 0 or img_a <= 0:
        return (0, 0, 0, 0)
    scala = min(larghezza / img_l, altezza / img_a)
    w = int(round(img_l * scala))
    h = int(round(img_a * scala))
    return ((larghezza - w) // 2, (altezza - h) // 2, w, h)


def normalizza(px: float, py: float, riq) -> tuple[float, float]:
    """Punto dello schermo → punto del recinto (0–1), tenuto dentro ai bordi.

    Si taglia invece di rifiutare: chi disegna si porta fuori dall'immagine di continuo, e un
    recinto con dei buchi dove la mano è uscita sarebbe peggio di un recinto che segue il bordo.
    """
    x, y, w, h = riq
    if w <= 0 or h <= 0:
        return (0.0, 0.0)
    nx = (float(px) - x) / w
    ny = (float(py) - y) / h
    return (min(1.0, max(0.0, nx)), min(1.0, max(0.0, ny)))


def a_schermo(nx: float, ny: float, riq) -> tuple[float, float]:
    """Punto del recinto (0–1) → punto dello schermo. L'inverso esatto di `normalizza`."""
    x, y, w, h = riq
    return (x + float(nx) * w, y + float(ny) * h)


def lontano_abbastanza(punto, ultimo, passo: float = PASSO_MINIMO) -> bool:
    """Questo punto va aggiunto al disegno, o è ancora lo stesso di prima?"""
    if ultimo is None:
        return True
    dx = float(punto[0]) - float(ultimo[0])
    dy = float(punto[1]) - float(ultimo[1])
    return (dx * dx + dy * dy) >= passo * passo


def aggiungi(punti, punto, passo: float = PASSO_MINIMO) -> list:
    """Il disegno mentre la mano si muove: lista nuova, col punto in fondo se serve davvero."""
    fuori = list(punti)
    if lontano_abbastanza(punto, fuori[-1] if fuori else None, passo):
        fuori.append((float(punto[0]), float(punto[1])))
    return fuori


def ripulisci(punti, passo: float = PASSO_MINIMO) -> list:
    """Il recinto come va salvato: niente punti doppi, e **niente recinto se non è un recinto**.

    Meno di tre punti torna lista vuota invece di tornare quei due punti: lista vuota è la cosa
    che tutto il resto del programma già sa leggere — *nessun recinto, guarda tutto* — mentre due
    punti sarebbero un recinto che non chiude niente e che nessuno sa cosa debba fare.
    """
    fuori: list = []
    for p in punti or []:
        try:
            punto = (float(p[0]), float(p[1]))
        except (TypeError, IndexError, ValueError):
            continue
        if lontano_abbastanza(punto, fuori[-1] if fuori else None, passo):
            fuori.append(punto)
    # il primo e l'ultimo punto si toccano: il poligono si chiude da sé, il doppione no
    if len(fuori) > 1 and not lontano_abbastanza(fuori[0], fuori[-1], passo):
        fuori.pop()
    from ..detection import recinto as R  # noqa: PLC0415

    return fuori if len(fuori) >= R.MINIMO_PUNTI else []
