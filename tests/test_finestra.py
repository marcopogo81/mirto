# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""La finestra principale si apre, e continua a disegnarsi.

**Perché questo file esiste.** Il 14/11 Mirto non si è aperto affatto: una riga del riquadro
«Sistema» chiamava ``StatusRow.set`` con una lista dove ci va un testo, Qt ha sollevato, e la
finestra è morta dentro il suo stesso costruttore. Nessuna prova se n'era accorta — **nessuna prova
costruiva la finestra principale**, in tutto il progetto. L'unico modo di scoprirlo era aprire
Mirto, e lo ha fatto Marco.

Il riquadro «Sistema» si ridisegna **ogni secondo**, e ogni riga che ci si aggiunge è un pezzo di
codice che gira sempre e che nessuno prova. Qui si costruisce la finestra per davvero e la si fa
ridisegnare in tutti gli stati che contano: protetta e no, con e senza domotica, con la domotica
collegata e con il broker spento.

Senza PySide6 queste prove si saltano. In CI girano, perché PySide6 sta in ``requirements.txt``.
"""
import os
import tempfile
import unittest
from pathlib import Path

from mirto.config import Config
from mirto.credentials import SecretStore


class LaFinestraSiApreTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è finestra da aprire ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from mirto.core import MirtoCore

        self.cartella = tempfile.TemporaryDirectory()
        self.addCleanup(self.cartella.cleanup)
        os.environ["MIRTO_DATA_DIR"] = self.cartella.name
        self.cfg = Config(Path(self.cartella.name) / "c.yaml")
        segreti = SecretStore()
        segreti._kr = None          # noqa: SLF001 - niente portachiavi vero nelle prove
        self.core = MirtoCore(self.cfg, segreti, discover=lambda: [])
        self.addCleanup(self.core.stop)

    def _finestra(self):
        from mirto.gui.app import MainWindow

        win = MainWindow(self.core)
        self.addCleanup(win.deleteLater)
        return win

    def test_si_costruisce(self):
        """La prova che mancava: se il costruttore solleva, Mirto non si apre e basta."""
        win = self._finestra()
        self.assertTrue(win.windowTitle())

    def test_il_riquadro_sistema_si_ridisegna_senza_esplodere(self):
        # gira ogni secondo: un errore qui dentro non è un difetto grafico, è il programma che muore
        win = self._finestra()
        for _ in range(3):
            win._update_status()        # noqa: SLF001
        self.assertTrue(True)

    def test_si_ridisegna_anche_a_protezione_attiva(self):
        win = self._finestra()
        self.core.set_armed(True)
        win._update_status()            # noqa: SLF001
        self.core.set_armed(False)
        win._update_status()            # noqa: SLF001

    def test_la_striscia_degli_eventi_dice_che_si_apre_col_doppio_clic(self):
        """Un gesto che non si vede non esiste.

        Sopra la griglia il suggerimento del doppio clic c'era, sotto gli eventi no, e Marco il
        14/11: *«gli eventi partono ma bisogna fare doppio click e manca l'indicazione, pensavo non
        funzionasse»*. Chi non trova il gesto non conclude «si fa in un altro modo»: conclude che è
        rotto. E il suggerimento dice **cosa** si apre, perché cambia con la vista scelta.
        """
        win = self._finestra()
        self.assertIn("oppio clic", win.events_hint.text())
        win._set_events_mode("videos")       # noqa: SLF001
        self.assertIn("video", win.events_hint.text().lower())
        win._set_events_mode("photos")       # noqa: SLF001
        self.assertIn("foto", win.events_hint.text().lower())

    def test_senza_domotica_la_riga_non_c_e(self):
        # chi non ha un impianto smart non deve vedersi una riga «non configurata» per sempre
        win = self._finestra()
        win._update_status()            # noqa: SLF001
        self.assertFalse(win.row_smart.isVisibleTo(win))

    def test_con_la_domotica_configurata_ma_spenta_la_riga_lo_dice(self):
        """Il caso che ha fatto esplodere Mirto: configurata, e il broker non risponde.

        È anche il caso normale di chi riaccende il computer prima del broker, quindi non è un caso
        limite: è il primo che si incontra.
        """
        self.cfg.set("smarthome", {"enabled": True, "host": "127.0.0.1", "port": 1})
        self.core.domotica.riapri()
        win = self._finestra()
        win._update_status()            # noqa: SLF001
        self.assertTrue(win.row_smart.isVisibleTo(win))
        self.assertIn("SmartHome", win.row_smart.text.text())

    def test_con_la_domotica_collegata_la_riga_conta_i_dispositivi(self):
        import time

        from mirto.actions.smarthome_finta import (
            ESPHOME as F_ESPHOME,
            LUCE,
            CasaFinta,
            DispositivoFinto,
        )

        finta = CasaFinta([DispositivoFinto("luce_scale", "Luce delle scale", LUCE, F_ESPHOME)]).avvia()
        self.addCleanup(finta.ferma)
        self.cfg.set("smarthome", {"enabled": True, "host": "127.0.0.1", "port": finta.porta})
        self.core.domotica.riapri()
        win = self._finestra()
        fine = time.monotonic() + 4.0
        while time.monotonic() < fine and not self.core.domotica.dispositivi():
            time.sleep(0.02)
            self.app.processEvents()
        win._update_status()            # noqa: SLF001
        self.assertTrue(win.row_smart.isVisibleTo(win))
        self.assertIn("1", win.row_smart.text.text())


class LaPaginaRivediTest(unittest.TestCase):
    """La riga della ricerca sta dentro i comandi, non sopra il video.

    Marco, 14/11: *«il filtro in alto della data, del device, la cartella — voglio che tutta quella
    riga che fa parte della ricerca stia sotto dentro i controlli, in quanto fa parte dei controlli,
    inutile averla sopra»*. Scegliere la camera e il giorno è lo stesso gesto di scegliere il
    minuto: i gesti che fanno la stessa cosa stanno insieme, e sopra il video resta il video.
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è finestra da aprire ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def _vista(self):
        from mirto.config import Config as _C
        from mirto.core import MirtoCore
        from mirto.credentials import SecretStore as _S
        from mirto.gui.review import ReviewView

        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        os.environ["MIRTO_DATA_DIR"] = cartella.name
        segreti = _S()
        segreti._kr = None          # noqa: SLF001
        core = MirtoCore(_C(Path(cartella.name) / "c.yaml"), segreti, discover=lambda: [])
        self.addCleanup(core.stop)
        vista = ReviewView(core)
        self.addCleanup(vista.deleteLater)
        return vista

    def test_il_riassunto_della_giornata_ha_una_riga_sua(self):
        """Marco, 17/12: *«il testo affianco ad elimina non ha spazio, dagli una riga sua»*.

        Stava in fondo alla riga dei pulsanti e lì si accorciava per far posto: di
        «77 ore · 4 min solo sul nodo» si leggeva «re · 4 min solo sul nodo». Un numero che si
        legge a metà è peggio di un numero che non c'è, perché sembra un numero diverso.
        """
        vista = self._vista()
        riga_dei_pulsanti = vista.wipe_button.parentWidget().layout()
        self.assertIsNotNone(riga_dei_pulsanti)

        def dentro(lay, cercato) -> bool:
            for i in range(lay.count()):
                voce = lay.itemAt(i)
                if voce.widget() is cercato:
                    return True
                if voce.layout() is not None and dentro(voce.layout(), cercato):
                    return True
            return False

        self.assertTrue(dentro(riga_dei_pulsanti, vista.wipe_button),
                        "questa prova non guarda la riga giusta: «Elimina…» non e' li' dentro")
        riga_sola = None
        for i in range(riga_dei_pulsanti.count()):
            voce = riga_dei_pulsanti.itemAt(i)
            if voce.layout() is not None and dentro(voce.layout(), vista.wipe_button):
                riga_sola = voce.layout()
        self.assertIsNotNone(riga_sola, "«Elimina…» non sta in una riga sua dentro al riquadro")
        self.assertFalse(dentro(riga_sola, vista.info),
                         "il riassunto e' tornato nella stessa riga di «Elimina…», dove si accorcia")

    def test_il_riassunto_sparisce_quando_non_ha_niente_da_dire(self):
        """Una riga vuota lascerebbe un buco, e un buco si legge come «qui manca qualcosa».

        Si chiede `isHidden()` e non `isVisible()`: in una prova la finestra non e' aperta, quindi
        `isVisible()` e' falso per tutti e la prova passerebbe per il motivo sbagliato. Me l'ha
        ricordato la trappola scritta del progetto, non me ne ero accorto da solo.
        """
        vista = self._vista()
        vista._dillo("")                                      # noqa: SLF001
        self.assertTrue(vista.info.isHidden(), "la riga vuota e' rimasta li' a fare da buco")
        vista._dillo("4 min solo sul nodo")                   # noqa: SLF001
        self.assertFalse(vista.info.isHidden(), "il riassunto non si e' fatto rivedere")
        self.assertEqual(vista.info.text(), "4 min solo sul nodo")

    def test_il_riassunto_va_a_capo_invece_di_tagliarsi(self):
        vista = self._vista()
        self.assertTrue(vista.info.wordWrap(), "senza andare a capo il testo lungo si taglia di nuovo")

    def test_eliminare_una_camera_senza_registrazioni_la_toglie_davvero(self):
        """Il difetto del 15/11, visto da Marco: «dice che non c'è niente da cancellare in bagno e
        lascia tutto lì com'è senza fare niente».

        Una camera che ha smesso di registrare da un po' è nell'elenco per via del suo cartellino,
        non dei video — che intanto sono stati cancellati da sé. Contare i file e fermarsi a zero
        voleva dire rifiutarsi di fare l'unica cosa che serviva. Qui si preme il pulsante per
        davvero, con la risposta «sì» già data, e si pretende che la voce sparisca.

        Vale una regola sola, e questa prova è quella che la tiene: **si chiede e si cancella
        tutto**, cartellino compreso, in qualunque stato sia la camera.
        """
        from PySide6.QtWidgets import QMessageBox

        vista = self._vista()
        store = vista.core.recording.store
        store.cam_dir("bagno", "Bagno")          # solo il cartellino, nessun video
        vista._fill_cameras("bagno")             # noqa: SLF001
        self.assertIn("bagno", store.cameras())
        self.assertEqual(vista.cam_id, "bagno", "la camera di prova deve essere quella scelta")

        chiesto = []
        originale = QMessageBox.question
        QMessageBox.question = lambda *a, **k: (chiesto.append(a[2] if len(a) > 2 else ""),
                                                QMessageBox.StandardButton.Yes)[1]
        try:
            vista._svuota_camera()               # noqa: SLF001
        finally:
            QMessageBox.question = originale
        self.assertTrue(chiesto, "deve chiedere prima di cancellare, non fare in silenzio")
        self.assertNotIn("bagno", store.cameras(), "e dopo il sì la voce deve sparire")

    def test_il_riquadro_dei_comandi_contiene_la_ricerca(self):
        from PySide6.QtWidgets import QFrame

        vista = self._vista()
        riquadro = vista.findChild(QFrame, "reviewPanel")
        self.assertIsNotNone(riquadro, "il riquadro dei comandi non si trova")
        for arnese, nome in ((vista.cam_combo, "la camera"), (vista.date_edit, "il giorno"),
                             (vista.folder_button, "la cartella"), (vista.info, "la riga di stato")):
            self.assertTrue(self._dentro(arnese, riquadro),
                            f"{nome} sta ancora fuori dal riquadro dei comandi")

    @staticmethod
    def _dentro(arnese, contenitore) -> bool:
        genitore = arnese.parent()
        while genitore is not None:
            if genitore is contenitore:
                return True
            genitore = genitore.parent()
        return False


