# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Il recinto: la parte di immagine che interessa davvero.

Marco, 14/12/2026: *«io ho messo la cam ma voglio monitorare solo una parte, altre parti non
servono, quindi devo poter disegnare un recinto sull'immagine. Il filmato finale contiene tutto,
logicamente»*.

Tre scelte, sue:

* **poligono a mano libera**, non un rettangolo: un vialetto o un cancello storto non stanno in un
  rettangolo senza portarsi dentro mezza strada;
* **basta che tocchi**: una persona conta se il suo riquadro sfiora il recinto, anche solo con un
  piede o con una spalla. È la regola che non perde niente;
* **vale anche per il movimento**, non solo per l'AI: quello che si muove fuori non sveglia
  nemmeno il riconoscimento, così i rami e le auto in strada smettono di costare CPU.

**Il recinto non tocca la registrazione.** Il video registrato e le clip degli eventi contengono
sempre l'inquadratura intera: il recinto dice dove *guardare*, non cosa *tenere*.

I punti sono in coordinate **normalizzate** (0–1), non in pixel: così un recinto disegnato su
un'anteprima piccola vale sul fotogramma a piena risoluzione, continua a valere se la camera cambia
risoluzione, e si confronta con i riquadri del rilevatore senza conversioni in mezzo. È la stessa
scelta già fatta per `ignore_zones` del rilevatore di movimento.
"""

from __future__ import annotations

MINIMO_PUNTI = 3


def valido(punti) -> bool:
    """C'è un recinto? Meno di tre punti non chiude niente, e **nessun recinto vuol dire guarda tutto**.

    È la regola che rende la cosa innocua: chi non disegna niente non perde niente, e un recinto
    rotto o mezzo cancellato non acceca la camera — la riporta a com'era prima.
    """
    try:
        return len(punti) >= MINIMO_PUNTI and all(len(p) == 2 for p in punti)
    except TypeError:
        return False


def _dentro(x: float, y: float, punti) -> bool:
    """Il punto sta dentro il poligono? Conteggio degli attraversamenti verso destra."""
    dentro = False
    n = len(punti)
    for i in range(n):
        x1, y1 = punti[i]
        x2, y2 = punti[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            taglio = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < taglio:
                dentro = not dentro
    return dentro


def _verso(ax, ay, bx, by, cx, cy) -> float:
    """Da che parte gira la terna. Zero = allineati."""
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _si_incrociano(a, b, c, d) -> bool:
    """I due segmenti si tagliano? Casi allineati compresi: qui «toccarsi» conta."""
    d1 = _verso(*c, *d, *a)
    d2 = _verso(*c, *d, *b)
    d3 = _verso(*a, *b, *c)
    d4 = _verso(*a, *b, *d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return True
    # allineati: basta che il punto cada dentro l'altro segmento
    for (px, py), (q, r) in (((a), (c, d)), ((b), (c, d)), ((c), (a, b)), ((d), (a, b))):
        if abs(_verso(*q, *r, px, py)) < 1e-12 \
                and min(q[0], r[0]) <= px <= max(q[0], r[0]) \
                and min(q[1], r[1]) <= py <= max(q[1], r[1]):
            return True
    return False


def tocca(box, punti) -> bool:
    """Il riquadro tocca il recinto? ``box`` è ``(x1, y1, x2, y2)`` normalizzato.

    *Basta che tocchi*, scelta di Marco: una persona mezza dentro e mezza fuori è dentro. Quindi
    si risponde sì in tutti e tre i modi in cui due figure possono incontrarsi, e vanno controllati
    tutti e tre perché uno solo ne perde due:

    * un angolo del riquadro dentro al recinto (la persona entra nel recinto);
    * un vertice del recinto dentro al riquadro (**il recinto è tutto dentro la persona**: succede
      quando il recinto è piccolo e lontano, e nessun angolo del riquadro cade dentro);
    * due lati che si incrociano (le due figure si attraversano senza che nessun vertice dell'una
      stia dentro l'altra — una croce).

    Senza recinto si risponde sempre sì: vedi `valido`.
    """
    if not valido(punti):
        return True
    x1, y1, x2, y2 = (float(v) for v in box)
    x1, x2 = min(x1, x2), max(x1, x2)
    y1, y2 = min(y1, y2), max(y1, y2)
    angoli = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    if any(_dentro(x, y, punti) for x, y in angoli):
        return True
    if any(x1 <= float(px) <= x2 and y1 <= float(py) <= y2 for px, py in punti):
        return True
    lati_box = [(angoli[i], angoli[(i + 1) % 4]) for i in range(4)]
    n = len(punti)
    for i in range(n):
        a = (float(punti[i][0]), float(punti[i][1]))
        b = (float(punti[(i + 1) % n][0]), float(punti[(i + 1) % n][1]))
        if any(_si_incrociano(a, b, c, d) for c, d in lati_box):
            return True
    return False


def maschera(punti, larghezza: int, altezza: int):
    """Maschera 0/255 della parte da guardare, della misura chiesta. ``None`` se non c'è recinto.

    Serve al rilevatore di movimento, che lavora su un'immagine rimpicciolita: si disegna il
    poligono alla **sua** misura invece di scalare una maschera già fatta, così il bordo resta
    netto anche su 320 pixel di larghezza.
    """
    if not valido(punti) or larghezza <= 0 or altezza <= 0:
        return None
    import cv2  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    m = np.zeros((int(altezza), int(larghezza)), np.uint8)
    poly = np.array([[int(round(float(x) * larghezza)), int(round(float(y) * altezza))]
                     for x, y in punti], np.int32)
    cv2.fillPoly(m, [poly], 255)
    return m


def tocca_pixel(box, punti, larghezza: int, altezza: int) -> bool:
    """Come `tocca`, ma il riquadro arriva in **pixel**: è così che lo dà il rilevatore.

    La conversione sta qui e non nel chiamante perché è l'unico posto dove le due misure si
    incontrano, e due posti che convertono la stessa cosa finiscono per non andare d'accordo.
    """
    if not valido(punti):
        return True
    if larghezza <= 0 or altezza <= 0:
        return True
    x1, y1, x2, y2 = box
    return tocca((x1 / larghezza, y1 / altezza, x2 / larghezza, y2 / altezza), punti)
