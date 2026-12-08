# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Guida utente dentro l'app e riquadri d'aiuto delle Impostazioni.

* ``GuideDialog``: mostra ``GUIDA_UTENTE.md`` e si apre direttamente al capitolo richiesto;
  i collegamenti interni (``#4-configurare-telegram``) portano al capitolo, quelli web si aprono
  nel browser.
* ``help_box``: riquadro "Come fare" con i passi essenziali, uno per riga, e il collegamento
  "Apri la guida" alla sezione che li spiega per intero.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from . import theme as T
from ..i18n import _, get_language


GUIDE_FILES = {"it": "GUIDA_UTENTE.md", "en": "USER_GUIDE.md"}


def guide_path(lang: str | None = None) -> Path | None:
    """Guida nella lingua dell'interfaccia (GUIDA_UTENTE.md, USER_GUIDE.md…) accanto al programma
    (cartella del progetto o pacchetto PyInstaller); se manca, quella italiana."""
    roots = [Path(__file__).resolve().parents[2]]
    if getattr(sys, "_MEIPASS", None):
        roots.insert(0, Path(sys._MEIPASS))
    names = [GUIDE_FILES.get(lang or get_language(), ""), GUIDE_FILES["it"]]
    for name in filter(None, names):
        for root in roots:
            p = root / name
            if p.exists():
                return p
    return None


def slug(text: str) -> str:
    """Come GitHub: "4. Configurare Telegram" → "4-configurare-telegram"."""
    s = text.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    return re.sub(r"\s", "-", s)


class GuideDialog(QDialog):
    def __init__(self, parent=None, heading: str = ""):
        super().__init__(parent)
        self.setWindowTitle(_('Guida utente – Mirto'))
        self.resize(860, 760)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 10)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._link)
        self.view.setStyleSheet(f"QTextBrowser {{ background:{T.PANEL}; color:{T.TEXT}; border:none; "
                                f"border-radius:10px; padding:18px; font-size:{T.SIZE_BODY}px; }}")
        lay.addWidget(self.view, 1)
        row = QHBoxLayout()
        top = QPushButton(_("Indice"))
        top.clicked.connect(lambda: self.go(_("Indice")))
        close = QPushButton(_("Chiudi"))
        close.clicked.connect(self.accept)
        row.addWidget(top)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
        path = guide_path()
        if path:
            self.view.setMarkdown(path.read_text(encoding="utf-8"))
        else:
            self.view.setMarkdown(_('# Guida non trovata\n\nIl file della guida non è accanto al programma.'))
        self._headings = self._collect_headings()
        if heading:
            self.go(heading)

    def _collect_headings(self) -> dict[str, int]:
        out: dict[str, int] = {}
        block = self.view.document().begin()
        while block.isValid():
            if block.blockFormat().headingLevel() > 0:
                text = block.text().strip()
                out.setdefault(text, block.position())
                out.setdefault(slug(text), block.position())
            block = block.next()
        return out

    def go(self, heading: str) -> bool:
        """Porta in cima alla finestra il capitolo ``heading`` (testo del titolo o suo "slug")."""
        pos = self._headings.get(heading.strip()) or self._headings.get(slug(heading))
        if pos is None:  # titolo che inizia così (es. "10. SMS")
            pos = next((p for t, p in self._headings.items() if t.startswith(heading.strip())), None)
        num = re.match(r"\d+[a-z]*\.", heading.strip())
        if pos is None and num:  # stesso numero di capitolo (guida in un'altra lingua)
            pos = next((p for t, p in self._headings.items() if t.startswith(num.group(0) + " ")), None)
        if pos is None:
            return False
        cur = QTextCursor(self.view.document())
        cur.setPosition(pos)
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())  # così il titolo finisce in alto e non in fondo
        self.view.setTextCursor(cur)
        self.view.ensureCursorVisible()
        return True

    def _link(self, url: QUrl) -> None:
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
        elif url.fragment():
            self.go(url.fragment())


def open_guide(parent=None, heading: str = "") -> None:
    GuideDialog(parent, heading).exec()