class LInterruttoreDelMicrofonoStaNellaSchedaDellHardwareTest(unittest.TestCase):
    """Il microfono del computer si accende dalla scheda «Camere e microfoni», e la riga dice il vero.

    Qui si costruisce la finestra **per davvero**, come `LaFinestraSiApreTest`, e per la stessa
    ragione: dal 14/11 sappiamo che un pezzo di interfaccia che nessuna prova costruisce e' un pezzo
    che scopre Marco aprendo Mirto. `_refresh_cards` gira su un timer, quindi un errore li' dentro
    non e' un difetto grafico: e' la scheda che smette di aggiornarsi.

    Nota onesta: senza PySide6 questa prova si salta, e nel contenitore dove e' stata scritta PySide6
    non c'e' e non si puo' installare (niente rete verso pypi) — quindi l'ho vista passare solo in
    CI, non fallire prima. I guardiani che **ho** visto fallire stanno in `test_core.py`
    (`IlMicrofonoDelComputerSiAccendeDaUnPostoSolo`, `LaRigaDelMicrofonoDiceAccesoESenteSeparati`):
    quelli non chiedono Qt perche' la riga si compone in `sistema.riga_del_microfono`.
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è finestra da aprire ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from mirto.core import MirtoCore

        self.cartella = tempfile.TemporaryDirectory()
        self.addCleanup(self.cartella.cleanup)
        os.environ["MIRTO_DATA_DIR"] = self.cartella.name
        self.cfg = Config(Path(self.cartella.name) / "c.yaml")
        segreti = SecretStore()
        segreti._kr = None          # noqa: SLF001
        self.core = MirtoCore(self.cfg, segreti, discover=lambda: [])
        self.addCleanup(self.core.stop)

    def _finestra(self):
        from mirto.gui.app import MainWindow

        win = MainWindow(self.core)
        self.addCleanup(win.deleteLater)
        return win

    def test_the_card_is_there_and_keeps_refreshing(self):
        win = self._finestra()
        self.assertTrue(hasattr(win, "mic_card"), "la sezione Microfoni non e' stata costruita")
        for _ in range(3):
            win._refresh_cards()        # noqa: SLF001
        self.assertFalse(win.mic_card.mic["enabled"], "di serie il microfono e' spento")

    def test_the_switch_writes_the_configuration_and_the_card_follows(self):
        win = self._finestra()
        win._toggle_mac_mic("mac", True)        # noqa: SLF001
        self.assertTrue(self.cfg.get("audio.mac_mic"), "l'interruttore deve scrivere la configurazione")
        self.assertTrue(win.mic_card.mic["enabled"], "e la riga deve essersi aggiornata da sola")
        win._toggle_mac_mic("mac", False)       # noqa: SLF001
        self.assertFalse(self.cfg.get("audio.mac_mic"))
        self.assertFalse(win.mic_card.mic["enabled"])

    def test_the_tab_says_what_is_in_it(self):
        """L'etichetta della scheda non deve tornare a nominare solo le camere: ora ci sono i microfoni."""
        win = self._finestra()
        win._update_view_header()               # noqa: SLF001
        self.assertIn("microfoni", win.tab_all.text().lower())

