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

# Due punti più vicini di così sono lo stesso punto: cliccare due volte senza spostarsi non deve
# lasciare un vertice doppio sotto a quello che si vede, impossibile da afferrare e da togliere.
PASSO_MINIMO = 0.012

# Quanto vicino bisogna cliccare, **in pixel dello schermo**, per prendere un vertice o un lato.
# In pixel e non in coordinate del recinto perché il dito e il mouse lavorano sullo schermo: su
# un'immagine 16:9 lo stesso numero normalizzato sarebbe un'ellisse, più largo che alto, e un
# vertice si prenderebbe più facilmente di fianco che di sopra.
RAGGIO_MANIGLIA = 11.0
RAGGIO_LATO = 8.0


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
    """Un punto in fondo al recinto, se non è dove c'è già quello di prima."""
    fuori = list(punti)
    if lontano_abbastanza(punto, fuori[-1] if fuori else None, passo):
        fuori.append((float(punto[0]), float(punto[1])))
    return fuori


# --- afferrare quello che si vede ------------------------------------------------------------
#
# Tutte e tre le funzioni qui sotto lavorano su punti **dello schermo**, non del recinto: chi
# clicca mira a quello che vede, e la distanza che conta è quella fra il cursore e il disegno.


def maniglia_vicina(punti_schermo, punto, raggio: float = RAGGIO_MANIGLIA):
    """Quale vertice si sta afferrando, o None. A parità di distanza vince **l'ultimo disegnato**.

    L'ultimo e non il primo: due vertici sovrapposti si separano trascinando quello di sopra, che
    è quello che si vede; se si prendesse quello di sotto il disegno non si muoverebbe e sembrerebbe
    rotto.
    """
    migliore, distanza = None, raggio * raggio
    for i, (x, y) in enumerate(punti_schermo):
        dx, dy = float(punto[0]) - x, float(punto[1]) - y
        d = dx * dx + dy * dy
        if d <= distanza:
            migliore, distanza = i, d
    return migliore


def distanza_da_segmento(punto, a, b) -> float:
    """Quanto dista il punto dal segmento a-b (non dalla retta: i capi contano)."""
    px, py = float(punto[0]), float(punto[1])
    ax, ay, bx, by = float(a[0]), float(a[1]), float(b[0]), float(b[1])
    vx, vy = bx - ax, by - ay
    lungo = vx * vx + vy * vy
    if lungo <= 0:
        return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / lungo))
    return ((px - ax - t * vx) ** 2 + (py - ay - t * vy) ** 2) ** 0.5


def lato_vicino(punti_schermo, punto, raggio: float = RAGGIO_LATO):
    """Su quale lato si sta cliccando, o None. Il numero è **dove andrebbe infilato** il punto nuovo.

    Il recinto è chiuso, quindi l'ultimo lato è quello che torna al primo vertice: senza, l'unico
    lato che non si potrebbe mai spezzare sarebbe proprio quello che chiude il giro.
    """
    punti = list(punti_schermo)
    if len(punti) < 2:
        return None
    migliore, distanza = None, float(raggio)
    for i in range(len(punti)):
        d = distanza_da_segmento(punto, punti[i], punti[(i + 1) % len(punti)])
        if d <= distanza:
            migliore, distanza = i + 1, d
    return migliore


def sposta(punti, indice: int, punto) -> list:
    """Il vertice ``indice`` va dove dice ``punto``. Un indice che non c'è lascia tutto com'è."""
    fuori = list(punti)
    if 0 <= indice < len(fuori):
        fuori[indice] = (float(punto[0]), float(punto[1]))
    return fuori


def inserisci(punti, indice: int, punto) -> list:
    """Un vertice nuovo in mezzo, al posto ``indice``."""
    fuori = list(punti)
    fuori.insert(max(0, min(indice, len(fuori))), (float(punto[0]), float(punto[1])))
    return fuori


def togli(punti, indice: int) -> list:
    """Via un vertice. **Sotto i tre non si toglie più**: un recinto di due punti non è un recinto,
    e sparirebbe senza che chi lo sta modificando abbia chiesto di toglierlo."""
    from ..detection import recinto as R  # noqa: PLC0415

    fuori = list(punti)
    if 0 <= indice < len(fuori) and len(fuori) > R.MINIMO_PUNTI:
        fuori.pop(indice)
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


# --- dove scrivere da che parte guarda ---------------------------------------------------------
#
# Marco, 17/12, dopo aver disegnato un recinto al contrario senza accorgersene: *«devi dare dei
# messaggi chiari»*. La parte fuori dal recinto si scurisce, ma lo scuro non dice **da che parte**:
# si può leggere come «questa è la parte che guardo, evidenziata» tanto quanto il contrario. Quindi
# la risposta va scritta nell'immagine, una scritta dentro e una fuori, e per scriverle serve
# sapere dove ci stanno. Sono due conti puri, e si possono provare.


def posto_dentro(punti_schermo, passo: int = 12):
    """Un punto **dentro** al poligono dove si può scrivere, o None.

    Non il baricentro: il baricentro di un poligono a L o a mezzaluna cade **fuori**, e la scritta
    «Mirto guarda qui» finirebbe nella parte che Mirto non guarda — cioè direbbe esattamente il
    contrario di quello che deve dire. Si setaccia invece l'interno e si tiene il punto più lontano
    da ogni bordo, che è anche quello dove una scritta sta più comoda.
    """
    from ..detection import recinto as R  # noqa: PLC0415

    punti = [(float(x), float(y)) for x, y in punti_schermo]
    if len(punti) < R.MINIMO_PUNTI:
        return None
    xs = [p[0] for p in punti]
    ys = [p[1] for p in punti]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    migliore, lontananza = None, -1.0
    for i in range(passo + 1):
        for j in range(passo + 1):
            x = x0 + (x1 - x0) * i / passo
            y = y0 + (y1 - y0) * j / passo
            if not R._dentro(x, y, punti):
                continue
            d = min(distanza_da_segmento((x, y), punti[k], punti[(k + 1) % len(punti)])
                    for k in range(len(punti)))
            if d > lontananza:
                migliore, lontananza = (x, y), d
    return migliore


def posto_fuori(punti_schermo, riq, margine: float = 14.0):
    """Un angolo del riquadro che sta **fuori** dal poligono, o None se il recinto li copre tutti.

    Un angolo e non un posto qualsiasi: la scritta «qui non guarda» deve stare dove non copre la
    scena, e gli angoli sono il posto che si guarda per ultimo.
    """
    from ..detection import recinto as R  # noqa: PLC0415

    punti = [(float(x), float(y)) for x, y in punti_schermo]
    x, y, w, h = riq
    if w <= 0 or h <= 0 or len(punti) < R.MINIMO_PUNTI:
        return None
    for ax, ay in ((x + margine, y + h - margine), (x + w - margine, y + h - margine),
                   (x + margine, y + margine), (x + w - margine, y + margine)):
        if not R._dentro(ax, ay, punti):
            return (ax, ay)
    return None
