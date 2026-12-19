# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""La scheda «SmartHome»: il broker di casa, e i dispositivi che ci si trovano dentro.

**La forma è quella della scheda Nodi, e non è un vezzo.** Pulsantone in cima che cerca, elenco a
sinistra in schede, dettaglio del selezionato a destra. Chi ha già abbinato un nodo sa già come si
usa questa, e chi impara qui sa già usare quella. Il 14/11 l'avevo inventata diversa — una tabella
tutta mia — e Marco l'ha fermata: *«guarda come è strutturata come layout, non ti inventare cose
nuove ogni volta»*. Aveva ragione due volte: una perché l'utente non deve imparare due dialetti, e
una perché una forma già fatta si scrive in meno tempo di una nuova.

**La regola che decide il resto: non si configura, si riconosce.** È lo stesso patto dei nodi. Qui
dentro non si scrive mai un «argomento MQTT» come primo passo: si preme un pulsante, e quello che
c'è in casa compare col suo nome e il suo stato, che si muove sotto gli occhi.

**La scheda guarda, non possiede.** Il collegamento vive nel nucleo (``Domotica``), e questa scheda
mostra quello che il nucleo **sta già** facendo. All'apertura non riparte da «non collegato»: era il
difetto del 14/11, con il riquadro *Sistema* che elencava i dispositivi e la scheda che diceva di
non aver trovato niente.