if __name__ == "__main__":
    unittest.main()


class LaFinestraDelRecintoTest(unittest.TestCase):
    """La matita sul riquadro e la finestra dove si disegna il recinto.

    Marco, 14/12: *«la funzione di editing la esponi mettendo l'icona di una matita sotto la
    preview nella griglia»*. Queste prove girano solo dove c'è PySide6 — cioè in CI e sul Mac di
    Marco, non dove questo codice viene scritto. Sono l'unico modo per sapere che la finestra si
    costruisce davvero invece di morire nel suo costruttore, come il 14/11.
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è finestra da aprire ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    @property
    def P(self):
        from mirto.actions import pannello_recinto

        return pannello_recinto

    def _immagine(self, larghezza=1600, altezza=900):
        import numpy as np

        from mirto.gui.widgets import frame_to_qimage

        return frame_to_qimage(np.full((altezza, larghezza, 3), 80, np.uint8))

    def _finestra(self, punti=()):
        from mirto.gui.recinto_ui import RecintoDialog

        dlg = RecintoDialog("Ingresso", self._immagine(), list(punti))
        self.addCleanup(dlg.deleteLater)
        return dlg

    def _tela(self, punti=(), lato=800):
        """La tela da sola, della misura che dico io: il disegno si prova sulle sue coordinate,
        e dentro alla finestra la misura la decide il layout, non questa prova."""
        from mirto.gui.recinto_ui import TelaRecinto

        tela = TelaRecinto(self._immagine(), list(punti))
        self.addCleanup(tela.deleteLater)
        tela.resize(lato, lato)
        return tela

    def test_la_matita_sta_accanto_alla_foto_e_non_ci_finisce_sopra(self):
        """I due pulsanti non si devono sovrapporre.

        L'evento di ridimensionamento si manda a mano. `resize()` su un riquadro che non e' mai
        stato mostrato non fa chiamare `resizeEvent` -- su macOS, il 15/12, i due pulsanti sono
        rimasti tutti e due a (0, 0) e la prova e' caduta sul proprio allestimento invece che sul
        codice. Mostrare il riquadro aprirebbe una finestra vera in mezzo alla suite; mandare
        l'evento prova la stessa cosa che importa qui, cioe' **l'aritmetica di `resizeEvent`**.
        Che Qt quell'evento lo mandi davvero e' compito di Qt, non di questo codice.
        """
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QResizeEvent

        from mirto.gui.widgets import CameraTile

        t = CameraTile("cam1", "Ingresso")
        self.addCleanup(t.deleteLater)
        t.resize(480, 320)
        self.app.sendEvent(t, QResizeEvent(t.size(), QSize(0, 0)))
        matita, foto = t.recinto_btn, t.photo_btn
        self.assertGreater(foto.x(), 0, "il pulsante Foto non e' stato messo al suo posto")
        self.assertLess(matita.x() + matita.width(), foto.x(),
                        "la matita e il pulsante Foto sono uno sopra l'altro")
        self.assertGreaterEqual(matita.x(), 0, "la matita è uscita dal riquadro")

    def test_la_matita_dice_di_che_camera_parla(self):
        from mirto.gui.widgets import CameraTile

        t = CameraTile("cam1", "Ingresso")
        self.addCleanup(t.deleteLater)
        visti = []
        t.recinto_richiesto.connect(visti.append)
        t.recinto_btn.click()
        self.assertEqual(visti, ["cam1"], "la matita non ha detto quale camera")

    def test_la_finestra_si_apre_col_recinto_che_c_era(self):
        dlg = self._finestra([(0.1, 0.1), (0.9, 0.1), (0.9, 0.9)])
        self.assertEqual(len(dlg.tela.punti), 3)
        self.assertEqual(len(dlg.punti()), 3, "il recinto di prima è sparito aprendo la finestra")

    def _clic(self, tela, px, py, tipo=None, bottone=None):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QMouseEvent

        tipo = tipo or QMouseEvent.Type.MouseButtonPress
        bottone = bottone or Qt.MouseButton.LeftButton
        premuti = Qt.MouseButton.NoButton if tipo == QMouseEvent.Type.MouseButtonRelease else bottone
        self.app.sendEvent(tela, QMouseEvent(tipo, QPointF(QPoint(int(px), int(py))), bottone,
                                             premuti, Qt.KeyboardModifier.NoModifier))

    def _posa(self, tela, px, py):
        """Un clic completo: premi e rilascia nello stesso posto."""
        from PySide6.QtGui import QMouseEvent

        self._clic(tela, px, py)
        self._clic(tela, px, py, tipo=QMouseEvent.Type.MouseButtonRelease)

    def test_si_mettono_i_punti_a_clic_e_quello_che_esce_e_un_recinto(self):
        tela = self._tela()
        x, y, w, h = tela.riquadro()
        self.assertGreater(w, 0, "l'immagine non ha trovato posto nel riquadro")
        for fx, fy in ((0.2, 0.2), (0.6, 0.2), (0.6, 0.7), (0.2, 0.7)):
            self._posa(tela, x + w * fx, y + h * fy)
        punti = self.P.ripulisci(tela.punti)
        self.assertEqual(len(punti), 4, "quattro clic non hanno fatto quattro punti")
        self.assertTrue(all(0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0 for nx, ny in punti))

    def test_un_punto_si_prende_e_si_trascina(self):
        """Il gesto che mancava: Marco, 15/12, «i vertici non si possono modificare»."""
        from PySide6.QtGui import QMouseEvent

        tela = self._tela([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8)])
        x, y, w, h = tela.riquadro()
        self._clic(tela, x + w * 0.8, y + h * 0.2)                      # prende il secondo
        self.assertEqual(tela.preso, 1, "il punto sotto al cursore non è stato preso")
        self._clic(tela, x + w * 0.5, y + h * 0.1, tipo=QMouseEvent.Type.MouseMove)
        self._clic(tela, x + w * 0.5, y + h * 0.1, tipo=QMouseEvent.Type.MouseButtonRelease)
        punti = tela.punti
        self.assertEqual(len(punti), 3, "trascinare ha aggiunto o tolto un punto")
        self.assertAlmostEqual(punti[1][0], 0.5, places=2)
        self.assertAlmostEqual(punti[1][1], 0.1, places=2)
        self.assertAlmostEqual(punti[0][0], 0.2, places=2, msg="si è mosso anche un punto che non andava toccato")

    def test_si_trascina_un_lato_e_nasce_un_punto_in_mezzo(self):
        tela = self._tela([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)])
        x, y, w, h = tela.riquadro()
        self._posa(tela, x + w * 0.5, y + h * 0.2)    # in mezzo al lato di sopra
        self.assertEqual(len(tela.punti), 5, "cliccando su un lato non è nato un punto")
        self.assertAlmostEqual(tela.punti[1][0], 0.5, places=2,
                               msg="il punto nuovo non è finito fra i due estremi di quel lato")

    def test_il_tasto_destro_toglie_un_punto(self):
        from PySide6.QtCore import Qt

        tela = self._tela([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)])
        x, y, w, h = tela.riquadro()
        self._clic(tela, x + w * 0.8, y + h * 0.8, bottone=Qt.MouseButton.RightButton)
        self.assertEqual(len(tela.punti), 3, "il tasto destro non ha tolto il punto")
        self.assertIsNone(tela.preso, "il tasto destro ha anche afferrato qualcosa")

    def test_il_tasto_destro_non_scende_sotto_i_tre_punti(self):
        from PySide6.QtCore import Qt

        tela = self._tela([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8)])
        x, y, w, h = tela.riquadro()
        self._clic(tela, x + w * 0.8, y + h * 0.8, bottone=Qt.MouseButton.RightButton)
        self.assertEqual(len(tela.punti), 3, "il recinto si è ridotto a due punti")

    def test_il_passo_indietro_toglie_lultimo_e_poi_svuota(self):
        tela = self._tela([(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)])
        tela.togli_ultimo()
        self.assertEqual(len(tela.punti), 3)
        tela.togli_ultimo()
        self.assertEqual(tela.punti, [], "sotto i tre è rimasto un mezzo recinto")

    def test_togli_il_recinto_lo_toglie_e_lo_dice(self):
        dlg = self._finestra([(0.1, 0.1), (0.9, 0.1), (0.9, 0.9)])
        dlg.cancella_btn.click()
        self.assertEqual(dlg.punti(), [], "«Togli il recinto» non ha tolto niente")
        self.assertIn("Nessun recinto", dlg.stato.text(),
                      "la finestra continua a dire che c'è un recinto")

    def test_una_camera_senza_immagine_non_fa_esplodere_la_finestra(self):
        from mirto.gui.recinto_ui import RecintoDialog

        dlg = RecintoDialog("Ingresso", None, [])
        self.addCleanup(dlg.deleteLater)
        dlg.tela.resize(600, 400)
        self.assertEqual(dlg.tela.riquadro(), (0, 0, 0, 0))
        dlg.tela.grab()        # si disegna lo stesso, e scrive che non c'è immagine
        self.assertEqual(dlg.punti(), [])
        self.assertIn("Nessun recinto", dlg.stato.text())

    def test_la_tela_scrive_da_che_parte_guarda_in_tutti_e_tre_i_casi(self):
        """Che si disegni davvero non lo prova nessuna asserzione qui: prova che non esplode.

        `paintEvent` sbaglia in silenzio -- un'eccezione dentro a un `QPainter` lascia la finestra
        vuota senza dire niente -- quindi la prova fa disegnare davvero la tela (`grab()`) nei tre
        stati in cui si trova: senza recinto, con un recinto valido, e con un recinto che copre
        tutta l'immagine, dove il posto per la scritta di fuori non esiste.
        """
        for nome, punti in (
            ("senza recinto", []),
            ("recinto normale", [(0.2, 0.2), (0.7, 0.25), (0.6, 0.8)]),
            ("recinto che copre tutto", [(-0.1, -0.1), (1.1, -0.1), (1.1, 1.1), (-0.1, 1.1)]),
        ):
            with self.subTest(nome):
                tela = self._tela(punti)
                self.assertFalse(tela.grab().isNull(), f"la tela non si e' disegnata: {nome}")

    def test_la_scritta_di_dentro_cade_dentro_al_recinto(self):
        from mirto.detection.recinto import _dentro

        tela = self._tela([(0.1, 0.1), (0.9, 0.1), (0.9, 0.5), (0.5, 0.5), (0.5, 0.9), (0.1, 0.9)])
        schermo = tela._punti_schermo()
        dove = self.P.posto_dentro(schermo)
        self.assertIsNotNone(dove)
        self.assertTrue(_dentro(dove[0], dove[1], schermo),
                        "«Mirto guarda qui» e' finito nella parte che Mirto non guarda")


class IlSalutoDiChiusuraDiceLaVeritaTest(unittest.TestCase):
    """Marco, 19/12: «le camere restano spente finché non riapri» è sbagliato con un nodo.

    Chiudendo Mirto si fermano avvisi e azioni; se l'archivio lo tiene il nodo, **la registrazione
    no**. Dire il contrario vuol dire spaventare per niente chi ha messo il nodo -- o convincerlo a
    lasciare il computer acceso per una cosa che il nodo fa da solo.
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è finestra ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def _saluto(self, camere):
        from mirto.gui.app import MainWindow

        finestra = MainWindow.__new__(MainWindow)
        finestra.core = type("Core", (), {
            "recording": type("R", (), {"registrano_anche_senza_mirto": staticmethod(lambda: camere)})()})()
        return MainWindow._saluto_di_chiusura(finestra)        # noqa: SLF001

    def test_col_nodo_non_dice_che_le_camere_si_spengono(self):
        testa, coda = self._saluto(["Porta"])
        tutto = f"{testa} {coda}"
        self.assertNotIn("spente", tutto, f"promette ancora camere spente: {tutto!r}")
        self.assertIn("Porta", coda, "non dice quale camera continua")
        self.assertIn("nodo", coda)

    def test_senza_nodo_il_messaggio_resta_quello_di_prima(self):
        testa, coda = self._saluto([])
        self.assertIn("spente", coda, "chi registra sul Mac deve sapere che si ferma tutto")

    def test_piu_camere_si_elencano(self):
        _testa, coda = self._saluto(["Porta", "Cucina"])
        self.assertIn("Porta", coda)
        self.assertIn("Cucina", coda)

    def test_se_la_domanda_esplode_si_chiude_lo_stesso(self):
        from mirto.gui.app import MainWindow

        finestra = MainWindow.__new__(MainWindow)

        def rotta():
            raise RuntimeError("niente registrazione")

        finestra.core = type("Core", (), {
            "recording": type("R", (), {"registrano_anche_senza_mirto": staticmethod(rotta)})()})()
        testa, coda = MainWindow._saluto_di_chiusura(finestra)   # noqa: SLF001
        self.assertTrue(testa and coda, "senza risposta non ha nemmeno salutato")