def scorre(scheda):
    """La scheda dentro un'area che **scorre**, invece di schiacciare quello che non ci sta.

    **Il difetto che questa riga toglie, e perché si vedeva dappertutto.** Una scheda più alta della
    finestra non veniva tagliata né mandata a scorrere: Qt, quando lo spazio è meno del minimo del
    layout, distribuisce il poco che c'è e i widget si **sovrappongono**. Nelle categorie di *AI* le
    righe di spunte finivano una sull'altra; nei riquadri «Come fare» ogni riga si vedeva a metà,
    tagliata orizzontalmente in mezzo alle lettere; in *SmartHome* una riga alta 22 pixel ne
    riceveva 10. Marco, 6/12: *«hai di nuovo, e sottolineo di nuovo, perso gli stili»* — e non erano
    gli stili: era la finestra che non aveva abbastanza altezza e nessuno glielo diceva.

    Si vede solo **aprendo la finestra**, perché dipende dall'altezza che Qt concede: un difetto di
    disposizione non lascia tracce in nessuna prova che non disegni davvero. Per questo è tornato
    più volte, e per questo la correzione non è «accorciare i testi» — che aiuta ma rimanda — ma
    togliere la condizione: **una pagina che non ci sta scorre**. Da qui in poi, qualunque cosa ci
    si metta dentro, nessuna riga può più finire sopra un'altra.

    `setWidgetResizable(True)` tiene la pagina larga quanto l'area: senza, resterebbe larga quanto
    il suo minimo e comparirebbe anche una barra orizzontale che non serve a niente.
    """
    from PySide6.QtWidgets import QScrollArea  # noqa: PLC0415

    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    # **Deve essere invisibile.** Un'area che scorre porta con sé una cornice e un fondo suoi, e la
    # scheda che ci finisce dentro cambierebbe colore rispetto a tutte le altre: la finestra
    # diventerebbe un insieme di pezzi invece di una cosa sola. Qui l'area non deve aggiungere
    # niente a quello che si vede — solo togliere il caso in cui non ci sta.
    area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    area.viewport().setAutoFillBackground(False)
    scheda.setAutoFillBackground(False)
    area.setWidget(scheda)
    return area


def spiega(modulo, campo, testo: str) -> None:
    """Attacca la spiegazione **al campo che riguarda**, come suggerimento, e alla sua etichetta.

    Marco, 6/12: *«la guida forse occupa troppe righe e andrebbe gestita con tooltip sulle label, e
    al fondo pagina solo un rimando»*. Ha ragione su una cosa che si vedeva ma non si diceva: il
    riquadro «Come fare» spiegava **cinque** cose a chi ne stava cercando **una**, e per farlo si
    prendeva un terzo della pagina — la parte che non si guarda mai schiacciava quella che si usa
    ogni giorno.

    Un suggerimento invece arriva quando serve, accanto alla cosa di cui parla, e non costa una riga
    a nessuno. Quello che resta in fondo è il rimando alla guida, per chi vuole la storia intera.

    Si mette su tutti e due — campo ed etichetta — perché nessuno sa quale dei due sfiorerà: su una
    riga di modulo la parola sta a sinistra e la casella a destra, e il mouse passa dove capita.
    """
    campo.setToolTip(testo)
    etichetta = modulo.labelForField(campo) if modulo is not None else None
    if etichetta is not None:
        etichetta.setToolTip(testo)


def spiega_le_etichette(modulo) -> int:
    """Ogni etichetta dice quello che dice il suo campo. Restituisce quante ne ha sistemate.

    Aprendo la finestra si scopre una cosa che cambia il lavoro: **i campi i suggerimenti ce li
    hanno già**. «Avvia Mirto all'accesso» dice da sempre *«riparte da solo quando accendi il
    computer»*, e il riquadro «Come fare» lo ripeteva con altre parole, prendendosi una riga. Il
    riquadro non stava spiegando cose che mancavano: stava **ripetendo**.

    Quindi la regola non è «scrivi i suggerimenti», è: *quello che un campo spiega, lo spiega anche
    la sua etichetta*. Una riga per pagina invece di una per campo, e nessun testo nuovo da tenere
    allineato a quello che c'era.

    Sulle righe fatte da una spunta nuda — dove la domanda sta tutta nell'etichetta (25/10) — è
    proprio l'etichetta la cosa che si sfiora, e senza questa funzione il suggerimento non lo
    vedrebbe mai nessuno.
    """
    from PySide6.QtWidgets import QFormLayout  # noqa: PLC0415

    if not isinstance(modulo, QFormLayout):
        return 0
    quante = 0
    for riga in range(modulo.rowCount()):
        voce = modulo.itemAt(riga, QFormLayout.ItemRole.FieldRole)
        campo = voce.widget() if voce is not None else None
        etichetta = modulo.labelForField(campo) if campo is not None else None
        if campo is not None and etichetta is not None and campo.toolTip() and not etichetta.toolTip():
            etichetta.setToolTip(campo.toolTip())
            quante += 1
    return quante


def aiuto_in_fondo(scheda):
    """Sposta il riquadro «Come fare» in fondo alla scheda, lasciando tutto il resto com'è.

    In cima distrae: chi apre Impostazioni cerca un interruttore, non una lezione, e si ritrova dieci
    righe di spiegazione prima di qualunque cosa. In fondo resta a disposizione di chi la vuole.
    Chiesto da Marco il 21/10. Funziona anche quando la scheda è dentro un QScrollArea.
    """
    from PySide6.QtWidgets import QFormLayout  # noqa: PLC0415

    box = scheda.findChild(QFrame, "helpBox")
    if box is not None:
        lay = box.parent().layout() if box.parent() else None
        if lay is not None and lay.indexOf(box) != -1:
            lay.removeWidget(box)
            # **Un modulo ha due colonne, e `addWidget` ne sceglie una.** `QFormLayout.addRow(w)`
            # mette il riquadro **a cavallo** delle due colonne, che è come era stato scritto; qui lo
            # si toglieva e lo si rimetteva con `addWidget`, che su un modulo vuol dire «mettilo nella
            # colonna dei campi». Risultato: il riquadro finiva stretto nella metà destra, il testo
            # andava a capo il doppio, la pagina diventava più alta di quanto ci stesse — e lì
            # cominciava lo schiacciamento che si vedeva su tutte le schede (6/12).
            if isinstance(lay, QFormLayout):
                lay.addRow(box)
            else:
                lay.addWidget(box)
    return scheda