**Il filo.** I cambiamenti arrivano dal filo che legge dal broker: passano da un segnale Qt, come
gli avvisi dei nodi.
"""

from __future__ import annotations

import html
import logging

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import theme as T
from .cards import CardList, primary_button
from ..actions.smarthome import SCONOSCIUTA, Domotica
from ..i18n import _

log = logging.getLogger(__name__)


class _Ponte(QObject):
    cambiato = Signal()


class SchedaSmartHome(QWidget):
    """La scheda delle impostazioni. ``valori()`` dà quello che va salvato nella configurazione."""

    def __init__(self, cfg, secrets, campo_password: QLineEdit, parent=None, domotica=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.secrets = secrets
        self.password = campo_password
        # La domotica vive nel nucleo, non qui: questa scheda la configura e la guarda, non la
        # possiede. Se ne possedesse una sua, chiudendo la finestra sparirebbe.
        self.domotica = domotica if domotica is not None else Domotica(cfg, secrets)
        self._ponte = _Ponte()
        self._ponte.cambiato.connect(self._ridisegna)
        self._scelti: list[str] = []          # identificativi, nello stesso ordine delle schede
        dati = cfg.get("smarthome") or {}
        self._adottati = list(dati.get("adopted") or [])

        fuori = QVBoxLayout(self)
        fuori.setSpacing(6)
        self.acceso = QCheckBox(_('Usa la domotica di casa (MQTT)'))
        self.acceso.setChecked(bool(dati.get("enabled")))
        fuori.addWidget(self.acceso)

        # **Tutto il resto sta sotto la spunta.** Marco, 19/12: «voglio che al click della checkbox
        # "usa la domotica" venga mostrato il resto dell'interfaccia». Prima la scheda si apriva con
        # broker, pulsante di ricerca, elenchi e spiegazioni tutti in vista anche a chi la domotica
        # non la usa -- cioè quasi tutti: una pagina piena di roba da configurare che chiede di
        # essere capita prima di poter dire «non mi serve».
        self.resto = QWidget()
        dentro = QVBoxLayout(self.resto)
        dentro.setContentsMargins(0, 0, 0, 0)
        dentro.setSpacing(6)
        dentro.addWidget(self._riga_del_broker(dati))
        self.cerca_btn = primary_button(_('  Cerca i dispositivi di casa'))
        self.cerca_btn.setIcon(T.icon("wifi", "#FFFFFF", 20))
        self.cerca_btn.clicked.connect(self.collega)
        dentro.addWidget(self.cerca_btn)
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        dentro.addWidget(self.stato)
        dentro.addLayout(self._corpo(), 1)
        dentro.addWidget(self._racconto(dati))
        dentro.addWidget(self._pronto())
        fuori.addWidget(self.resto, 1)
        fuori.addStretch(0)

        self.acceso.toggled.connect(self._mostra_il_resto)
        self._mostra_il_resto(self.acceso.isChecked())
        self._mostra_adesso()

    def _mostra_il_resto(self, acceso: bool) -> None:
        """La spunta apre e chiude la configurazione.

        Si nasconde e basta: **non si disfa niente**. Chi toglie la spunta per sbaglio e la rimette
        ritrova l'indirizzo del broker dove l'aveva lasciato, e i dispositivi adottati restano
        adottati -- quello che si salva lo decide `valori()`, non quello che si vede.
        """
        self.resto.setVisible(bool(acceso))

    # --- i pezzi --------------------------------------------------------------
    def _riga_del_broker(self, dati: dict) -> QWidget:
        scatola = QWidget()
        riga = QHBoxLayout(scatola)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(8)
        riga.addWidget(QLabel(_('Broker')))
        self.host = QLineEdit(str(dati.get("host") or ""))
        self.host.setPlaceholderText(_("indirizzo del broker, per esempio 192.168.1.10"))
        self.host.setMinimumWidth(220)
        self.host.returnPressed.connect(self.collega)
        riga.addWidget(self.host, 1)
        self.porta = QSpinBox()
        self.porta.setRange(1, 65535)
        self.porta.setValue(int(dati.get("port") or 1883))
        self.porta.setFixedWidth(90)
        riga.addWidget(self.porta)
        self.utente = QLineEdit(str(dati.get("username") or ""))
        self.utente.setPlaceholderText(_("utente (se serve)"))
        self.utente.setFixedWidth(150)
        riga.addWidget(self.utente)
        riga.addWidget(self.password)
        return scatola

    def _corpo(self) -> QHBoxLayout:
        """A sinistra il broker, a destra quello che ci si trova dentro: la forma della scheda Nodi.

        Ed è la forma *giusta*, non una somiglianza: nei Nodi a sinistra c'è il nodo — la scatola a
        cui ti sei collegato — e a destra quello che quella scatola ha dentro, le sue camere e le
        sue azioni. Qui il broker **è** il nodo, e i dispositivi di casa sono il suo contenuto.
        Il 14/11 li avevo messi al contrario, e Marco: *«fai finta che il broker MQTT sia il nodo e
        i device che trova sono a destra — perché hai messo i controlli a sinistra?»*.
        """
        corpo = QHBoxLayout()
        corpo.setSpacing(14)
        colonna = QVBoxLayout()
        colonna.setSpacing(6)
        colonna.addWidget(self._titolo_colonna(_('BROKER ABBINATI')))
        self.broker_cards = CardList(_('Nessun broker. Scrivi l\'indirizzo qui sopra e premi '
                                       '«Cerca i dispositivi di casa».'), selectable=False)
        colonna.addWidget(self.broker_cards)
        colonna.addStretch(1)
        sinistra = QWidget()
        sinistra.setLayout(colonna)
        sinistra.setFixedWidth(300)
        corpo.addWidget(sinistra)

        self.dettaglio = QWidget()
        destra = QVBoxLayout(self.dettaglio)
        destra.setContentsMargins(0, 0, 0, 4)
        destra.setSpacing(6)
        destra.addWidget(self._titolo_colonna(_('DISPOSITIVI')))
        # «compatta»: il dettaglio accanto al nome invece che sotto. Righe basse, e sei dispositivi
        # stanno in una pagina invece di tre. È la stessa forma dei suoni di un nodo.
        self.schede = CardList(_('Niente, per ora.'), selectable=False, compatta=True)
        destra.addWidget(self._in_un_rotolo(self.schede), 1)
        destra.addSpacing(10)
        self.ascolta_btn = QPushButton(_('Cerca anche quelli che non si presentano'))
        self.ascolta_btn.setToolTip(
            _('Certi dispositivi non dicono chi sono: non compaiono da soli. Con questo Mirto resta '
              'a sentire tutto quello che passa sul broker e ti mostra chi parla, così li puoi '
              'riconoscere e dargli un nome.'))
        self.ascolta_btn.setCheckable(True)
        self.ascolta_btn.clicked.connect(self._ascolta)
        # Non a tutta larghezza: largo come l'elenco si confondeva con una sua riga, e Marco non lo
        # trovava. Un pulsante che si cerca e non si trova vale meno di uno che non c'è.
        sotto = QHBoxLayout()
        sotto.addWidget(self.ascolta_btn, 0)
        sotto.addStretch(1)
        destra.addLayout(sotto)
        self.chi_parla = QLabel()
        self.chi_parla.setWordWrap(True)
        self.chi_parla.setStyleSheet(f"color:{T.FAINT}; font-size:{T.SIZE_SMALL}px;")
        destra.addWidget(self.chi_parla)
        self.grezzi = QGridLayout()
        destra.addLayout(self.grezzi)
        destra.addStretch(1)
        corpo.addWidget(self.dettaglio, 1)
        return corpo

    @staticmethod
    def _in_un_rotolo(dentro: QWidget, minimo: int = 270) -> QWidget:
        """Un elenco dentro un rotolo, con un'altezza minima sua.

        Senza, succede quello che Marco ha visto il 14/11: la scheda non ci sta in altezza — c'è
        anche il riquadro «Come fare» in fondo — e Qt comprime l'elenco sotto l'altezza delle sue
        righe, che si accavallano l'una sull'altra. Con un'altezza minima e un rotolo, le righe
        restano alte quanto devono e, se sono tante, si scorre.
        """
        rotolo = QScrollArea()
        rotolo.setWidgetResizable(True)
        rotolo.setFrameShape(QFrame.Shape.NoFrame)
        rotolo.setMinimumHeight(minimo)
        rotolo.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rotolo.setStyleSheet("QScrollArea { background: transparent; }")
        ospite = QWidget()
        ospite.setStyleSheet("background: transparent;")
        dentro_lay = QVBoxLayout(ospite)
        dentro_lay.setContentsMargins(0, 0, 6, 0)
        dentro_lay.setSpacing(0)
        dentro_lay.addWidget(dentro)
        dentro_lay.addStretch(1)
        rotolo.setWidget(ospite)
        return rotolo

    @staticmethod
    def _titolo_colonna(testo: str) -> QLabel:
        riga = QLabel(testo)
        riga.setStyleSheet(f"color:{T.MUTED}; font-weight:800; font-size:11px; letter-spacing:1.4px; "
                           f"padding:2px 0 6px 2px; border-bottom:1px solid {T.LINE}; margin-top:6px;")
        return riga

    def _racconto(self, dati: dict) -> QWidget:
        """I due interruttori del racconto: Mirto che parla sul broker.

        **Stanno qui sotto e non in cima**, dopo l'elenco dei dispositivi, perché sono una cosa che
        si decide *dopo* aver visto che il collegamento funziona — e perché chi apre questa scheda
        la apre per accendere le luci di casa, non per pubblicare lo stato del suo antifurto.

        **Sono due e non uno**, e non è pignoleria: il secondo mette un fotogramma di casa su una
        bacheca condivisa, cioè una cosa di natura diversa dallo stato dell'allarme. Metterli nello
        stesso interruttore vorrebbe dire far dire sì a una cosa chiedendone un'altra.
        """
        scatola = QWidget()
        dentro = QVBoxLayout(scatola)
        dentro.setContentsMargins(0, 6, 0, 0)
        dentro.setSpacing(4)
        self.racconta = QCheckBox(_('Racconta sul broker cosa succede (eventi e protezione)'))
        self.racconta.setChecked(bool(dati.get("publish")))
        self.racconta.setToolTip(_(
            'Mirto pubblica i suoi eventi, se è inserito o disinserito, e quale camera sta vedendo '
            'qualcosa. Serve a far comparire Mirto in Home Assistant. Quello che pubblica lo legge '
            'chiunque sia attaccato al broker, quindi è spento finché non lo accendi tu.'))
        dentro.addWidget(self.racconta)
        self.racconta_foto = QCheckBox(_('   …e anche l\'ultima foto di ogni camera'))
        self.racconta_foto.setChecked(bool(dati.get("publish_snapshots")))
        self.racconta_foto.setToolTip(_(
            'Attenzione: mette un fotogramma di casa tua sul broker, dove lo vede qualunque cosa ci '
            'sia attaccata — compresa una presa col firmware scritto male. Accendilo solo se sai chi '
            'altro usa quel broker.'))
        dentro.addWidget(self.racconta_foto)
        # Si dice **qui**, non solo nel suggerimento che compare passando sopra: la cosa migliore di
        # questa spunta è che Home Assistant trova Mirto da sé, e se non si legge da nessuna parte
        # chi la accende non sa cosa aspettarsi — va a cercare i sensori a mano, cioè fa il lavoro
        # che questa riga di codice esiste per togliergli. Compare solo a spunta accesa, così si
        # legge come una conseguenza e non come una promessa.
        self.nota_scoperta = QLabel(_('Home Assistant lo troverà da solo: comparirà fra i suoi '
                                      'dispositivi come «Mirto».'))
        self.nota_scoperta.setWordWrap(True)
        self.nota_scoperta.setStyleSheet(f"color:{T.MUTED}; font-size:{T.SIZE_SMALL}px;")
        dentro.addWidget(self.nota_scoperta)
        self.nota_pestati = QLabel()
        self.nota_pestati.setWordWrap(True)
        self.nota_pestati.setStyleSheet(f"color:{T.PAUSED}; font-size:{T.SIZE_SMALL}px;")
        dentro.addWidget(self.nota_pestati)
        for spunta in (self.racconta, self.racconta_foto):
            spunta.stateChanged.connect(self._racconto_cambiato)
        self._racconto_cambiato()
        return scatola

    def _nomi_delle_camere(self) -> list[str]:
        """I nomi che **l'utente ha dato** alle sue camere, dalla configurazione.

        Sono questi quelli che possono scontrarsi, perché li digita lui: due nomi che si somigliano
        nascono da una persona che scrive, non da Mirto che li genera. Una camera trovata in rete e
        mai rinominata porta il nome che le dà il programma, e quelli non si pestano fra loro.

        Scritta dopo un errore mio: il 17/11 avevo letto `cameras.known`, una chiave che **non
        esiste**, dando per scontato che ci fosse. L'avviso non si sarebbe acceso mai, e in silenzio.
        Le chiavi vere sono due: le correzioni per ID stabile e le camere di rete.
        """
        nomi = [str((c or {}).get("name") or "")
                for c in (self.cfg.get("cameras.overrides") or {}).values()]
        nomi += [str((c or {}).get("name") or "") for c in (self.cfg.get("cameras.network") or [])]
        return [n for n in nomi if n.strip()]

    def _racconto_cambiato(self, *_a) -> None:
        """Le foto si scelgono solo se si racconta, e si avvisa se due camere si pestano i piedi."""
        from ..actions.racconto import argomenti_che_si_pestano  # noqa: PLC0415

        parla = self.racconta.isChecked()
        self.racconta_foto.setEnabled(parla)
        self.nota_scoperta.setVisible(parla)
        pestati = argomenti_che_si_pestano(self._nomi_delle_camere()) if parla else {}
        if pestati:
            # Si dice e non si risolve: cambiare il nome di una camera lo sa fare lui in dieci
            # secondi, mentre un argomento che Mirto si inventa nessuno lo trova in Home Assistant.
            quali = "; ".join(", ".join(n) for n in pestati.values())
            self.nota_pestati.setText(_(
                '⚠︎ Queste camere finirebbero sullo stesso argomento e si sovrascriverebbero a '
                'vicenda: {quali}. Cambia il nome a una delle due.', quali=quali))
        else:
            self.nota_pestati.setText("")
        self.nota_pestati.setVisible(bool(pestati))

    def _pronto(self) -> QWidget:
        """La riga «sei pronto», con due esempi scritti.

        Un rimando alla guida qui non serve a niente: chi è arrivato fin qui vuole sapere *adesso*
        cosa può farci, e se non glielo diciamo resta a guardare un elenco di lampadine senza capire
        che cosa ha appena ottenuto.
        """
        self.scatola_pronto = QFrame()
        self.scatola_pronto.setObjectName("pronto")
        self.scatola_pronto.setStyleSheet(
            "QFrame#pronto { background: rgba(47,179,131,0.12); border-radius: 8px; }")
        dentro = QVBoxLayout(self.scatola_pronto)
        dentro.setContentsMargins(12, 10, 12, 10)
        self.riga_pronto = QLabel()
        self.riga_pronto.setWordWrap(True)
        self.riga_pronto.setTextFormat(Qt.TextFormat.RichText)
        dentro.addWidget(self.riga_pronto)
        self.scatola_pronto.hide()
        return self.scatola_pronto

    # --- il collegamento ------------------------------------------------------
    @property
    def casa(self):
        """La casa è quella del nucleo: la scheda la guarda, non la possiede."""
        return self.domotica.casa

    def _mostra_adesso(self) -> None:
        """All'apertura: mostra quello che il nucleo **sta già** facendo.

        Il difetto del 14/11: la scheda diceva «Non collegato» mentre il riquadro *Sistema*, a due
        centimetri di distanza, elencava i dispositivi trovati. Una delle due mentiva, e chi guarda
        non ha modo di sapere quale.
        """
        self.domotica.ascolta(self._cambiato)
        stato = self.domotica.stato()
        if stato["collegata"]:
            # Niente «Collegato a…»: lo dice gia' la scheda del broker, col pallino verde. Due volte
            # la stessa cosa e' una riga di rumore sopra l'elenco che si deve guardare.
            self._mostra_stato("", T.MUTED)
        elif stato["attiva"]:
            self._mostra_stato(_('Configurato su {host}, ma il broker non risponde. '
                                 'Premi «Cerca i dispositivi di casa» per riprovare.',
                                 host=stato["host"]), T.ALARM)
        else:
            self._mostra_stato(_('Non collegato. Premi «Cerca i dispositivi di casa».'), T.MUTED)
        self._ridisegna()

    def collega(self) -> bool:
        """Salva e si collega. **Salva prima**, e qui sta il punto.

        Il pulsante fa una cosa vera, quindi «Salva» sembra superfluo: chi lo preme, vede comparire
        le lampadine e chiude la finestra, se l'è persa tutta. È lo stesso difetto corretto sul
        nodo — *niente più «Applica»: ogni gesto arriva quando lo fai*.
        """
        from ..credentials import KEEP, SMARTHOME_PASSWORD  # noqa: PLC0415

        host = self.host.text().strip()
        if not host:
            self._mostra_stato(_("Scrivi prima l'indirizzo del broker."), T.PAUSED)
            self.host.setFocus()
            return False
        parola = self.password.text().strip()
        if parola and parola != KEEP:           # il segnaposto vuol dire «lascia quella che c'è»
            self.secrets.set(SMARTHOME_PASSWORD, parola)
        elif not parola:
            self.secrets.delete(SMARTHOME_PASSWORD)
        self.acceso.setChecked(True)            # collegarsi *è* dire che la vuoi usare
        self.cfg.set("smarthome", self.valori())
        try:
            self.cfg.save()
        except Exception as exc:  # noqa: BLE001
            log.warning("smarthome: configurazione non salvata (%s)", exc)
        if not self.domotica.riapri():
            self._mostra_stato(_('Non riesco a collegarmi: {exc}',
                                 exc=self.domotica.errore or host), T.ALARM)
            self._ridisegna()
            return False
        self._mostra_stato("", T.MUTED)
        self.domotica.ascolta(self._cambiato)
        self._ridisegna()
        return True

    def _cambiato(self, _d) -> None:
        self._ponte.cambiato.emit()

    def stacca(self) -> None:
        """Smette di guardare. **Non** chiude il collegamento: quello sopravvive alla finestra."""
        self.domotica.non_ascoltare(self._cambiato)
        self.ascolta_btn.setChecked(False)
        if self.casa is not None:
            self.casa.ascolta_tutto(False)

    def _ascolta(self) -> None:
        if self.casa is None:
            self.ascolta_btn.setChecked(False)
            self._mostra_stato(_('Prima collegati al broker.'), T.PAUSED)
            return
        self.casa.ascolta_tutto(self.ascolta_btn.isChecked())
        self._ridisegna()

    def _mostra_stato(self, testo: str, colore: str) -> None:
        self.stato.setText(testo)
        self.stato.setStyleSheet(f"color:{colore};")
        self.stato.setVisible(bool(testo))      # vuota non deve nemmeno prendersi la sua riga

    # --- disegnare ------------------------------------------------------------
    def _ridisegna(self) -> None:
        stato = self.domotica.stato()
        self.broker_cards.set_rows(self._riga_del_broker_card(stato))
        dispositivi = self.domotica.dispositivi()
        self._scelti = [d.identificativo for d in dispositivi]
        self.schede.set_rows([self._riga(d) for d in dispositivi])
        self._aggiorna_pronto(len(dispositivi))
        self._disegna_grezzi()

    def _riga_del_broker_card(self, stato: dict) -> list[dict]:
        """La scheda del broker: una sola, ed è il gemello della scheda di un nodo abbinato.

        **C'è finché un indirizzo è scritto**, anche con la domotica spenta. Prima compariva solo se
        `attiva`, cioè accesa *e* con un indirizzo: togliendo la spunta spariva la scheda e con lei
        l'unico posto da cui si poteva togliere il broker. Marco, 6/12: *«non c'è modo una volta
        inserito il broker di rimuoverlo»* — ed era vero alla lettera, perché il modo spariva
        esattamente quando smettevi di usarlo.
        """
        host = self.host.text().strip() or str(stato["host"] or "")
        if not host:
            return []
        dove = f"{host}:{self.porta.value()}"
        dimentica = [(_('Dimentica'), self._dimentica_broker, True)]
        if not self.acceso.isChecked():
            return [{"title": dove, "sub": _('non in uso'), "dot": T.DISARMED, "buttons": dimentica}]
        if not stato["collegata"]:
            return [{"title": dove, "sub": _('non risponde'), "dot": T.ALARM, "buttons": dimentica}]
        quanti = stato["quanti"]
        sub = (_('collegato · {quanti} dispositivi', quanti=quanti) if quanti
               else _('collegato · nessun dispositivo'))
        return [{"title": dove, "sub": sub, "dot": T.ARMED, "buttons": dimentica}]

    def _dimentica_broker(self) -> None:
        """Toglie il broker per davvero: indirizzo, utente, password, dispositivi adottati.

        Dice **cosa se ne va con lui** prima di chiedere, come fa «Rimuovi nodo»: una domanda che
        non elenca quello che porta via si risponde sì senza sapere a cosa.
        """
        stato = self.domotica.stato()
        host = self.host.text().strip() or str(stato["host"] or "")
        dispositivi = len(self._adottati)
        parola = bool(self.password.text().strip()
                      or (self.cfg.get("smarthome") or {}).get("username"))
        if dispositivi and parola:
            extra = _('\nVerranno tolti anche i {quanti} dispositivi adottati e la password salvata.',
                      quanti=dispositivi)
        elif dispositivi:
            extra = _('\nVerranno tolti anche i {quanti} dispositivi adottati.', quanti=dispositivi)
        elif parola:
            extra = _('\nVerrà tolta anche la password salvata.')
        else:
            extra = ""
        if stato["collegata"] and self.cfg.get("homeassistant.published", False):
            extra += _('\nMirto si cancellerà da Home Assistant prima di scollegarsi.')
        if QMessageBox.question(self, _('Dimentica il broker'),
                                _('Dimenticare il broker {host}?{extra}', host=host, extra=extra)) \
                != QMessageBox.StandardButton.Yes:
            return
        fatto = self.domotica.dimentica_il_broker()
        self._adottati = []
        self.host.clear()
        self.utente.clear()
        self.password.clear()
        self.porta.setValue(1883)
        self.acceso.setChecked(False)
        self.ascolta_btn.setChecked(False)
        self._mostra_stato(_('Broker dimenticato.') if not fatto["salutato"]
                           else _('Broker dimenticato: Mirto si è prima cancellato da Home Assistant.'),
                           T.MUTED)
        self._ridisegna()

    def _riga(self, d) -> dict:
        """Una scheda dell'elenco, con la stessa forma delle camere di un nodo."""
        if not d.vivo:
            colore, parola = T.ALARM, _('non risponde')
        elif d.acceso is None:
            colore, parola = T.MUTED, _('non lo so')
        elif d.acceso:
            colore, parola = T.ARMED, _('acceso')
        else:
            colore, parola = T.DISARMED, _('spento')
        # Marca e stato, e basta: corto, perché una scritta grigia che va a capo spezza la riga in
        # due e l'elenco smette di sembrare un elenco. Quello che un dispositivo sa fare si vede dai
        # pulsanti che ha accanto, non da una parola in più.
        marca = _('generico') if d.adottato else (html.escape(d.marca) if d.marca != SCONOSCIUTA
                                                  else _('generico'))
        pezzi = [marca, parola]
        bottoni = []
        if d.comandabile:
            bottoni.append((_('Spegni') if d.acceso else _('Accendi'),
                            lambda i=d.identificativo, a=not d.acceso: self._gira(i, a), False))
        if d.adottato:
            bottoni.append((_('Dimentica'), lambda i=d.identificativo: self._dimentica(i), True))
        return {"title": d.nome, "sub": " · ".join(pezzi), "dot": colore, "buttons": bottoni}

    def _aggiorna_pronto(self, quanti: int) -> None:
        if not quanti:
            self.scatola_pronto.hide()
            return
        self.riga_pronto.setText(_(
            '<b>Ci siamo: {quanti} dispositivi.</b> Ora li puoi usare nelle <i>Azioni</i> e da '
            'Telegram. Per esempio: «la camera del vialetto riconosce il cane → accendi la luce '
            'delle scale», oppure «si accende la luce delle scale → fai partire la musica di '
            'benvenuto dalla cassa del nodo».', quanti=quanti))
        self.scatola_pronto.show()

    def _disegna_grezzi(self) -> None:
        while self.grezzi.count():
            arnese = self.grezzi.takeAt(0).widget()
            if arnese is not None:
                arnese.deleteLater()
        if self.casa is None or not self.ascolta_btn.isChecked():
            self.chi_parla.setText("")
            return
        sentiti = self.casa.chi_parla()
        if not sentiti:
            self.chi_parla.setText(_('Sto a sentire… Per farsi sentire, un dispositivo deve dire qualcosa: '
                                     'accendilo o spegnilo dal suo interruttore.'))
            return
        self.chi_parla.setText(_('Sta parlando qualcuno che non si è presentato. Se riconosci uno di questi, '
                                 'dagli un nome e Mirto lo userà come gli altri.'))
        for r, (argomento, carico) in enumerate(sentiti[:12]):
            riga = QLabel(f"{argomento} = {carico.decode('utf-8', 'replace')[:40]}")
            riga.setStyleSheet(f"color:{T.MUTED}; font-size:{T.SIZE_SMALL}px;")
            self.grezzi.addWidget(riga, r, 0)
            prendi = QPushButton(_('Dagli un nome'))
            prendi.setObjectName("small")
            prendi.clicked.connect(lambda _c=False, a=argomento: self._adotta(a))
            self.grezzi.addWidget(prendi, r, 1)

    # --- quello che si può fare ----------------------------------------------
    def _gira(self, identificativo: str, acceso: bool) -> None:
        if not self.domotica.comanda(identificativo, acceso):
            self._mostra_stato(_('Il comando non è partito.'), T.ALARM)

    def _dimentica(self, identificativo: str) -> None:
        d = self.casa.dispositivo(identificativo) if self.casa else None
        if d is None:
            return
        self.casa.dimentica(identificativo)
        self._adottati = [v for v in self._adottati if v.get("topic") != d.argomento_stato]
        self._salva()
        self._ridisegna()

    def _adotta(self, argomento: str) -> None:
        if self.casa is None:
            return
        nome, va = QInputDialog.getText(self, _('Che cos\'è?'),
                                        _('Un nome per «{argomento}»:', argomento=argomento))
        if not va or not nome.strip():
            return
        d = self.casa.adotta(argomento, nome.strip())
        self._adottati = [v for v in self._adottati if v.get("topic") != argomento]
        self._adottati.append({"topic": argomento, "name": nome.strip(),
                               "command_topic": d.argomento_comando})
        self._salva()
        self._ridisegna()

    def _salva(self) -> None:
        self.cfg.set("smarthome", self.valori())
        try:
            self.cfg.save()
        except Exception as exc:  # noqa: BLE001
            log.warning("smarthome: configurazione non salvata (%s)", exc)

    # --- salvare --------------------------------------------------------------
    def valori(self) -> dict:
        return {
            "enabled": self.acceso.isChecked(),
            "host": self.host.text().strip(),
            "port": int(self.porta.value()),
            "username": self.utente.text().strip(),
            "tls": bool((self.cfg.get("smarthome") or {}).get("tls")),
            "adopted": list(self._adottati),
            "publish": self.racconta.isChecked(),
            # Spegnendo il racconto si spengono anche le foto: lasciarle accese «per quando lo
            # riaccendi» vorrebbe dire che un domani basta una spunta per far uscire le immagini,
            # e chi l'ha premuta si ricorda di aver detto sì a una cosa sola.
            "publish_snapshots": self.racconta.isChecked() and self.racconta_foto.isChecked(),
            "prefix": str((self.cfg.get("smarthome") or {}).get("prefix") or "mirto"),
            "camera_state_seconds": (self.cfg.get("smarthome") or {}).get("camera_state_seconds", 30),
        }