class LElencoAzioniEraUnaListaOraEUnAlberoTest(unittest.TestCase):
    """L'elenco delle azioni e la libreria, disegnati (19/12/2026).

    Queste prove sono **l'unico collaudo** di questo lavoro: PySide6 non si installa nel contenitore
    dove scrivo, quindi l'albero non l'ho mai visto girare. Le cose che la logica gia' prova —
    categorie, raggruppamento, ordine — stanno in `test_actions`; qui c'e' solo quello che riguarda
    il disegno: che i rami esistano, che i pulsanti tocchino l'azione giusta, che «nessuna azione»
    resti leggibile.
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'e' finestra ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def _con_azioni(self, azioni, nodi=1):
        import types

        from mirto.config import Config
        from mirto.gui.settings import SettingsDialog

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = Config(Path(tmp.name) / "c.yaml")
        # Il finto imita il **contratto intero**, non la meta' che serve a me: un nodo in
        # configurazione ha anche `url`, e senza il 20/12 la finestra e' esplosa in `_node_row`
        # prima ancora di arrivare alle azioni. E' la regola del capitolo 31 del Metodo, e me la
        # sono persa qui.
        cfg.set("actions.nodes", [{"id": f"n{i}", "name": f"Nodo {i}",
                                   "url": f"https://10.0.0.{i + 2}:8443"} for i in range(nodi)])
        cfg.set("actions.items", azioni)
        camere = types.SimpleNamespace(all_cameras=lambda: [])
        presenza = types.SimpleNamespace(enabled=False, people=lambda: [], last_check=None)

        class Portachiavi:
            def get(self, _n):
                return ""

            def set(self, _n, _v):
                pass

            def delete(self, _n):
                pass

        core = types.SimpleNamespace(config=cfg, cameras=camere, actions=None, notifier=None,
                                     telemetry=None, secrets=Portachiavi(), recorder=None,
                                     schedule=None, presence=presenza, audio=None,
                                     reload_config=lambda: None)
        return SettingsDialog(core)

    AZIONI = [
        {"name": "Antifurto", "node": "n0", "action": "sirena", "kind": "siren",
         "quando": "protetta", "targets": ["person"], "enabled": True},
        {"name": "Campanello", "node": "n0", "action": "audio", "kind": "generic",
         "quando": "sempre", "targets": ["person"], "enabled": True},
    ]

    def test_the_tree_has_a_branch_per_device_with_the_types_inside(self):
        dlg = self._con_azioni(self.AZIONI)
        albero = dlg.azioni_albero
        self.assertEqual(albero.topLevelItemCount(), 1, "un nodo, un ramo")
        capo = albero.topLevelItem(0)
        self.assertEqual(capo.text(0), "Nodo 0")
        self.assertEqual(capo.childCount(), 2, "antifurto e campanello sono due tipologie")
        self.assertTrue(all(capo.child(i).childCount() == 1 for i in range(2)),
                        "sotto ogni tipologia la sua azione")

    def test_the_buttons_touch_the_action_of_their_own_leaf(self):
        """Il difetto del 25/10 in una forma peggiore: in un albero le posizioni contano anche i
        rami, quindi un indice preso dalla posizione aprirebbe quasi sempre un'altra azione."""
        from PySide6.QtWidgets import QPushButton

        dlg = self._con_azioni(self.AZIONI)
        aperte = []
        dlg._modifica_azione_globale = lambda k: aperte.append(k)      # noqa: SLF001
        dlg._refresh_azioni()                                          # noqa: SLF001
        capo = dlg.azioni_albero.topLevelItem(0)
        for i in range(capo.childCount()):
            foglia = capo.child(i).child(0)
            riga = dlg.azioni_albero.itemWidget(foglia, 0)
            modifica = [b for b in riga.findChildren(QPushButton) if "odifica" in b.text()]
            self.assertEqual(len(modifica), 1, "un solo «Modifica…» per riga")
            modifica[0].click()
        nomi = [dlg._actions[k]["name"] for k in aperte]               # noqa: SLF001
        self.assertEqual(sorted(nomi), ["Antifurto", "Campanello"],
                         "ogni pulsante ha aperto l'azione della sua foglia")

    def test_with_no_actions_the_tree_is_hidden_and_the_card_explains(self):
        """Un albero senza rami non ha dove scrivere «comincia da qui»: quel caso resta una scheda."""
        dlg = self._con_azioni([])
        self.assertTrue(dlg.azioni_albero.isHidden())
        self.assertFalse(dlg.azioni_cards.isHidden())

    def test_with_actions_the_card_steps_aside(self):
        dlg = self._con_azioni(self.AZIONI)
        self.assertFalse(dlg.azioni_albero.isHidden())
        self.assertTrue(dlg.azioni_cards.isHidden())

    def test_the_library_groups_by_what_starts_the_action(self):
        """La libreria: tre rami, e le voci dentro. Era una lista piatta dove «Avvisi dei suoni»
        conteneva tre suoni e non lo diceva."""
        from mirto.actions.presets import proposte_del_computer
        from mirto.gui.settings import LibreriaDialog
        from mirto.actions.pannello_azioni import libreria_aggregata

        voci = libreria_aggregata({"computer:questo": proposte_del_computer(set())})
        dlg = LibreriaDialog(voci)
        self.addCleanup(dlg.deleteLater)
        self.assertEqual(dlg.elenco.topLevelItemCount(), 1, "solo i suoni, qui non ci sono nodi")
        ramo = dlg.elenco.topLevelItem(0)
        self.assertIn("suoni", ramo.text(0).lower())
        self.assertEqual(ramo.childCount(), len(voci))

    def test_checking_a_leaf_is_what_gets_imported(self):
        from mirto.actions.presets import proposte_del_computer
        from mirto.gui.settings import LibreriaDialog
        from mirto.actions.pannello_azioni import libreria_aggregata
        from PySide6.QtCore import Qt

        voci = libreria_aggregata({"computer:questo": proposte_del_computer(set())})
        dlg = LibreriaDialog(voci)
        self.addCleanup(dlg.deleteLater)
        ramo = dlg.elenco.topLevelItem(0)
        ramo.child(2).setCheckState(0, Qt.CheckState.Checked)
        scelte = dlg._spuntate()                                        # noqa: SLF001
        self.assertEqual(len(scelte), 1)
        self.assertEqual(scelte[0]["name"], voci[2]["titolo"],
                         "la voce importata e' quella spuntata, non quella alla sua posizione")

    def test_a_branch_cannot_be_checked(self):
        """Una categoria non e' una cosa che si importa: spuntarla non deve voler dire niente."""
        from mirto.actions.presets import proposte_del_computer
        from mirto.gui.settings import LibreriaDialog
        from mirto.actions.pannello_azioni import libreria_aggregata
        from PySide6.QtCore import Qt

        voci = libreria_aggregata({"computer:questo": proposte_del_computer(set())})
        dlg = LibreriaDialog(voci)
        self.addCleanup(dlg.deleteLater)
        ramo = dlg.elenco.topLevelItem(0)
        self.assertFalse(bool(ramo.flags() & Qt.ItemFlag.ItemIsUserCheckable))

    def test_a_node_without_an_url_does_not_take_the_window_with_it(self):
        """Il 20/12 un nodo senza `url` ha fatto saltare `_node_row`, e da li' le Impostazioni
        intere: `KeyError: 'url'` prima ancora che la finestra si aprisse. Un nodo abbinato l'url
        ce l'ha sempre -- ma «sempre» vuol dire «finche' nessuno tocca il file di configurazione»,
        e la riga che mostra un indirizzo non e' il posto dove morire."""
        import types

        from mirto.config import Config
        from mirto.gui.settings import SettingsDialog

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = Config(Path(tmp.name) / "c.yaml")
        cfg.set("actions.nodes", [{"id": "n0", "name": "Senza indirizzo"}])
        camere = types.SimpleNamespace(all_cameras=lambda: [])
        presenza = types.SimpleNamespace(enabled=False, people=lambda: [], last_check=None)

        class Portachiavi:
            def get(self, _n):
                return ""

            def set(self, _n, _v):
                pass

            def delete(self, _n):
                pass

        core = types.SimpleNamespace(config=cfg, cameras=camere, actions=None, notifier=None,
                                     telemetry=None, secrets=Portachiavi(), recorder=None,
                                     schedule=None, presence=presenza, audio=None,
                                     reload_config=lambda: None)
        dlg = SettingsDialog(core)      # non deve sollevare
        self.addCleanup(dlg.deleteLater)


