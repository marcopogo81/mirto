# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Le schede degli elenchi: la promessa è che **i pulsanti si vedono sempre**.

Marco, 6/12, guardando la scheda Azioni: *«la pagina delle azioni è troppo larga, non si vedono i
pulsanti se non si allarga la finestra, pensavo si fosse persa tutta quella parte»*. Ed è il punto
che rende il difetto peggiore di un difetto grafico: un pulsante finito oltre il bordo non sembra
tagliato fuori, sembra **assente** — e chi lo cerca conclude che la funzione non c'è più.

La causa era una proprietà di Qt che non si vede leggendo: un'etichetta che non va a capo chiede
come minimo la larghezza del suo testo intero. Dentro una riga compatta, quel minimo diventa il
minimo della scheda, poi della finestra, e i pulsanti escono dallo schermo. Queste prove fissano la
regola invece della riga di codice: **la larghezza minima di una riga non deve crescere col testo**.
"""
import os
import unittest


class LeSchedeNonSpingonoFuoriILoroPulsantiTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è niente da disporre ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def _elenco(self, sub: str, compatta: bool = True):
        from mirto.gui.cards import CardList

        elenco = CardList("", selectable=False, compatta=compatta)
        self.addCleanup(elenco.deleteLater)
        elenco.set_rows([{"title": "Antifurto – Porta", "sub": sub, "dot": "#2FB383",
                          "buttons": [("Prova", lambda: None, False),
                                      ("Modifica…", lambda: None, False),
                                      ("Elimina", lambda: None, True)]}])
        self.app.processEvents()
        return elenco

    def _minima(self, elenco) -> int:
        return elenco._cards[0].minimumSizeHint().width()      # noqa: SLF001

    def test_a_long_description_does_not_widen_a_compact_row(self):
        """Il cuore: due righe identiche tranne la lunghezza del grigio, stessa larghezza minima."""
        corta = self._minima(self._elenco("acceso"))
        lunga = self._minima(self._elenco(
            "Dissuasore (uccelli e animali) · per: Cane · ogni 5 min al massimo, 40 volte al "
            "giorno · solo Porta · su Porta · e altre cose ancora, perché le descrizioni crescono"))
        # Il margine è largo di proposito: qui non si misura un pixel, si distingue «non cresce»
        # da «cresce di mezzo schermo». Col difetto la differenza era di centinaia di pixel, quanto
        # il testo in più; con la correzione è zero. Un margine stretto renderebbe la prova
        # fragile alle larghezze dei font senza renderla più severa.
        self.assertLess(lunga, corta + 60,
                        "il sottotitolo impone la sua larghezza alla scheda: con una descrizione "
                        f"lunga la riga non scende sotto {lunga}px invece di {corta}px")

    def test_what_does_not_fit_is_still_readable_somewhere(self):
        """Restringere non deve voler dire perdere: quello che si taglia resta nel suggerimento."""
        elenco = self._elenco("Dissuasore (uccelli e animali) · per: Cane · solo Porta")
        self.assertIn("Dissuasore", elenco._subs[0].toolTip())      # noqa: SLF001

    def test_the_buttons_fit_in_a_narrow_window(self):
        """La prova dal lato di chi guarda: a 700 pixel i tre pulsanti ci stanno tutti.

        700 è più stretto della finestra delle impostazioni (1100), quindi se passa questa la
        finestra vera non ha scuse.
        """
        from PySide6.QtWidgets import QPushButton

        elenco = self._elenco("Dissuasore (uccelli e animali) · per: Cane · ogni 5 min al massimo, "
                              "40 volte al giorno · solo Porta · su Porta")
        elenco.resize(700, 200)
        elenco.show()
        self.app.processEvents()
        scheda = elenco._cards[0]                                   # noqa: SLF001
        self.addCleanup(elenco.hide)
        # **Prima si controlla che la prova stia provando qualcosa.** Se la scheda si fosse tenuta
        # la sua larghezza grande, i pulsanti ci starebbero dentro per forza e questa prova sarebbe
        # verde sul codice rotto: il genere di prova che fa più danno di una rossa.
        self.assertLessEqual(scheda.width(), 760,
                             f"la scheda non si è ristretta ({scheda.width()}px): la prova non "
                             "direbbe niente")
        pulsanti = scheda.findChildren(QPushButton)
        self.assertEqual(len(pulsanti), 3, "sono spariti i pulsanti invece di starci")
        for b in pulsanti:
            destra = b.mapTo(scheda, b.rect().topRight()).x()
            self.assertLessEqual(destra, scheda.width(),
                                 f"«{b.text()}» finisce a {destra}px in una scheda larga "
                                 f"{scheda.width()}px: fuori dal bordo non si vede che esiste")

    def test_a_full_row_puts_the_description_under_the_title(self):
        """Il modo non compatto, quello scelto per le Azioni: il grigio sta **sotto** il titolo.

        Che è quello che ha chiesto Marco — *«vai a capo con le descrizioni in grigio»* — e che per
        le Azioni è anche l'unica forma che regge: una descrizione come «Dissuasore (uccelli e
        animali) · per: Cane · ogni 5 min al massimo, 40 volte al giorno · solo Porta · su Porta»
        accanto a un titolo non ci sta a nessuna larghezza ragionevole.
        """
        from PySide6.QtWidgets import QLabel

        elenco = self._elenco("Dissuasore (uccelli e animali) · per: Cane · solo Porta",
                              compatta=False)
        elenco.resize(700, 300)
        elenco.show()
        self.addCleanup(elenco.hide)
        self.app.processEvents()
        scheda = elenco._cards[0]                                           # noqa: SLF001
        sotto = elenco._subs[0]                                             # noqa: SLF001
        titolo = next(e for e in scheda.findChildren(QLabel)
                      if e.objectName() == "cardTitle")
        self.assertGreater(sotto.mapTo(scheda, sotto.rect().topLeft()).y(),
                           titolo.mapTo(scheda, titolo.rect().topLeft()).y(),
                           "la descrizione è accanto al titolo invece che sotto")
        self.assertTrue(sotto.wordWrap(), "e deve andare a capo, non spingere la scheda")


class LaSchedaDelMicrofonoChiedeConQualeCameraTest(unittest.TestCase):
    """La tendina «Fotografa con» sta sulla scheda del microfono, e solo quando serve.

    La regola — *quando* chiedere — sta in `riga_del_microfono` ed è provata là, senza Qt. Qui si
    prova la parte che solo Qt può dire: che la scheda **obbedisce** alla regola invece di
    rifarsela, e che muovere la tendina dice a Mirto quale camera, e non un indice.
    """

    @classmethod
    def setUpClass(cls):
        try:
            from PySide6.QtWidgets import QApplication
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"senza PySide6 non c'è niente da disporre ({exc})") from exc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def _scheda(self, camere, camera="", acceso=True):
        from mirto.gui.sistema import riga_del_microfono
        from mirto.gui.widgets import MicCard

        riga = riga_del_microfono(acceso, {"id": "mac", "live": True, "level": 0.2, "error": ""},
                                  "", camere, camera)
        self.assertEqual(riga["id"], "mac")      # da cui l'id nel segnale, più sotto
        scheda = MicCard(riga)
        self.addCleanup(scheda.deleteLater)
        scheda.show()
        self.addCleanup(scheda.hide)
        self.app.processEvents()
        return scheda

    def test_with_one_camera_the_row_is_not_there(self):
        scheda = self._scheda([("local:0", "FaceTime HD")])
        # `isHidden()` e non `isVisible()`: `isVisible()` guarda anche i genitori, e nelle prove
        # risponde sempre «no» — un guardiano del progetto lo ricorda a chi lo scrive di nuovo.
        self.assertTrue(scheda.camera_riga.isHidden(),
                        "una tendina con una voce sola è una domanda finta")

    def test_with_two_cameras_the_row_is_there(self):
        scheda = self._scheda([("local:0", "FaceTime HD"), ("local:1", "USB")])
        self.assertFalse(scheda.camera_riga.isHidden())
        # «La prima» in cima: è il valore vuoto, cioè *decidi tu*, ed è quello che vale finché
        # nessuno ha scelto. Senza quella voce, una scelta non si potrebbe disfare.
        self.assertEqual(scheda.camera_box.itemData(0), "")
        self.assertEqual([scheda.camera_box.itemData(i) for i in range(scheda.camera_box.count())],
                         ["", "local:0", "local:1"])

    def test_choosing_says_which_camera_not_which_row(self):
        """Il segnale porta l'id della camera: un indice si sposta da sé quando una camera si
        spegne, e la scelta finirebbe su un'altra stanza senza che nessuno abbia toccato niente."""
        scheda = self._scheda([("local:0", "FaceTime HD"), ("local:1", "USB")])
        detto = []
        scheda.camera_scelta.connect(lambda mic, cam: detto.append((mic, cam)))
        scheda.camera_box.setCurrentIndex(2)
        self.app.processEvents()
        self.assertEqual(detto, [("mac", "local:1")])

    def test_redrawing_the_card_does_not_look_like_a_choice(self):
        """Un giro di aggiornamento non è un gesto: se lo fosse, la scelta tornerebbe indietro da
        sola sotto le dita di chi l'ha appena fatta — lo stesso difetto del pannello audio."""
        scheda = self._scheda([("local:0", "A"), ("local:1", "B")], camera="local:1")
        detto = []
        scheda.camera_scelta.connect(lambda mic, cam: detto.append((mic, cam)))
        scheda.update_mic(dict(scheda.mic))
        self.app.processEvents()
        self.assertEqual(detto, [], "ridisegnare la scheda ha scritto la configurazione")
        self.assertEqual(scheda.camera_box.currentData(), "local:1",
                         "e la scelta di prima deve restare dov'era")


if __name__ == "__main__":
    unittest.main()