def guide_link(heading: str, parent_dialog=None) -> QLabel:
    """Solo il collegamento alla guida, senza il riquadro dei passi.

    Marco, 27/10, guardando la scheda Azioni: *«togli il box come fare, mantieni solo il link alla
    guida»*. E aveva ragione lì: da quando in cima c'è il riassunto delle tipologie, i tre passi del
    riquadro ripetevano con altre parole quello che si era appena letto — e due spiegazioni della
    stessa cosa nella stessa schermata non sono il doppio della chiarezza, sono il dubbio di non aver
    capito la prima. Dove il riquadro è l'unica spiegazione resta dov'è.
    """
    link = QLabel(_("<a href='#' style='color:{info}; text-decoration:none;'>📖 Guida completa: {heading} →</a>",
                    info=T.INFO, heading=heading))
    link.setTextFormat(Qt.TextFormat.RichText)
    link.setCursor(Qt.CursorShape.PointingHandCursor)
    link.setStyleSheet("background:transparent; border:none;")
    link.linkActivated.connect(lambda _h: open_guide(parent_dialog or link.window(), heading))
    return link


def help_box(steps: list[str], heading: str, parent_dialog=None, title: str | None = None,
             piccolo: bool = False) -> QFrame:
    """Riquadro con i passi essenziali (uno per riga, numerati) e il link alla guida completa.

    ``piccolo`` rimpicciolisce il testo di un paio di punti: serve nelle schede dove sotto c'è un
    elenco che deve respirare, e l'aiuto — che si legge una volta — si stava prendendo lo spazio di
    quello che si guarda ogni giorno (SmartHome, 14/11).
    """
    # **Piccolo di serie, da oggi.** Marco, 6/12: *«la guida in fondo devi farla piccola, deve
    # essere contenuta per lo spazio orizzontale»*. Era al corpo del testo normale, cioè della stessa
    # taglia delle cose che si usano tutti i giorni — e una spiegazione che si legge una volta non
    # deve pesare come un interruttore che si preme ogni giorno. `piccolo=False` resta per chi ne
    # avesse bisogno, ma non lo usa nessuno.
    corpo = T.SIZE_SMALL - 1 if piccolo else T.SIZE_SMALL
    box = QFrame()
    box.setObjectName("helpBox")
    # **Non si prende tutta la larghezza.** Un riquadro largo 950 pixel con dentro cinque righe di
    # testo è un muro: l'occhio non sa dove tornare a capo, e la riga diventa più lunga di quanto si
    # legga comodamente. Il tetto è anche una difesa: finché la pagina non scorreva, un riquadro che
    # si allargava mandava a capo di meno ma spingeva in larghezza la finestra intera.
    box.setMaximumWidth(760)
    box.setStyleSheet(f"#helpBox {{ background:#1E2938; border:1px solid {T.LINE}; "
                      f"border-left:4px solid {T.INFO}; border-radius:8px; }}")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(14, 10, 14, 10)
    lay.setSpacing(6)
    head = QLabel(title or _('Come fare'))
    head.setStyleSheet(f"font-weight:700; color:{T.TEXT}; background:transparent; border:none; "
                       f"font-size:{corpo + 1}px;")
    lay.addWidget(head)
    for i, step in enumerate(steps, 1):
        row = QHBoxLayout()
        row.setSpacing(8)
        num = QLabel(f"{i}.")
        num.setFixedWidth(18)
        num.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        num.setStyleSheet(f"color:{T.INFO}; font-weight:700; background:transparent; border:none; "
                          f"font-size:{corpo}px;")
        text = QLabel(step)
        text.setWordWrap(True)
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setStyleSheet(f"color:{T.TEXT}; background:transparent; border:none; font-size:{corpo}px;")
        row.addWidget(num, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(text, 1)
        lay.addLayout(row)
    link = QLabel(_("<a href='#' style='color:{info}; text-decoration:none;'>📖 Guida completa: {heading} →</a>", info=T.INFO, heading=heading))
    link.setTextFormat(Qt.TextFormat.RichText)
    link.setCursor(Qt.CursorShape.PointingHandCursor)
    link.setStyleSheet("background:transparent; border:none; margin-top:4px;")
    link.linkActivated.connect(lambda _h: open_guide(parent_dialog or box.window(), heading))
    lay.addWidget(link)
    return box
