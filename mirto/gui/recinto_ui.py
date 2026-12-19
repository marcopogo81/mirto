# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Finestra «Disegna il recinto»: si tiene premuto e si traccia il giro sull'immagine.

Marco, 14/12/2026: *«io ho messo la cam ma voglio monitorare solo una parte della cam, altre parti
non servono, quindi devo poter disegnare un recinto sull'immagine. Il filmato finale contiene tutto,
logicamente»*. Tre scelte sue: poligono **a mano libera**, basta che la persona **tocchi** il
recinto, e il recinto vale **anche per il movimento**, non solo per l'AI.

Qui dentro c'è solo il disegno. Le regole — dove sta l'immagine dentro al riquadro, cosa è un punto
nuovo e cosa è la stessa mano ferma, quando un giro è un recinto e quando non lo è — stanno in
``actions/pannello_recinto.py``, dove si possono provare senza Qt. Questo file non decide niente:
raccoglie i punti e li passa.

La parte fuori dal recinto si vede **scura**, non nascosta: serve capire al volo cosa resta fuori,
ma serve anche vederlo, perché il video registrato continua a contenere tutto.
"""

from __future__ import annotations

import html

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import theme as T
from ..actions import pannello_recinto as P
from ..detection import recinto as R
from ..i18n import _


class TelaRecinto(QWidget):
    """L'immagine della camera su cui si disegna."""

    # la finestra deve sapere quando il disegno cambia, e non può accorgersene da sé: il mouse si
    # alza *qui*, sulla tela, e un `mouseReleaseEvent` sulla finestra non lo vedrebbe mai
    cambiato = Signal()

    def __init__(self, immagine, punti, parent=None):
        super().__init__(parent)
        self.pix = QPixmap.fromImage(immagine) if immagine is not None else QPixmap()
        self.punti = [(float(x), float(y)) for x, y in (punti or [])]
        self.preso = None          # quale vertice ha in mano il mouse adesso
        self.setMinimumSize(480, 320)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(False)

    # --- dove sta l'immagine ------------------------------------------------
    def riquadro(self):
        if self.pix.isNull():
            return (0, 0, 0, 0)
        return P.riquadro_immagine(self.width(), self.height(), self.pix.width(), self.pix.height())

    def _punto(self, pos):
        return P.normalizza(pos.x(), pos.y(), self.riquadro())

    # --- la mano ------------------------------------------------------------
    #
    # Quattro gesti e basta, perché siano ricordabili senza istruzioni:
    #   clic sul vuoto          -> un vertice nuovo in fondo
    #   trascina un vertice     -> lo sposta
    #   trascina un lato        -> ci infila un vertice e lo porta con sé
    #   tasto destro su un vertice -> lo toglie
    #
    # Il 15/12 questa tela si disegnava a mano libera. Marco, provandola: «il disegno è quasi
    # impossibile da fare in quanto i vertici non si possono modificare, deve essere una cosa
    # semplice ma funzionale». Un tratto a mano libera o viene giusto al primo colpo o si rifà da
    # capo, e lascia centinaia di punti che non si possono né vedere né afferrare.

    def _punti_schermo(self):
        riq = self.riquadro()
        return [P.a_schermo(nx, ny, riq) for nx, ny in self.punti]

    def mousePressEvent(self, event):  # noqa: N802 (nome Qt)
        pos = event.position().toPoint()
        schermo = self._punti_schermo()
        if event.button() == Qt.MouseButton.RightButton:
            quale = P.maniglia_vicina(schermo, (pos.x(), pos.y()))
            if quale is not None:
                self.punti = P.togli(self.punti, quale)
                self.update()
                self.cambiato.emit()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        x, y, w, h = self.riquadro()
        if w <= 0 or h <= 0:
            return
        quale = P.maniglia_vicina(schermo, (pos.x(), pos.y()))
        if quale is None:
            dove = P.lato_vicino(schermo, (pos.x(), pos.y()))
            if dove is not None:
                self.punti = P.inserisci(self.punti, dove, self._punto(pos))
                quale = dove
            else:
                self.punti = P.aggiungi(self.punti, self._punto(pos))
                quale = len(self.punti) - 1
        self.preso = quale
        self.update()
        self.cambiato.emit()

    def mouseMoveEvent(self, event):  # noqa: N802 (nome Qt)
        if self.preso is None:
            return
        self.punti = P.sposta(self.punti, self.preso, self._punto(event.position().toPoint()))
        self.update()

    def mouseReleaseEvent(self, event):  # noqa: N802 (nome Qt)
        if self.preso is None:
            return
        self.preso = None
        self.update()
        self.cambiato.emit()

    def togli_ultimo(self) -> None:
        """Il passo indietro: via l'ultimo vertice messo.

        Sotto i tre `P.togli` non toglie più -- un recinto di due punti non è un recinto -- quindi
        qui si svuota del tutto, che è la cosa che chi preme «indietro» si aspetta: tornare a non
        avere recinto, non restare con due punti che non vogliono dire niente.
        """
        self.punti = [] if len(self.punti) <= R.MINIMO_PUNTI else P.togli(self.punti, len(self.punti) - 1)
        self.preso = None
        self.update()
        self.cambiato.emit()

    def cancella(self) -> None:
        self.punti = []
        self.preso = None
        self.update()
        self.cambiato.emit()

    # --- il disegno ---------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 (nome Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#0B0F14"))
        x, y, w, h = self.riquadro()
        if w <= 0 or h <= 0:
            p.setPen(QColor(T.MUTED))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       _('Questa camera non sta dando immagini in questo momento.'))
            return
        p.drawPixmap(QRect(x, y, w, h), self.pix)
        riq = (x, y, w, h)
        schermo = [P.a_schermo(nx, ny, riq) for nx, ny in self.punti]
        if not schermo:
            self._scritte(p, schermo, riq)
        if schermo:
            if len(schermo) >= 2:
                strada = QPainterPath()
                strada.moveTo(*schermo[0])
                for sx, sy in schermo[1:]:
                    strada.lineTo(sx, sy)
                strada.closeSubpath()
                if R.valido(self.punti):
                    # tutto il resto dell'immagine si scurisce: il recinto è il buco nell'ombra.
                    # Scuro e non nascosto, perché serve vedere cosa resta fuori: il video
                    # registrato continua a contenerlo.
                    ombra = QPainterPath()
                    ombra.addRect(QRect(x, y, w, h))
                    p.fillPath(ombra.subtracted(strada), QColor(0, 0, 0, 150))
                p.setPen(QPen(QColor(T.ARMED), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(strada)
            # Le maniglie **si devono vedere**: un vertice che non si vede non si sa di poterlo
            # prendere, ed è il motivo per cui la versione a mano libera era inutilizzabile.
            for i, (sx, sy) in enumerate(schermo):
                preso = (i == self.preso)
                p.setPen(QPen(QColor("#0B0F14"), 2))
                p.setBrush(QColor("#FFFFFF") if preso else QColor(T.ARMED))
                r = 7.0 if preso else 5.0
                p.drawEllipse(QPointF(sx, sy), r, r)
            # I mezzi dei lati, piccoli e sbiaditi: dicono dove si può infilare un punto nuovo
            # senza pretendere di essere vertici veri.
            if len(schermo) >= 2:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 110))
                for i, (sx, sy) in enumerate(schermo):
                    ax, ay = schermo[(i + 1) % len(schermo)]
                    p.drawEllipse(QPointF((sx + ax) / 2, (sy + ay) / 2), 2.5, 2.5)
        self._scritte(p, schermo, riq)

    def _scritte(self, p, schermo, riq) -> None:
        """Da che parte guarda, scritto **nell'immagine**.

        Marco, 17/12: «devi dare dei messaggi chiari». Aveva disegnato un recinto al contrario
        senza accorgersene, e aveva ragione lui: lo scuro non dice da che parte: si può leggere
        come «questa è la parte evidenziata» tanto quanto il contrario. Una scritta dentro e una
        fuori non si leggono in due modi.
        """
        x, y, w, h = riq
        if not R.valido(self.punti):
            self._etichetta(p, (x + w / 2, y + h / 2), _('Mirto guarda tutta l\'inquadratura'),
                            QColor(T.ARMED), centrata=True)
            return
        dentro = P.posto_dentro(schermo)
        if dentro is not None:
            self._etichetta(p, dentro, _('Mirto guarda qui'), QColor(T.ARMED), centrata=True)
        fuori = P.posto_fuori(schermo, riq)
        if fuori is not None:
            self._etichetta(p, fuori, _('qui non guarda'), QColor("#C9D4E0"))

    def _etichetta(self, p, dove, testo: str, colore, centrata: bool = False) -> None:
        """Scritta leggibile sopra a qualunque immagine: targhetta scura dietro, mai testo nudo.

        Una scritta senza targhetta sparisce sopra a un muro chiaro, ed è proprio sopra alle
        immagini che non si controllano che deve restare leggibile.
        """
        p.setPen(Qt.PenStyle.NoPen)
        font = p.font()
        font.setPointSizeF(12.0 if centrata else 10.5)
        font.setBold(centrata)
        p.setFont(font)
        larghezza = p.fontMetrics().horizontalAdvance(testo)
        altezza = p.fontMetrics().height()
        px = dove[0] - larghezza / 2 if centrata else dove[0] - larghezza
        py = dove[1] - altezza / 2
        # **La targhetta si riporta dentro all'immagine.** Il posto di fuori è un angolo qualsiasi
        # dei quattro, e ancorare sempre a destra manda la scritta oltre il bordo quando l'angolo è
        # a sinistra: il 17/12, su un disegno di prova, «qui non guarda» si leggeva «da».
        x, y, w, h = self.riquadro()
        px = min(max(px, x + 10), x + w - larghezza - 10)
        py = min(max(py, y + 8), y + h - altezza - 8)
        p.setBrush(QColor(11, 15, 20, 205))
        p.drawRoundedRect(QRectF(px - 8, py - 3, larghezza + 16, altezza + 6), 6, 6)
        p.setPen(QPen(colore))
        p.drawText(QRectF(px, py, larghezza, altezza),
                   int(Qt.AlignmentFlag.AlignCenter), testo)