class UnNodoCheNonRispondeSiDeveVedereInLibreriaTest(unittest.TestCase):
    """Marco, 21/12, con uno screenshot: *«compaiono solo le azioni attivate da suoni»* (21/12).

    Il nodo «Porta» era `timed out`. Un nodo che non risponde non dichiara cosa sa fare, quindi la
    libreria non puo' proporre **le sue** azioni — antifurto, campanello, dissuasori, Natale: due
    categorie su tre. Restano gli avvisi dei suoni, che li manda questo computer.

    Fin qui e' giusto. Il difetto e' che **non lo diceva**: la libreria si apriva monca e muta, e
    una finestra monca senza spiegazione si legge come una finestra rotta.

    L'avviso c'era ed era diventato irraggiungibile. Diceva «sto leggendo le azioni pronte dei
    nodi» solo `if not voci`, e dal 6/12 — da quando gli avvisi dei suoni compaiono in libreria —
    `voci` non e' mai vuoto. Una funzione aggiunta in un punto ha spento una garanzia in un altro,
    senza rompere niente: e' il difetto che nessuna prova rossa segnala, perche' non c'e' niente
    di rotto da segnalare.

    Due prove, perche' sono due fatti diversi: che l'avviso ci sia quando serve, e che **non** ci
    sia quando non serve — un avviso che c'e' sempre si impara a non leggere (cap. 37).
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è finestra da aprire ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def _voce(self, titolo, gia=False, categoria="persone", chiave=None):
        return {"chiave": chiave or titolo, "titolo": titolo, "categoria": categoria, "ordine": 0,
                "nodi": ["n1"], "gia_presente": gia,
                "per_nodo": {"n1": {"name": f"{titolo} – Porta", "action": "audio_generato",
                                    "kind": "generic", "quando": "sempre", "targets": ["person"]}}}

    def _libreria_con(self, voci):
        from mirto.gui.settings import LibreriaDialog

        return LibreriaDialog(voci, nomi={"nodo:n1": "Porta"})

    def test_an_action_already_installed_is_shown_switched_off_not_hidden(self):
        """Marco, 22/12: *«devi prevedere che esista christmas e che dica che è già installata»*.

        Prima le già importate venivano **tolte** dall'elenco. Chi cercava «Christmas is coming» e
        non la trovava non poteva sapere se l'aveva già presa o se Mirto non ce l'ha: due cose
        molto diverse che l'assenza non distingue.
        """
        from PySide6.QtCore import Qt

        dlg = self._libreria_con([self._voce("🎄 Christmas is coming", gia=True),
                                  self._voce("Campanello", chiave="campanello")])
        self.addCleanup(dlg.deleteLater)
        voci = {}
        for r in range(dlg.elenco.topLevelItemCount()):
            ramo = dlg.elenco.topLevelItem(r)
            for c in range(ramo.childCount()):
                figlio = ramo.child(c)
                voci[figlio.text(0).split("  ·  ")[0]] = figlio
        self.assertIn("🎄 Christmas is coming", voci, f"non deve sparire: {list(voci)}")
        natale = voci["🎄 Christmas is coming"]
        self.assertIn("già installata", natale.text(0), natale.text(0))
        self.assertFalse(natale.flags() & Qt.ItemFlag.ItemIsEnabled,
                         "si vede, ma non si prende una seconda volta")
        # **Spuntata**, non senza casella: dal 22/12 è così che si dice «ce l'hai già». Senza
        # casella il testo partiva più a sinistra delle altre righe e si leggeva come una riga
        # sfalsata — Marco: *«quelle già attive non si capisce sono attive»*.
        self.assertEqual(natale.checkState(0), Qt.CheckState.Checked,
                         "una casella spuntata e spenta lo dice in un colpo d'occhio")
        # E quella che non c'è ancora resta normale: è il controllo che distingue «spente tutte»
        # da «spenta quella giusta».
        campanello = voci["Campanello"]
        self.assertTrue(campanello.flags() & Qt.ItemFlag.ItemIsUserCheckable, campanello.text(0))
        self.assertNotIn("già installata", campanello.text(0))

    def test_an_already_installed_action_cannot_be_imported_by_mistake(self):
        """Spenta nell'elenco **e** fuori da quello che «Importa» porta via: due cose diverse."""
        dlg = self._libreria_con([self._voce("🎄 Christmas is coming", gia=True)])
        self.addCleanup(dlg.deleteLater)
        from PySide6.QtCore import Qt

        # Si **vede** spuntata: e' proprio la condizione in cui il difetto sarebbe nato, perche'
        # `_spuntate` guarda le spunte. Quello che si vede e quello che si prende sono due
        # domande diverse, e questa prova esiste per tenerle tali.
        self.assertEqual(dlg.voce_di[0].checkState(0), Qt.CheckState.Checked)
        dlg._importa()      # noqa: SLF001
        self.assertEqual(dlg.scelte, [],
                         "spuntata per dire «ce l'hai», non per riportartela dentro due volte")

    def _libreria(self, muti=(), in_lettura=()):
        from mirto.gui.settings import LibreriaDialog

        voci = [{"chiave": "avvisa|generic|sempre||suono:glass", "titolo": "🔔 Vetro rotto",
                 "categoria": "suoni", "ordine": 0, "nodi": ["questo-computer"],
                 "per_nodo": {"questo-computer": {"name": "🔔 Vetro rotto", "action": "avvisa",
                                                  "kind": "generic", "quando": "sempre",
                                                  "targets": ["suono:glass"]}}}]
        return LibreriaDialog(voci, nomi={"nodo:questo-computer": "Questo computer"},
                              muti=list(muti), in_lettura=list(in_lettura))

    def test_a_node_that_did_not_answer_is_named_in_the_window(self):
        dlg = self._libreria(["Porta"])
        self.addCleanup(dlg.deleteLater)
        self.assertTrue(hasattr(dlg, "avviso_nodi_muti"),
                        "con un nodo muto la libreria deve dire perche' e' monca")
        detto = dlg.avviso_nodi_muti.text()
        self.assertIn("Porta", detto, f"deve nominare il nodo che manca: {detto!r}")
        # Non basta nominarlo: chi legge deve capire **cosa** gli manca, se no cerca il guasto
        # fra quello che vede invece che nel nodo.
        self.assertIn("antifurto", detto.casefold(), f"deve dire cosa non puo' proporre: {detto!r}")

    def test_a_node_still_being_read_is_not_called_mute(self):
        """La prima apertura della libreria trova **sempre** la cache vuota, anche col nodo vivo.

        E' il caso che la prima stesura sbagliava: chiamava muto chiunque non avesse ancora
        risposto, cioe' quasi ogni volta. Un avviso rosso che dice il falso quasi sempre vale meno
        di nessun avviso, perche' insegna a non leggere i rossi (cap. 37). Il dato che distingue i
        due casi non si deduce da una cache vuota: lo tiene il motore, in `node_online`.
        """
        dlg = self._libreria(in_lettura=["Porta"])
        self.addCleanup(dlg.deleteLater)
        self.assertFalse(hasattr(dlg, "avviso_nodi_muti"),
                         "«non l'ho ancora letto» non e' «non risponde»")
        self.assertTrue(hasattr(dlg, "avviso_in_lettura"), "ma qualcosa va detto lo stesso")
        detto = dlg.avviso_in_lettura.text()
        self.assertIn("Porta", detto, detto)
        for allarmante in ("⚠", "non risponde"):
            self.assertNotIn(allarmante, detto,
                             f"un'attesa normale non si annuncia come un guasto: {detto!r}")

    def test_with_every_node_answering_there_is_no_warning(self):
        dlg = self._libreria()
        self.addCleanup(dlg.deleteLater)
        self.assertFalse(hasattr(dlg, "avviso_nodi_muti"),
                         "senza nodi muti non c'e' niente da avvisare: un avviso che c'e' sempre "
                         "si impara a saltarlo, e il giorno che dice una cosa vera non lo legge piu' nessuno")
        self.assertFalse(hasattr(dlg, "avviso_in_lettura"))


