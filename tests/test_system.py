# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
import os
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mirto.system import autostart, sonno


class AutostartMacTest(unittest.TestCase):
    def test_launch_agent(self):
        """Il LaunchAgent che scriviamo su un Mac, provato anche dove un Mac non c'è.

        ``MIRTO_DATA_DIR`` non è un dettaglio da prova: senza, ``set_enabled`` crea la cartella dei
        registri **vera**, dentro la casa di chi sta provando, e su Windows ci arriva passando da
        ``platformdirs``, che lì legge il registro di sistema.
        """
        with tempfile.TemporaryDirectory() as home, \
                mock.patch.dict(os.environ, {"MIRTO_DATA_DIR": str(Path(home) / "dati")}), \
                mock.patch.object(autostart, "sistema", lambda: "darwin"), \
                mock.patch.object(autostart.Path, "home", return_value=Path(home)), \
                mock.patch.object(autostart.subprocess, "run") as run:
            self.assertFalse(autostart.is_enabled())
            autostart.set_enabled(True)
            plist = plistlib.loads(autostart._plist_path().read_bytes())
            self.assertEqual(plist["Label"], "it.mirto.app")
            self.assertTrue(plist["RunAtLoad"])
            self.assertEqual(plist["KeepAlive"], {"SuccessfulExit": False})
            self.assertEqual(plist["ProgramArguments"][-2:], ["-m", "mirto"])
            self.assertTrue(autostart.is_enabled())
            autostart.set_enabled(False)
            self.assertFalse(autostart.is_enabled())
            self.assertTrue(run.called)


if __name__ == "__main__":
    unittest.main()


class PortachiaviWifiTest(unittest.TestCase):
    """La password del Wi-Fi presa dal computer: i lettori di testo, e cosa chiede al sistema.

    Il consenso lo chiede il sistema operativo (il portachiavi su macOS, i privilegi su Windows): qui si
    prova che il comando giusto parta col nome giusto, che quello che torna venga ripulito, e che **la
    password non finisca nel registro**. Il resto si prova a mano, perché una finestra del portachiavi
    non si simula.
    """

    PROFILI_WIN = """
Interfacce sul sistema:

    Profilo tutti gli utenti     : CasaMia
    Profilo tutti gli utenti     : CasaMia_Ospiti
    Profilo tutti gli utenti     : Hotel Wifi
"""
    CHIAVE_WIN = """
Impostazioni di sicurezza
-------------------------
    Autenticazione         : WPA2-Personal
    Crittografia           : CCMP
    Chiave di sicurezza    : Presente
    Contenuto chiave       : unapasswordlunga
"""
    CHIAVE_WIN_EN = """
Security settings
-----------------
    Authentication         : WPA2-Personal
    Cipher                 : CCMP
    Security key           : Present
    Key Content            : unapasswordlunga
"""
    RETI_MAC = """Preferred networks on en0:
	CasaMia
	CasaMia_Ospiti
	iPhone di Marco
"""

    def test_the_windows_profiles_are_read_in_any_language(self):
        from mirto.system import portachiavi

        self.assertEqual(portachiavi.reti_da_netsh(self.PROFILI_WIN),
                         ["CasaMia", "CasaMia_Ospiti", "Hotel Wifi"])
        self.assertEqual(portachiavi.chiave_da_netsh(self.CHIAVE_WIN), "unapasswordlunga")
        self.assertEqual(portachiavi.chiave_da_netsh(self.CHIAVE_WIN_EN), "unapasswordlunga",
                         "un Windows in inglese scrive «Key Content»")

    def test_a_profile_without_the_key_gives_nothing(self):
        """Senza privilegi Windows stampa tutto il resto e non la chiave: non si inventa una password."""
        from mirto.system import portachiavi

        senza = self.CHIAVE_WIN.replace("    Contenuto chiave       : unapasswordlunga", "")
        self.assertEqual(portachiavi.chiave_da_netsh(senza), "")
        self.assertEqual(portachiavi.chiave_da_netsh(""), "")

    def test_the_mac_networks_are_read_without_the_title(self):
        from mirto.system import portachiavi

        self.assertEqual(portachiavi.reti_da_networksetup(self.RETI_MAC),
                         ["CasaMia", "CasaMia_Ospiti", "iPhone di Marco"])
        self.assertEqual(portachiavi.reti_da_networksetup(""), [])

    def test_the_linux_wifi_connections_are_told_apart(self):
        from mirto.system import portachiavi

        testo = "CasaMia:802-11-wireless\nCavo:802-3-ethernet\nCasaMia_Ospiti:802-11-wireless\n"
        self.assertEqual(portachiavi.reti_da_nmcli(testo), ["CasaMia", "CasaMia_Ospiti"])

    def test_the_password_is_asked_with_the_right_command_and_never_logged(self):
        import logging
        from unittest import mock

        from mirto.system import portachiavi

        chiamate = []

        def finto(cmd, timeout=30):
            chiamate.append(list(cmd))
            return 0, "unapasswordlunga\n"

        with mock.patch.object(portachiavi, "_esegui", finto), \
                mock.patch.object(portachiavi, "sistema", lambda: "darwin"), \
                self.assertLogs("mirto.system.portachiavi", level=logging.INFO) as registro:
            self.assertEqual(portachiavi.password_di("CasaMia"), "unapasswordlunga",
                             "il capoverso finale va via: finirebbe dentro la password")
        self.assertIn("find-generic-password", chiamate[0][1])
        self.assertIn("CasaMia", chiamate[0])
        scritto = "\n".join(registro.output)
        self.assertIn("CasaMia", scritto, "nel registro il nome della rete ci può stare")
        self.assertNotIn("unapasswordlunga", scritto, "la password nel registro non ci va mai")

    def test_an_ssid_that_is_empty_asks_nothing(self):
        from unittest import mock

        from mirto.system import portachiavi

        chiamate = []
        with mock.patch.object(portachiavi, "_esegui", lambda *a, **k: chiamate.append(a) or (0, "x")):
            self.assertEqual(portachiavi.password_di("  "), "")
        self.assertEqual(chiamate, [])

    def test_a_command_that_is_not_there_is_not_a_crash(self):
        from unittest import mock

        from mirto.system import portachiavi

        def esplode(*_a, **_k):
            raise FileNotFoundError("netsh")

        with mock.patch.object(portachiavi.subprocess, "run", esplode):
            self.assertEqual(portachiavi._esegui(["netsh"]), (1, ""))
            self.assertEqual(portachiavi.reti_conosciute(), [])

    def test_why_not_says_something_useful_on_every_system(self):
        from unittest import mock

        from mirto.system import portachiavi

        for nome in ("darwin", "win32", "linux"):
            with mock.patch.object(portachiavi, "sistema", lambda n=nome: n):
                self.assertGreater(len(portachiavi.perche_no()), 20, nome)
                self.assertTrue(portachiavi.supportato(), nome)