class RecintoDialog(QDialog):
    """«Disegna il recinto»: immagine, disegno, e due pulsanti che dicono cosa succede."""

    def __init__(self, nome: str, immagine, punti, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_('Recinto di {nome}', nome=nome))
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(QLabel(_("<b style='font-size:15px'>{escape}</b>", escape=html.escape(nome))))
        spiega = QLabel(_('<b>Clicca sull\'immagine</b> per mettere i punti del recinto. <b>Trascina un punto</b> per spostarlo, <b>trascina un lato</b> per aggiungerne uno in mezzo, <b>tasto destro su un punto</b> per toglierlo. Fuori dal recinto Mirto non guarda: niente movimento, niente riconoscimento, niente avvisi. <b>La registrazione non cambia</b>: i filmati e le clip contengono sempre tutta l\'inquadratura.'))
        spiega.setWordWrap(True)
        spiega.setStyleSheet(f"color:{T.MUTED}; font-size:12px;")
        lay.addWidget(spiega)

        self.tela = TelaRecinto(immagine, punti)
        self.tela.cambiato.connect(self._mostra_stato)
        lay.addWidget(self.tela, 1)

        self.stato = QLabel()
        self.stato.setWordWrap(True)
        self.stato.setStyleSheet("font-size:12px;")
        lay.addWidget(self.stato)

        riga = QHBoxLayout()
        self.indietro_btn = QPushButton(_('Togli l\'ultimo punto'))
        self.indietro_btn.setToolTip(_('Un passo indietro mentre disegni'))
        self.indietro_btn.clicked.connect(self.tela.togli_ultimo)
        riga.addWidget(self.indietro_btn)
        self.cancella_btn = QPushButton(_('Togli il recinto'))
        self.cancella_btn.setToolTip(_('Senza recinto Mirto torna a guardare tutta l\'inquadratura'))
        self.cancella_btn.clicked.connect(self._cancella)
        riga.addWidget(self.cancella_btn)
        riga.addStretch(1)
        bottoni = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = bottoni.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(_("Salva"))
        ok.setStyleSheet(f"QPushButton {{ background:{T.ARMED}; color:#FFFFFF; font-weight:600; }}")
        bottoni.button(QDialogButtonBox.StandardButton.Cancel).setText(_("Annulla"))
        bottoni.accepted.connect(self.accept)
        bottoni.rejected.connect(self.reject)
        riga.addWidget(bottoni)
        lay.addLayout(riga)
        self.resize(820, 620)
        self._mostra_stato()

    def _cancella(self) -> None:
        self.tela.cancella()

    def _mostra_stato(self) -> None:
        n = len(self.tela.punti)
        self.indietro_btn.setEnabled(n > 0)
        self.cancella_btn.setEnabled(n > 0)
        if R.valido(self.tela.punti):
            self.stato.setText(_('Recinto di {n} punti. Fuori da lì Mirto non guarda.', n=n))
            self.stato.setStyleSheet(f"color:{T.ARMED}; font-size:12px;")
        elif n:
            # **Si dice quanti ne mancano**, non «non è valido»: chi ha messo due punti e vede il
            # disegno sparire al salvataggio non ha modo di indovinare che il minimo è tre.
            self.stato.setText(_('Servono almeno tre punti per chiudere un recinto: finora ne hai {n}.', n=n))
            self.stato.setStyleSheet(f"color:{T.MUTED}; font-size:12px;")
        else:
            self.stato.setText(_('Nessun recinto: Mirto guarda tutta l\'inquadratura.'))
            self.stato.setStyleSheet(f"color:{T.MUTED}; font-size:12px;")

    def punti(self) -> list:
        return P.ripulisci(self.tela.punti)