class LaLibreriaUsaQuelloCheMirtoSaGiaTest(unittest.TestCase):
    """Marco, 22/12: *«la libreria azioni sta su mirto, perché dici il nodo? ma il codice l'hai
    guardato?»*. Aveva ragione lui.

    Le azioni pronte le costruisce Mirto (`proposte_per_scopo`); del nodo serve sapere **quali
    comandi ha**, e quel dato il motore ce l'ha già: lo legge quando il nodo si presenta e lo
    rilegge quando cambia, in `node_commands`.

    La finestra Impostazioni non lo usava. Se n'era fatta una copia sua, chiesta da capo al nodo a
    ogni apertura, e finché non arrivava buttava via il nodo intero con un `continue`: alla prima
    apertura dopo un riavvio restavano i soli avvisi dei suoni. Non era un nodo rotto né una
    categoria sbagliata — era una finestra che ignorava quello che il programma sapeva già.

    Prima di correggere è stato misurato che quel `continue` non proteggeva niente: con i soli
    comandi e **nessuna** cassa escono tutte e sei le proposte. Le uscite scelgono quale cassa
    usare, non se una voce esiste.
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è finestra da aprire ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def test_actions_are_there_before_the_node_answers_this_window(self):
        from mirto.gui.settings import SettingsDialog

        dlg = SettingsDialog.__new__(SettingsDialog)        # senza costruire tutta la finestra
        self.addCleanup(lambda: None)

        class Motore:
            node_online = {"n1": True}

            @staticmethod
            def tipi_comandi(_nid):
                return {"sirena": "siren", "audio_generato": "generic", "dissuasore": "deterrent"}

        class Core:
            actions = Motore()

        class Cfg:
            @staticmethod
            def get(chiave, default=None):
                if chiave == "actions.nodes":
                    return [{"id": "n1", "name": "Porta", "url": "http://x"}]
                return {} if chiave == "smarthome" else default

        dlg.core, dlg.cfg = Core(), Cfg()
        dlg._actions = []                                   # noqa: SLF001
        dlg._node_cmds, dlg._node_casse = {}, {}            # la cache della finestra è VUOTA
        dlg._reading_cmds, dlg._reading_casse = set(), set()  # noqa: SLF001
        dlg._bg = lambda _lavoro, _poi=None: None           # noqa: SLF001

        # `_apri_libreria_globale` apre una finestra; qui interessa solo cosa raccoglie, quindi
        # si intercetta la finestra invece di mostrarla.
        visto = {}
        import mirto.gui.settings as S

        class FintaLibreria:
            scelte: list = []

            def __init__(self, voci, _parent=None, nomi=None, muti=None, in_lettura=None):
                visto.update(voci=voci, muti=muti or [], in_lettura=in_lettura or [])

            def exec(self):
                return 0

        vera, S.LibreriaDialog = S.LibreriaDialog, FintaLibreria
        try:
            dlg._apri_libreria_globale()                    # noqa: SLF001
        finally:
            S.LibreriaDialog = vera
        voci, muti, in_lettura = visto["voci"], visto["muti"], visto["in_lettura"]
        categorie = {v.get("categoria") for v in voci}
        self.assertIn("persone", categorie,
                      f"con la cache vuota le azioni devono esserci lo stesso: {categorie}")
        self.assertIn("animali", categorie, categorie)
        titoli = {v["titolo"] for v in voci}
        for atteso in ("Antifurto", "Campanello", "🐈 Dissuasore gatti"):
            self.assertIn(atteso, titoli, f"manca «{atteso}»: {sorted(titoli)}")
        self.assertEqual((muti, in_lettura), ([], []),
                         "e non c'è niente da aspettare: il dato c'era già")