class ChiSiAccorgeCheIlComputerHaDormitoTest(unittest.TestCase):
    """**La notte fra il 12 e il 13/12/2026**, MacBook col coperchio chiuso e a batteria.

    Al mattino sul Mac c'erano 17 minuti di video su 540. Il registro dell'alimentazione di macOS
    diceva ventinove periodi di sonno per almeno sei ore e mezza — quindici-diciotto minuti per
    volta, con risvegli di due secondi. E per tutta la notte ``caffeinate`` ha tenuto tre richieste
    di non dormire, con tanto di scritta «THE CAFFEINATE TOOL IS PREVENTING SLEEP». Col coperchio
    chiuso e a batteria macOS le ignora.

    Mirto però scriveva «Sospensione del Mac disattivata finché Mirto è attivo». Una rassicurazione
    falsa in un programma di sorveglianza non produce un guasto che si vede: produce una notte che
    nessuno ha guardato, e di cui non ti accorgi mai.

    Da qui la regola: **non si chiede al sistema se dormirà, si guarda se ha dormito.**
    """

    def test_un_giro_normale_non_e_un_sonno(self):
        s = sonno.Sonno()
        self.assertEqual(s.batti(1000.0), 0.0, "il primo giro non ha un prima: non si misura sul nulla")
        self.assertEqual(s.batti(1015.0), 0.0)
        self.assertEqual(s.batti(1032.0), 0.0, "due secondi di ritardo su una macchina carica sono normali")
        self.assertEqual(s.quante(1100.0), 0)
        self.assertEqual(s.in_parole(1100.0), "", "si allarma per niente")

    def test_un_quarto_d_ora_di_salto_e_un_sonno(self):
        """Il sonno più corto di quella notte è stato di novecento secondi, il giro ne dura quindici:
        fra i due c'è un abisso, e la soglia sta comoda dentro l'abisso."""
        s = sonno.Sonno()
        s.batti(1000.0)
        dormito = s.batti(1900.0)
        self.assertAlmostEqual(dormito, 900.0 - sonno.PASSO, delta=0.01,
                               msg="conta come dormito anche il tempo che il giro doveva durare")
        self.assertEqual(s.quante(1900.0), 1)

    def test_la_notte_di_marco_raccontata_come_la_leggerebbe_lui(self):
        """Ventinove sonni da un quarto d'ora: il numero che deve uscire è «quante ore di casa non
        guardata», non «quanti risvegli»."""
        s = sonno.Sonno()
        t = 0.0
        s.batti(t)
        for _ in range(29):
            t += 900.0
            s.batti(t)
            t += 15.0
            s.batti(t)
        self.assertEqual(s.quante(t), 29)
        self.assertAlmostEqual(s.ore(t), 29 * (900 - sonno.PASSO) / 3600, places=2)
        riga = s.in_parole(t)
        self.assertIn("7 ore e", riga)
        self.assertIn("29", riga)
        self.assertIn("non sorvegliava", riga, "dice che ha dormito e non dice cosa vuol dire")

    def test_un_sonno_solo_si_dice_al_singolare(self):
        s = sonno.Sonno()
        s.batti(0.0)
        s.batti(3615.0)
        riga = s.in_parole(3615.0)
        self.assertIn("1 ore e 0 minuti", riga)
        self.assertNotIn("riprese", riga, "«in 1 riprese» non lo direbbe nessuno")

    def test_quello_che_e_uscito_dalla_finestra_non_si_conta_piu(self):
        """«Nelle ultime dodici ore» deve voler dire quello: se no la riga resta accesa per sempre
        e domani parla di stanotte."""
        s = sonno.Sonno(finestra=3600.0)
        s.batti(0.0)
        s.batti(900.0)
        self.assertEqual(s.quante(900.0), 1)
        self.assertEqual(s.quante(900.0 + 3600.0 + 1), 0)
        self.assertEqual(s.in_parole(900.0 + 3600.0 + 1), "")

    def test_non_guarda_orologi_per_conto_suo(self):
        """Gli si dice che ora è, e risponde: così si prova per intero su un tavolo, senza
        addormentare niente e senza aspettare una notte."""
        import inspect
        sorgente = inspect.getsource(sonno)
        self.assertNotIn("time.time", sorgente, "legge l'orologio da sé: non si può più provare a tavolino")
        self.assertNotIn("import time", sorgente)
