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

from PySide6.QtCore import QRect, Qt, Signal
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
        self.sta_disegnando = False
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
    def mousePressEvent(self, event):  # noqa: N802 (nome Qt)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        # si ricomincia da capo: un secondo giro sopra il primo sarebbe due recinti in uno
        self.sta_disegnando = True
        self.punti = [self._punto(event.position().toPoint())]
        self.update()

    def mouseMoveEvent(self, event):  # noqa: N802 (nome Qt)
        if not self.sta_disegnando:
            return
        self.punti = P.aggiungi(self.punti, self._punto(event.position().toPoint()))
        self.update()

    def mouseReleaseEvent(self, event):  # noqa: N802 (nome Qt)
        if not self.sta_disegnando:
            return
        self.sta_disegnando = False
        self.punti = P.ripulisci(self.punti)
        self.update()
        self.cambiato.emit()

    def cancella(self) -> None:
        self.punti = []
        self.sta_disegnando = False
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
        if len(self.punti) < 2:
            return
        strada = QPainterPath()
        primo = P.a_schermo(*self.punti[0], (x, y, w, h))
        strada.moveTo(*primo)
        for nx, ny in self.punti[1:]:
            strada.lineTo(*P.a_schermo(nx, ny, (x, y, w, h)))
        strada.closeSubpath()
        if R.valido(self.punti) and not self.sta_disegnando:
            # tutto il resto dell'immagine si scurisce: il recinto è il buco nell'ombra
            ombra = QPainterPath()
            ombra.addRect(QRect(x, y, w, h))
            p.fillPath(ombra.subtracted(strada), QColor(0, 0, 0, 150))
        p.setPen(QPen(QColor(T.ARMED), 2))
        p.drawPath(strada)


class RecintoDialog(QDialog):
    """«Disegna il recinto»: immagine, disegno, e due pulsanti che dicono cosa succede."""

    def __init__(self, nome: str, immagine, punti, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_('Recinto di {nome}', nome=nome))
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(QLabel(_("<b style='font-size:15px'>{escape}</b>", escape=html.escape(nome))))
        spiega = QLabel(_('Tieni premuto e traccia il giro della parte da sorvegliare. Fuori dal recinto Mirto non guarda: niente movimento, niente riconoscimento, niente avvisi. <b>La registrazione non cambia</b>: i filmati e le clip contengono sempre tutta l\'inquadratura.'))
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
        if R.valido(self.tela.punti):
            self.stato.setText(_('Recinto disegnato. Fuori da lì Mirto non guarda.'))
            self.stato.setStyleSheet(f"color:{T.ARMED}; font-size:12px;")
        else:
            self.stato.setText(_('Nessun recinto: Mirto guarda tutta l\'inquadratura.'))
            self.stato.setStyleSheet(f"color:{T.MUTED}; font-size:12px;")

    def punti(self) -> list:
        return P.ripulisci(self.tela.punti)
