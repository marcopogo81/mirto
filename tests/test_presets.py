# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
import unittest

from mirto.actions.engine import ActionSpec
from mirto.actions.presets import ACTION_KINDS, default_action, describe_action, load_actions, unique_name


class PresetsTest(unittest.TestCase):
    def test_default_actions_are_valid_and_prudent(self):
        for kind in ACTION_KINDS:
            spec = ActionSpec.from_dict(default_action("ingresso", "cmd", kind, f"Prova {kind}"))
            self.assertEqual(spec.node, "ingresso")
        self.assertEqual(default_action("n", "s", "siren", "S")["mode"], "confirm")
        self.assertEqual(default_action("n", "u", "generic", "U")["mode"], "confirm")
        self.assertEqual(default_action("n", "l", "light", "L")["mode"], "auto")

    def test_load_normalizes_and_drops_orphans_and_invalid(self):
        items = [
            {"name": "Luci", "node": "a", "action": "luci", "kind": "Light", "mode": "AUTO"},
            {"name": "Vecchia", "node": "rimosso", "action": "x", "kind": "light"},
            {"name": "Rotta", "node": "a", "action": "x", "kind": "laser"},
        ]
        keep, dropped = load_actions(items, {"a"})
        self.assertEqual([a["name"] for a in keep], ["Luci"])
        self.assertEqual(keep[0]["kind"], "light")
        self.assertEqual(keep[0]["mode"], "auto")
        self.assertEqual(dropped, ["Vecchia", "Rotta"])

    def test_unique_name_and_description(self):
        self.assertEqual(unique_name("Luci – Ingresso", {"Luci – Ingresso"}), "Luci – Ingresso (2)")
        text = describe_action({"name": "Sirena", "kind": "siren", "mode": "confirm", "duration": 60, "delay": 10})
        self.assertIn("chiede conferma su Telegram", text)
        self.assertIn("60 s dopo 10 s", text)
        self.assertIn("solo a comando", describe_action({"name": "Microfono", "kind": "audio"}))

    def test_legacy_and_unknown_node_kinds(self):
        from mirto.actions.presets import kind_from_node
        self.assertEqual(kind_from_node("siren"), "siren")
        self.assertEqual(kind_from_node("fog"), "generic")
        self.assertEqual(kind_from_node("qualcosa"), "generic")
        keep, _dropped = load_actions([{"name": "Vecchia", "node": "a", "action": "x", "kind": "lock",
                                        "mode": "auto", "close_action": "chiudi"}], {"a"})
        self.assertEqual((keep[0]["kind"], keep[0]["mode"]), ("generic", "confirm"))
        self.assertNotIn("close_action", keep[0])




class MatchNodeCamerasTest(unittest.TestCase):
    def test_camera_linked_to_node(self):
        from mirto.actions.presets import match_node_cameras
        nodes = [{"id": "ingresso", "name": "Ingresso", "url": "https://mirto-ingresso.local:8443",
                  "info": {"host": "mirto-ingresso.local", "indirizzi": ["192.168.1.18"],
                           "camere": [{"percorso": "/cam", "porta": 8554, "in_linea": True}]}},
                 {"id": "garage", "name": "Garage", "url": "https://garage.local:8443", "info": {}}]
        nets = [{"id": "ingresso", "url": "rtsp://192.168.1.18:8554/cam",
                 "mdns": "Mirto Cam mirto-ingresso._rtsp._tcp.local."},
                {"id": "giardino", "url": "rtsp://10.0.0.5:554/stream1"}]
        cam_to_node, node_cams = match_node_cameras(nets, nodes)
        self.assertEqual(cam_to_node, {"net:ingresso": "ingresso"})
        self.assertEqual(node_cams["ingresso"][0]["cam_id"], "net:ingresso")
        self.assertNotIn("garage", node_cams)
        # stessa camera con indirizzo diverso (es. cavo) ma annuncio mDNS dello stesso Raspberry
        nets[0]["url"] = "rtsp://192.168.2.2:8554/cam"
        nets[0]["mdns"] = "Mirto Cam mirto-ingresso #2._rtsp._tcp.local."
        self.assertEqual(match_node_cameras(nets, nodes)[0], {"net:ingresso": "ingresso"})
        # camera del nodo non ancora aggiunta a Mirto
        _, node_cams = match_node_cameras(nets[1:], nodes)
        self.assertIsNone(node_cams["ingresso"][0]["cam_id"])


class LaLibreriaEPerScopiTest(unittest.TestCase):
    """La libreria propone **scopi**, non comandi del nodo (26/10).

    Marco: *«come faccio a creare un'azione campanello sempre attiva se non posso scegliere la
    tipologia di azione? in base al suono che uso?»* e poi *«possiamo preimpostare nella libreria
    queste azioni»*. Prima la libreria era un'azione per ogni comando — «Sirena – Ingresso», «Audio
    generato – Garage» — cioe' una libreria di dispositivi: diceva cosa sa fare il nodo, non a cosa
    serve a te. Per farsi un campanello bisognava sapere tre cose che il programma sa gia'.
    """

    COMANDI = [{"nome": "sirena", "tipo": "siren"},
               {"nome": "dissuasore", "tipo": "deterrent"},
               {"nome": "audio_generato", "tipo": "deterrent"},
               {"nome": "luce_prova", "tipo": "light"}]

    def _per_scopo(self, comandi=None, taken=()):
        from mirto.actions.presets import proposte_per_scopo

        pronte = proposte_per_scopo("ingresso", "Ingresso", self.COMANDI if comandi is None else comandi,
                                    set(taken))
        return {a["quando"] + ":" + a["action"]: a for a in pronte}, pronte

    def test_the_purposes_come_out_of_one_node(self):
        """Erano quattro fino al 19/12; da allora il dissuasore e' tre — gatti, cani, uccelli —
        perche' la scelta dell'animale si fa prendendolo, non aprendolo dopo. La chiave di questo
        dizionario e' «quando:comando», quindi i tre dissuasori ci stanno **una volta sola**: per
        contarli serve la lista."""
        per, pronte = self._per_scopo()
        self.assertEqual(len(pronte), 6, sorted(a["name"] for a in pronte))
        self.assertIn("protetta:sirena", per, "antifurto: la sirena, a casa protetta")
        self.assertIn("sempre:audio_generato", per, "campanello: un suono, a casa aperta")
        self.assertIn("sempre:dissuasore", per, "dissuasore: animali")
        self.assertIn("prank:audio_generato", per, "scherzo")
        dissuasori = [a for a in pronte if a["action"] == "dissuasore"]
        self.assertEqual(len(dissuasori), 3, [a["name"] for a in dissuasori])
        self.assertEqual(sorted(tuple(a["targets"]) for a in dissuasori),
                         sorted([("cat",), ("dog",), ("bird:pigeon", "bird:corvid")]))

    def test_every_ready_action_is_valid_for_the_engine(self):
        """Una proposta che il motore rifiuta e' peggio di nessuna proposta: la importi e sparisce."""
        _per, pronte = self._per_scopo()
        for a in pronte:
            spec = ActionSpec.from_dict(a)
            self.assertTrue(spec.targets, f"{a['name']} non riconosce niente")
            self.assertEqual(spec.quando, a["quando"], a["name"])

    def test_the_doorbell_is_not_a_deterrent(self):
        """Un dissuasore con «persona» fra gli obiettivi non e' un dissuasore -- regola di sempre --
        quindi un campanello nasce «generica», e va bene: cambia solo quali limiti ha."""
        per, _p = self._per_scopo()
        campanello = per["sempre:audio_generato"]
        self.assertEqual(ActionSpec.from_dict(campanello).kind, "generic")
        self.assertIn("person", campanello["targets"])

    def test_the_prank_arrives_switched_off_with_the_person_ticked(self):
        """Scelta di Marco, 26/10: completa ma spenta. Senza «persona» non servirebbe a niente -- e'
        l'unica azione a cui e' permessa -- ma un'azione puntata su una persona non si accende da
        sola a un clic di distanza."""
        per, _p = self._per_scopo()
        prank = per["prank:audio_generato"]
        self.assertFalse(prank["enabled"], "arriva spenta: la si legge, poi la si accende")
        self.assertIn("person", prank["targets"])
        self.assertEqual(ActionSpec.from_dict(prank).kind, "deterrent",
                         "ed e' l'unico dissuasore che tiene «persona»")

    def test_a_node_without_generated_audio_falls_back_to_the_deterrent(self):
        """L'ordine dentro SCOPI e' una preferenza, non un vincolo: un jingle e' meglio di uno sparo
        per un campanello, ma su un nodo che non ce l'ha lo sparo e' meglio di niente."""
        senza = [c for c in self.COMANDI if c["nome"] != "audio_generato"]
        per, _p = self._per_scopo(senza)
        self.assertIn("sempre:dissuasore", per)
        self.assertIn("prank:dissuasore", per)

    def test_a_node_that_cannot_do_something_is_not_offered_it(self):
        """Una voce che quel nodo non puo' eseguire e' una promessa che si scopre dopo averla
        importata."""
        per, pronte = self._per_scopo([{"nome": "luce_prova", "tipo": "light"}])
        self.assertEqual(pronte, [], sorted(per))

    def test_two_nodes_do_not_propose_the_same_name(self):
        from mirto.actions.presets import proposte_per_scopo

        primi = proposte_per_scopo("ingresso", "Ingresso", self.COMANDI, set())
        nomi = {a["name"] for a in primi}
        secondi = proposte_per_scopo("ingresso", "Ingresso", self.COMANDI, nomi)
        self.assertFalse(nomi & {a["name"] for a in secondi}, "un nome ripetuto non si puo' salvare")

    def test_the_library_does_not_swallow_two_purposes_of_one_command(self):
        """Campanello e scherzo possono suonare lo stesso jingle: li distingue solo «quando».

        La chiave dei doppioni era `comando|tipo`, e con due scopi sullo stesso comando il secondo si
        mangiava il primo -- in libreria compariva una voce sola, scelta dall'ordine di lettura.
        """
        from mirto.actions.pannello_azioni import libreria_aggregata

        _per, pronte = self._per_scopo()
        voci = libreria_aggregata({"ingresso": pronte})
        self.assertEqual(len(voci), 6, [v["titolo"] for v in voci])   # 4 + i due dissuasori in piu' (19/12)

    def test_the_same_purpose_on_two_nodes_is_one_entry(self):
        """Quello che la libreria aggregata faceva gia' (24/10) deve continuare a valere."""
        from mirto.actions.pannello_azioni import libreria_aggregata
        from mirto.actions.presets import proposte_per_scopo

        a = proposte_per_scopo("ingresso", "Ingresso", self.COMANDI, set())
        b = proposte_per_scopo("garage", "Garage", self.COMANDI, {x["name"] for x in a})
        voci = libreria_aggregata({"ingresso": a, "garage": b})
        self.assertEqual(len(voci), 6, "sei scopi su due nodi, non dodici")
        self.assertTrue(all(len(v["nodi"]) == 2 for v in voci))

    def test_the_commands_the_library_asks_for_exist_on_the_node(self):
        """Se il nodo rinomina un comando, la libreria si svuota **in silenzio**.

        E' il difetto piu' brutto possibile qui: nessun errore, nessuna prova rossa, solo una finestra
        che dice «hai gia' importato tutte le azioni pronte». Quindi i nomi si rileggono dal codice
        del nodo, come il guardiano #11 fa con le rotte.
        """
        import re
        from pathlib import Path

        from mirto.actions.presets import SCOPI

        sorgente = (Path(__file__).resolve().parents[1] / "node" / "mirto_node" / "__main__.py"
                    ).read_text(encoding="utf-8")
        dichiarati = set(re.findall(r'devices\[?"(\w+)"\]?', sorgente))
        dichiarati |= set(re.findall(r'devices = \{"(\w+)"', sorgente))
        self.assertIn("sirena", dichiarati, "la lettura del codice del nodo non ha funzionato")
        from mirto.actions.presets import SENZA_COMANDO

        for chiave, _nome, comandi, _cat in SCOPI:
            if chiave in SENZA_COMANDO:
                # Comanda un dispositivo di casa, non il nodo: non c'e' nessun comando da cercare
                # nel codice del Raspberry. Il suo «c'e' quello che serve?» e' un altro — che la
                # domotica sia configurata — e lo guarda `proposte_per_scopo`.
                continue
            self.assertTrue(set(comandi) & dichiarati,
                            f"lo scopo «{chiave}» chiede {comandi}, che il nodo non dichiara piu'")


class QuandoSiLeggeNellaRigaTest(unittest.TestCase):
    """«Quando e' attiva» nella riga leggibile: non c'era, ed e' la differenza fra due voci."""

    def test_the_line_says_when_the_action_is_active(self):
        from mirto.actions.presets import azione_per_scopo

        self.assertIn("solo a casa protetta",
                      describe_action(azione_per_scopo("antifurto", "n1", "sirena", "A")))
        self.assertIn("anche a casa aperta",
                      describe_action(azione_per_scopo("campanello", "n1", "audio_generato", "B")))
        self.assertIn("Prank", describe_action(azione_per_scopo("prank", "n1", "dissuasore", "C")))

    def test_a_prank_is_not_given_limits_it_does_not_have(self):
        """Un prank non ha pausa ne' tetto giornaliero: scriverglieli accanto sarebbe la riga che
        dice il contrario di quello che fa."""
        from mirto.actions.presets import azione_per_scopo

        riga = describe_action(azione_per_scopo("prank", "n1", "dissuasore", "C"))
        self.assertNotIn("volte al giorno", riga)
        riga_dissuasore = describe_action(azione_per_scopo("dissuasore_uccelli", "n1", "dissuasore", "D"))
        self.assertIn("volte al giorno", riga_dissuasore, "dove valgono, si dicono")

    def test_the_pause_of_an_always_on_action_is_written_too(self):
        """Un campanello che non risuona entro un minuto lo fa per la pausa, e finche' non era
        scritta da nessuna parte sembrava un difetto del campanello."""
        from mirto.actions.presets import azione_per_scopo

        riga = describe_action(azione_per_scopo("campanello", "n1", "audio_generato", "B"))
        self.assertIn("una volta al minuto", riga)


class ChristmasIsComingTest(unittest.TestCase):
    """La voce di Natale in libreria: chiesta da Marco il 6/12, e ha una regola tutta sua.

    Marco voleva «un file audio con il classico OH OH OH e i campanelli della slitta», e proponeva di
    cercarne uno senza copyright o di linkarlo senza distribuirlo. Non e' servito nessuno dei due: il
    nodo i suoni li **compone** (`natale_pcm`), come gia' faceva per UFO, jingle e Matrix — nessuna
    cartella, nessun file, nessuna licenza da verificare, e niente che distribuiamo noi.

    La regola che la distingue da tutte le altre voci: **e' l'unica che sceglie il suono**. Le altre
    lasciano decidere al nodo, e va bene — un campanello suona quello che c'e'. Senza i sonagli pero'
    non c'e' Natale, quindi se il nodo non ha quel suono la voce **non compare**: una libreria piu'
    corta di una voce e' meglio di una voce che, importata, risponde «suono non presente sul nodo».
    """

    SENZA = [{"nome": "sirena", "tipo": "siren"},
             {"nome": "audio_generato", "tipo": "deterrent", "suoni": ["ufo", "jingle", "matrix"]}]
    CON = [{"nome": "sirena", "tipo": "siren"},
           {"nome": "audio_generato", "tipo": "deterrent",
            "suoni": ["ufo", "jingle", "matrix", "natale"]}]

    def _per_nome(self, comandi):
        from mirto.actions.presets import proposte_per_scopo

        return {a["name"]: a for a in proposte_per_scopo("ingresso", "Ingresso", comandi, set())}

    def _natale(self, comandi=None):
        per = self._per_nome(self.CON if comandi is None else comandi)
        voci = [a for n, a in per.items() if "Christmas" in n]
        return voci[0] if voci else None

    def test_an_old_node_is_not_offered_a_christmas_it_cannot_play(self):
        self.assertIsNone(self._natale(self.SENZA),
                          "proposto un Natale a un nodo senza il suono: si scopre importandolo")

    def test_a_node_with_the_sound_gets_the_library_entry(self):
        self.assertIsNotNone(self._natale(), sorted(self._per_nome(self.CON)))

    def test_it_is_the_only_entry_that_picks_its_own_sound(self):
        """Le altre lasciano scegliere al nodo: qui il suono **e'** la voce."""
        self.assertEqual(self._natale()["sounds"], ["natale"])
        campanello = next(a for n, a in self._per_nome(self.CON).items() if "Campanello" in n)
        self.assertFalse(campanello.get("sounds"), "il campanello non deve imporre un suono")

    def test_it_greets_a_person_at_an_open_house(self):
        """E' un campanello travestito: una persona, a casa aperta, un suono. Non un antifurto."""
        from mirto.actions.presets import tipologia_di

        natale = self._natale()
        self.assertEqual(natale["targets"], ["person"])
        self.assertEqual(natale["quando"], "sempre", "a casa protetta non saluterebbe nessuno")
        self.assertTrue(natale["enabled"], "una voce di stagione che arriva spenta si perde il Natale")
        self.assertEqual(tipologia_di(natale), "campanello",
                         "la tipologia si deduce e dev'essere quella giusta, non una quinta inventata")

    def test_it_asks_for_one_play_and_not_for_one_second(self):
        """Il difetto del 6/12: *«ha fatto solo un suono strozzato e basta»*.

        Avevo scritto `duration: 1` intendendo «una volta sola». Ma un'azione semplice manda al
        nodo dei **secondi**, e il nodo obbedisce: la melodia veniva tagliata dopo un secondo. La
        durata di un suono la sa solo il nodo, che e' quello che ce l'ha in mano — per questo dal
        23/10 esiste `volte`, e per questo la domanda nell'interfaccia e' «quante volte» e non «per
        quanto». Qui l'azione va in catena con un passo solo e `volte: 1`.

        La prova guarda tutte e due le facce: che ci sia il «quante volte», e che **non** ci sia una
        durata in secondi, perche' sarebbe di nuovo un numero che taglia un suono di cui non
        sappiamo la lunghezza.
        """
        natale = self._natale()
        passi = natale.get("passi") or []
        self.assertEqual(len(passi), 1, passi)
        self.assertEqual(passi[0].get("volte"), 1, passi[0])
        self.assertEqual(passi[0].get("suono"), "natale", passi[0])
        self.assertFalse(passi[0].get("durata"), "una durata in secondi taglierebbe la melodia")
        self.assertNotIn("duration", natale, "un'azione con una catena non deve portare anche i secondi")
        self.assertGreaterEqual(natale["cooldown"], 60)

    def test_christmas_does_not_shadow_the_doorbell(self):
        """Stesso comando e stesso «quando»: due voci diverse, e devono esserci tutte e due."""
        nomi = self._per_nome(self.CON)
        self.assertTrue(any("Campanello" in n for n in nomi), sorted(nomi))
        self.assertTrue(any("Christmas" in n for n in nomi), sorted(nomi))

class LaLibreriaNonSiMangiaUnaVoceTest(unittest.TestCase):
    """La prova che mi sarebbe servita: passare dall'**aggregatore**, non solo dal produttore.

    Il 6/12 «🎄 Christmas is coming» non compariva in libreria, e le mie prove erano tutte verdi:
    guardavano `proposte_per_scopo`, che la proposta la faceva benissimo. Si perdeva un passo dopo.

    `libreria_aggregata` raggruppa le proposte per «cosa fanno», e la chiave era
    `comando|tipo|quando`. Il Natale e il campanello hanno la stessa identica terna —
    `audio_generato|generic|sempre` — e si distinguono **solo** per il suono scelto. Risultato: il
    Natale finiva dentro la voce del campanello, spariva dall'elenco, e lo stesso nodo veniva
    contato due volte, cosi' che con un nodo solo si leggeva «presente su 2 nodi». Quel numero
    sbagliato era l'unica cosa visibile del difetto.

    Questa volta la chiave porta dentro anche il suono, e la prova guarda quello che vede chi apre
    la finestra: **quante voci** e **con che nomi**.
    """

    COMANDI = [{"nome": "sirena", "tipo": "siren"},
               {"nome": "dissuasore", "tipo": "deterrent"},
               {"nome": "audio_generato", "tipo": "deterrent",
                "suoni": ["jingle", "matrix", "natale", "ufo"]}]

    def _voci(self, nodi=("porta",)):
        from mirto.actions.pannello_azioni import libreria_aggregata
        from mirto.actions.presets import proposte_per_scopo

        per_nodo, presi = {}, set()
        for nid in nodi:
            pronte = proposte_per_scopo(nid, nid.capitalize(), self.COMANDI, presi)
            presi |= {a["name"] for a in pronte}
            per_nodo[nid] = pronte
        return libreria_aggregata(per_nodo)

    def test_christmas_survives_the_aggregation(self):
        titoli = [v["titolo"] for v in self._voci()]
        self.assertTrue(any("Christmas" in x for x in titoli), titoli)
        self.assertTrue(any("Campanello" in x for x in titoli), titoli)

    def test_every_purpose_gets_its_own_entry(self):
        """Cinque scopi su un nodo che sa farli tutti: cinque voci, non quattro."""
        self.assertEqual(len(self._voci()), 7, [v["titolo"] for v in self._voci()])

    def test_one_node_is_never_counted_twice(self):
        """Il sintomo visibile: «presente su 2 nodi» con un nodo solo."""
        for voce in self._voci():
            self.assertEqual(len(voce["nodi"]), len(set(voce["nodi"])),
                             f"«{voce['titolo']}» conta lo stesso nodo piu' volte: {voce['nodi']}")
            self.assertEqual(voce["nodi"], ["porta"], voce["titolo"])

    def test_two_nodes_that_do_the_same_thing_share_one_entry(self):
        """Quello che l'aggregatore deve continuare a fare: una voce, due nodi dentro."""
        voci = {v["titolo"]: v for v in self._voci(("porta", "garage"))}
        natale = next(v for n, v in voci.items() if "Christmas" in n)
        self.assertEqual(sorted(natale["nodi"]), ["garage", "porta"])
        self.assertEqual(len(voci), 7, sorted(voci))


class QuelloCheArrivaDavveroAlNodoTest(unittest.TestCase):
    """L'ultimo anello: non cosa scrivo nell'azione, ma **cosa riceve il nodo**.

    Il 6/12 il Natale e' uscito «strozzato»: la melodia tagliata dopo un secondo. Le prove erano
    verdi perche' guardavano il dizionario dell'azione; il difetto stava nel significato di quel
    numero una volta arrivato al nodo. E' lo stesso errore del giro prima — provare il pezzo invece
    della catena — fatto un anello piu' in la'. Quindi qui si guarda la chiamata.
    """

    def _chiamata(self, azione: dict) -> tuple:
        import tempfile
        import types
        from pathlib import Path

        from mirto.actions.engine import ActionEngine
        from mirto.config import Config
        from mirto.credentials import SecretStore

        class Cliente:
            def __init__(self):
                self.calls = []

            def activate(self, action, duration, event_id="", camera="", extra=None):
                self.calls.append((action, duration, dict(extra or {})))
                return {"esito": "ok"}

            def stop_all(self):
                return {"esito": "ok"}

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = Config(Path(tmp.name) / "c.yaml")
        cfg.set("actions.items", [azione])
        segreti = SecretStore()
        segreti._kr = None                                       # noqa: SLF001
        cliente = Cliente()
        core = types.SimpleNamespace(config=cfg, secrets=segreti, notifier=None)
        eng = ActionEngine(core, client_factory=lambda nd, s: cliente, clock=lambda: 1_800_000_000.0)
        self.addCleanup(eng.stop)
        eng.clients = {str(azione["node"]): cliente}
        eng._pool = types.SimpleNamespace(submit=lambda fn, *a: fn(*a), shutdown=lambda **k: None)  # noqa: SLF001
        import numpy as np

        from mirto.events import Event

        # `on_intrusion` e non `on_detection`: una persona *vista* non fa agire la casa, serve la
        # conferma forte. E' la porta da cui passa davvero un campanello.
        eng.on_intrusion(Event("cam1", "Ingresso", 0.9, np.zeros((10, 10, 3), np.uint8), label="person"))
        self.assertTrue(cliente.calls, "l'azione non e' partita: la prova non direbbe niente")
        return cliente.calls[0]

    def test_christmas_asks_the_node_for_one_play_not_for_one_second(self):
        from mirto.actions.presets import azione_per_scopo

        azione = azione_per_scopo("natale", "porta", "audio_generato", "Natale")
        comando, secondi, extra = self._chiamata(azione)
        self.assertEqual(comando, "audio_generato")
        self.assertEqual(extra.get("suono"), "natale")
        self.assertEqual(extra.get("volte"), 1,
                         f"al nodo non arriva «quante volte»: {extra}")
        self.assertFalse(0 < secondi < 5,
                         f"al nodo arriva una durata che taglia la melodia ({secondi} s): "
                         "quanto dura un suono lo sa solo il nodo")


class LaLibreriaProponeAnchePerQuestoComputerTest(unittest.TestCase):
    """Marco, 6/12: *«voglio vederle nella libreria azioni»* — le dieci spunte dei suoni.

    La libreria sapeva proporre solo quello che un **nodo** dichiara di saper fare, perché fino a
    oggi non c'era altro: ascoltare e avvisare lo sa fare anche questo computer, e un avviso non ha
    bisogno di nessun nodo.
    """

    def proposte(self, gia=None):
        from mirto.actions.presets import proposte_del_computer

        return proposte_del_computer(set(), gia)

    def test_una_voce_per_suono_e_nessun_suono_in_due_voci(self):
        """**Capovolge il 7/12**, e il perche' sta nel contesto, non nel gusto.

        Quel giorno Marco: *«inutile avere 12 righe per 12 eventi simili»*, e si fece una riga sola
        con dentro vetro, sirena e urla. Era una libreria **piatta**, dove dodici righe in fila sono
        dodici righe da leggere. Dal 19/12 le voci stanno dentro una categoria che si espande, e
        quella riga sola aveva mostrato il suo costo: *«Avvisi dei suoni: non si capisce cosa
        contenga»*. Separate si spengono anche una per una.

        Quello che **non** e' cambiato: nessun suono in due voci, altrimenti sarebbero due avvisi
        per lo stesso evento.
        """
        p = self.proposte()
        self.assertEqual(len(p), 10, f"una voce per suono: {[a['name'] for a in p]}")
        self.assertTrue(all(len(a["targets"]) == 1 for a in p),
                        f"una voce che ne ascolta due non si spegne da sola: {[a['targets'] for a in p]}")
        tutti = [t for a in p for t in a["targets"]]
        self.assertEqual(len(tutti), len(set(tutti)), f"un suono avvisa due volte: {tutti}")

    def test_ogni_suono_si_puo_spuntare_anche_nella_griglia(self):
        """Ogni suono deve restare raggiungibile **anche** dall'editor, non solo dalla libreria.

        Fino al 19/12 questa prova diceva un'altra cosa — che alcuni suoni *non* stavano in
        libreria e si prendevano solo dalla griglia — e pretendeva che l'insieme proposto fosse
        piu' piccolo di quello spuntabile. Quella regola non c'e' piu': la libreria li propone
        tutti, uno per voce. Quello che resta vero, e che vale la pena tenere fermo, e' che la
        griglia non ne perda nessuno: chi modifica un'azione deve poterli spuntare tutti.
        """
        from mirto.actions.pannello_azione import AUDIO, obiettivi_per_sorgente
        from mirto.audio.classes import SOUNDS, sound_key

        proposti = {t for a in self.proposte() for t in a["targets"]}
        # la griglia si costruisce dalle stesse voci che usa la finestra dell'azione
        from mirto.detection.labels import display_name
        voci = [(sound_key(k), display_name(sound_key(k))) for k in SOUNDS]
        nella_griglia = {k for k, _t in obiettivi_per_sorgente(voci, AUDIO)}
        mancanti = [k for k in (sound_key(x) for x in SOUNDS) if k not in nella_griglia]
        self.assertEqual(mancanti, [], "suoni che non si possono più spuntare da nessuna parte")
        self.assertEqual(nella_griglia, proposti,
                         "dal 19/12 la libreria propone esattamente i suoni che la griglia spunta")

    def test_each_entry_is_an_alert_with_no_node(self):
        from mirto.actions.blocchi import QUESTO_COMPUTER, avvisa_e_basta
        from mirto.actions.engine import ActionSpec
        from mirto.actions.presets import tipologia_di

        for a in self.proposte():
            self.assertEqual(a.get("node", ""), "", f"{a['name']} si è portata dietro un nodo")
            self.assertTrue(avvisa_e_basta(a), f"{a['name']} non è un avviso")
            self.assertEqual(tipologia_di(a), "avviso")
            self.assertEqual(ActionSpec.from_dict(a).dispositivi(), [QUESTO_COMPUTER])

    def test_only_the_smoke_alarm_beats_the_silence(self):
        """Era l'unico valore di `audio.always_notify`, e la ragione non è cambiata."""
        scavalcano = {a["name"] for a in self.proposte()
                      if a["passi"][0].get("anche_in_pausa")}
        self.assertEqual(len(scavalcano), 1, f"scavalcano il silenzio in {len(scavalcano)}: {scavalcano}")
        fumo = next(a for a in self.proposte() if a["targets"] == ["sound:smoke_alarm"])
        self.assertTrue(fumo["passi"][0].get("anche_in_pausa"))

    def test_a_sound_already_watched_comes_out_marked_not_missing(self):
        """Era «non viene riproposto», e dal 22/12 è «si vede, spento» — come i nodi.

        Il valore che la prima stesura proteggeva — non prendere due volte la stessa cosa — non è
        cambiato ed è ancora qui sotto. Quello che è cambiato è **come** si ottiene: toglierlo
        dall'elenco lasciava due categorie della stessa finestra a comportarsi in due modi, e in
        una libreria dove sparire vuol dire «ce l'hai» in metà delle righe e «non esiste»
        nell'altra metà non si impara niente, si indovina.
        """
        p = self.proposte(gia={"glass", "smoke_alarm"})
        quali = {t: a for a in p for t in a["targets"]}
        self.assertIn("sound:glass", quali, "non deve sparire: deve dire che c'è già")
        self.assertTrue(quali["sound:glass"].get("gia_presente"), quali["sound:glass"])
        self.assertIn("sound:alarm", quali)
        self.assertFalse(quali["sound:alarm"].get("gia_presente"),
                         "e quello che non hai resta prendibile")

    def test_due_avvisi_sono_due_voci_non_una(self):
        """La chiave dei doppioni non vedeva **cosa sentono**, e si sarebbero mangiate a vicenda.

        Hanno comando, tipo e «quando» identici (`avvisa|generic|sempre|`): l'unica cosa che le
        distingue sono gli obiettivi. Senza, in libreria sarebbe comparsa una voce sola — e con
        scritto accanto «presente su 2 nodi», che è il sintomo che il 6/12 mattina ha fatto trovare
        lo stesso difetto sul Natale. Erano dieci voci fino al 7/12; adesso sono due, e il difetto
        che la prova protegge è lo stesso.
        """
        from mirto.actions.blocchi import QUESTO_COMPUTER
        from mirto.actions.pannello_azioni import libreria_aggregata

        voci = libreria_aggregata({QUESTO_COMPUTER: self.proposte()})
        self.assertEqual(len(voci), len(self.proposte()))
        for v in voci:
            self.assertEqual(v["nodi"], [QUESTO_COMPUTER],
                             f"«{v['titolo']}» risulta su più dispositivi di quelli che ha")

    def test_the_library_says_where_in_words(self):
        """«computer:questo» è un identificativo: in un elenco ci va il nome di chi legge."""
        from mirto.actions.blocchi import QUESTO_COMPUTER
        from mirto.actions.pannello_azioni import (dove_si_fa, libreria_aggregata,
                                                   nomi_dispositivi, quante_volte_presente)

        from mirto.i18n import questo_computer

        nomi = nomi_dispositivi([{"id": "ingresso", "name": "Ingresso"}])
        # Il nome **c'è**, e dentro c'è la parola con cui si chiama il computer di chi legge: senza
        # questa riga la prova resterebbe verde anche togliendo la voce, perché il ripiego di
        # `nome_dispositivo` restituisce «questo» — che non ha i due punti e non dice niente.
        atteso = nomi[QUESTO_COMPUTER]
        self.assertIn(questo_computer(), atteso)
        voci = libreria_aggregata({QUESTO_COMPUTER: self.proposte()})
        for v in voci:
            self.assertEqual(quante_volte_presente(v, nomi), atteso)
        self.assertEqual(dove_si_fa(self.proposte()[0], nomi), atteso)
        # E quello che faceva prima deve continuare a farlo: un nodo si chiama col suo nome.
        self.assertEqual(dove_si_fa({"name": "X", "action": "sirena", "node": "ingresso",
                                     "targets": ["person"]}, nomi), "Ingresso")

    def test_an_imported_entry_really_notifies(self):
        """L'unica prova che conta: la voce della libreria, data al motore, **avvisa**.

        Le altre dicono che il dizionario ha la forma giusta. Questa lo prende e lo fa scattare: senza
        di lei potrebbero essere tutte d'accordo fra loro e sbagliate insieme — che in questa
        giornata è già successo una volta, col Natale che in libreria non compariva.
        """
        import numpy as np

        from mirto.actions.blocchi import blocchi_di, scatta
        from mirto.actions.engine import ActionSpec
        from mirto.events import Event

        vetro = next(a for a in self.proposte() if "sound:glass" in a["targets"])
        ev = Event("mic1", "Microfono", 0.9, np.zeros((4, 4, 3), np.uint8), label="sound:glass")
        self.assertTrue(scatta(blocchi_di(vetro), ev), "il suono non fa scattare la voce importata")
        spec = ActionSpec.from_dict(vetro)
        self.assertEqual([c["comando"] for c in spec.catena()], ["avvisa"])
        self.assertFalse(spec.fa_rumore_in_casa())
        altro = Event("mic1", "Microfono", 0.9, np.zeros((4, 4, 3), np.uint8), label="sound:dog")
        self.assertFalse(scatta(blocchi_di(vetro), altro), "scatta per un suono che non ha chiesto")

    def test_saving_from_the_window_does_not_lose_the_steps(self):
        """La scorciatoia «un passo solo si scrive come action + duration» perdeva quattro cose.

        Era vera a ottobre, quando un passo portava comando, durata, ripetizioni, pausa e suono.
        Nel frattempo un passo porta anche il **dispositivo** (23/10), «volte» (23/10), l'**uscita**
        (24/10) e «anche in pausa» (6/12): salvare dalla finestra li buttava via.

        Il caso peggiore non è l'avviso, è quello che nessuno ha mai provato perché servono due nodi:
        un'azione dell'ingresso il cui unico pezzo suona in garage tornava indietro senza il garage,
        e il comando sarebbe andato all'ingresso — la sirena nella stanza sbagliata.
        """
        from mirto.actions.pannello_catena import serve_la_catena
        from mirto.actions.passi import Passo

        self.assertFalse(serve_la_catena([Passo(comando="sirena", durata=30)]),
                         "un pezzo nudo deve restare «action» + «duration»: niente da convertire")
        for porta, passo in (("il dispositivo", Passo(comando="sirena", durata=30, dispositivo="nodo:garage")),
                             ("«volte»", Passo(comando="audio", volte=1)),
                             ("l'uscita", Passo(comando="audio", uscita="usb:Cassa")),
                             ("«anche in pausa»", Passo(comando="avvisa", anche_in_pausa=True))):
            self.assertTrue(serve_la_catena([passo]), f"salvando si perde {porta}")


if __name__ == "__main__":
    unittest.main()


class LeSpuntePortateNelleAzioniTest(unittest.TestCase):
    """Le dieci spunte dei suoni diventano azioni, una volta sola, al primo avvio.

    Marco, 6/12: *«per ora lo uso solo io Mirto, quindi possiamo spostare le spunte»*, e — scelte
    sue, chieste prima di cominciare — **due azioni** invece di dieci, e la conversione **da sé al
    primo avvio** invece che con un pulsante.

    Quello che una spunta non sapeva fare, e un'azione sì: spegnersi per un'ora, limitarsi a una
    fascia oraria, dire in elenco cosa fa, e — la cosa che nessuno poteva sapere — far capire perché
    un vetro rotto avvisa anche a casa aperta.
    """

    # I valori **veri** di serie: l'allarme fumo sta in tutt'e due le liste, e quella sovrapposizione
    # è il caso che conta. Con `watch` senza il fumo la prova resterebbe verde anche se le due azioni
    # se lo spartissero male — e nel vero vorrebbe dire due avvisi per un incendio.
    def config(self, watch=("glass", "smoke_alarm", "alarm", "scream"), always=("smoke_alarm",),
               azioni=()):
        import tempfile
        from pathlib import Path

        from mirto.config import Config

        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        c = Config(Path(d.name) / "config.yaml")
        c.set("audio", {**(c.get("audio") or {}), "watch": list(watch), "always_notify": list(always)})
        c.set("actions.items", list(azioni))
        return c

    def converti(self, c):
        from mirto.actions.presets import porta_le_spunte_nelle_azioni

        return porta_le_spunte_nelle_azioni(c)

    def test_la_conversione_avviene_una_volta_sola_anche_riaprendo_il_programma(self):
        """**Il 7/12 la configurazione di casa aveva otto avvisi dei suoni invece di due.**

        «Avvisi dei suoni», «(2)», «(3)», «(4)» e quattro allarmi fumo: la conversione ripartiva a
        ogni avvio. Il guardiano c'era — se le due chiavi non ci sono più, non si converte — ma non
        poteva funzionare, perché `Config.get` non distingue «non c'è» da «c'è il valore di serie»: i
        predefiniti si rifondono col file a ogni lettura, quindi `dimentica` le toglieva dal file e la
        lettura dopo le ritrovava. Il commento in `DEFAULTS` prometteva il contrario e nessuno aveva
        provato un secondo avvio. **Un valore di serie non può essere il seme di una conversione: non
        c'è modo di finirla.**

        La prova non chiama la conversione due volte di seguito: **salva e riapre**, perché è il
        riaprire che rimetteva i predefiniti. Chiamata due volte sullo stesso oggetto il difetto non
        si vede, ed è esattamente il motivo per cui era passato.
        """
        import tempfile
        from pathlib import Path as P

        import yaml

        from mirto.config import Config

        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        f = P(d.name) / "config.yaml"
        # Il file di chi usava le spunte: le due chiavi ci sono **scritte**, non arrivano dai valori
        # di serie. È l'unico caso in cui la conversione deve fare qualcosa.
        f.write_text(yaml.safe_dump({"audio": {"watch": ["glass", "smoke_alarm", "alarm"],
                                               "always_notify": ["smoke_alarm"]}}), encoding="utf-8")

        primo = Config(f)
        nati = self.converti(primo)
        self.assertEqual(len(nati), 2, f"le spunte di chi le aveva non sono diventate azioni: {nati}")
        primo.save()
        self.assertNotIn("watch", yaml.safe_load(f.read_text(encoding="utf-8"))["audio"],
                         "le chiavi vecchie restano nel file: una seconda verità che aspetta qualcuno")

        secondo = Config(f)            # e il giorno dopo si riapre il programma
        ancora = self.converti(secondo)
        self.assertEqual(ancora, [], f"la conversione è ripartita e ha creato di nuovo: {ancora}")
        nomi = [a["name"] for a in secondo.get("actions.items")]
        self.assertEqual(len(nomi), 2, f"gli avvisi sono raddoppiati riaprendo il programma: {nomi}")

    def test_un_installazione_nuova_non_ha_avvisi_accesi_che_nessuno_ha_chiesto(self):
        """Marco, 7/12: *«non capisco perché siano tutte abilitate … vorrei che le togliessi e le
        lasciassi in libreria»*.

        Prima gli avvisi di serie nascevano da due chiavi nei predefiniti, cioè da nessuna scelta di
        nessuno: dieci suoni ascoltati e quattro avvisi accesi su un programma appena installato. Ora
        chi installa non ha niente acceso e trova tutti e dieci i suoni nella libreria delle azioni, a
        un clic — e il microfono non classifica niente finché qualcuno non glielo chiede.
        """
        import tempfile
        from pathlib import Path as P

        from mirto.config import Config

        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        c = Config(P(d.name) / "config.yaml")
        self.assertEqual(self.converti(c), [], "un'installazione nuova si ritrova avvisi non chiesti")
        self.assertEqual(c.get("actions.items"), [], "e perfino scritti in configurazione")
        # ma nella libreria ci sono tutti
        from mirto.actions.presets import proposte_del_computer
        from mirto.audio.classes import SOUNDS
        proposte = proposte_del_computer(set())
        self.assertEqual(len(proposte), 10, "la libreria non propone più gli avvisi dei suoni")
        self.assertTrue({"sound:glass", "sound:smoke_alarm"} <= {t for a in proposte for t in a["targets"]},
                        "togliendoli dai valori di serie sono diventati irraggiungibili")

    def test_two_actions_one_for_the_sounds_and_one_for_the_smoke_alarm(self):
        c = self.config()
        nati = self.converti(c)
        self.assertEqual(len(nati), 2, f"non sono due: {nati}")
        azioni = c.get("actions.items")
        self.assertEqual([a["targets"] for a in azioni],
                         [["sound:glass", "sound:alarm", "sound:scream"], ["sound:smoke_alarm"]])
        # **Nessun suono in due azioni.** L'allarme fumo sta in tutt'e due le liste di partenza, e
        # spartirle male vorrebbe dire due avvisi per un incendio: quello che scavalca il silenzio
        # esce da quella normale, non si aggiunge.
        tutti = [t for a in azioni for t in a["targets"]]
        self.assertEqual(len(tutti), len(set(tutti)), f"un suono avvisa due volte: {tutti}")
        self.assertTrue(azioni[1]["passi"][0]["anche_in_pausa"],
                        "l'allarme fumo deve continuare a scavalcare il silenzio")
        self.assertNotIn("anche_in_pausa", azioni[0]["passi"][0],
                         "gli altri suoni non scavalcano niente, come prima")

    def test_the_old_keys_are_gone_for_good(self):
        """La parte che rende questa una conversione e non una lettura.

        Lasciarle scritte vorrebbe dire due posti che dicono la stessa cosa, e quelli non si
        accordano mai: è la terza volta in due mesi (la memoria della domotica a novembre, il
        microfono del Mac stamattina).
        """
        c = self.config()
        self.converti(c)
        self.assertIsNone(c.get("audio.watch"))
        self.assertIsNone(c.get("audio.always_notify"))

    def test_it_runs_once_and_then_never_again(self):
        """Al secondo avvio non deve creare un secondo giro di azioni."""
        c = self.config()
        self.converti(c)
        quante = len(c.get("actions.items"))
        self.assertEqual(self.converti(c), [], "la conversione è ripartita")
        self.assertEqual(len(c.get("actions.items")), quante)

    def test_what_it_makes_really_fires(self):
        """La prova che conta: l'azione convertita, data al motore, scatta sul suono giusto."""
        import numpy as np

        from mirto.actions.blocchi import blocchi_di, scatta
        from mirto.actions.engine import ActionSpec
        from mirto.events import Event

        c = self.config()
        self.converti(c)
        suoni = ActionSpec.from_dict(c.get("actions.items")[0])
        self.assertEqual(suoni.quando, "sempre",
                         "un vetro rotto avvisava anche a casa aperta, e deve continuare a farlo")
        for cosa, atteso in (("glass", True), ("alarm", True), ("scream", True), ("dog", False),
                             ("smoke_alarm", False)):
            ev = Event("mic1", "Mic", 0.9, np.zeros((4, 4, 3), np.uint8), label=f"sound:{cosa}")
            self.assertEqual(scatta(blocchi_di(c.get("actions.items")[0]), ev), atteso,
                             f"sound:{cosa}: scatta={not atteso} invece di {atteso}")

    def test_the_recogniser_now_listens_because_of_the_actions(self):
        """`watched()` leggeva **due** fonti, e ognuna poteva mentire da sola.

        Un suono spuntato e senza azione faceva calcolare un punteggio che nessuno guardava; un
        suono chiesto da un'azione e non spuntato non veniva calcolato affatto — cioè quell'azione
        non scattava mai, senza un errore da nessuna parte. Da qui la fonte è una.
        """
        from mirto.audio.monitor import AudioMonitor

        c = self.config()
        self.converti(c)
        mon = AudioMonitor.__new__(AudioMonitor)
        mon.config = c
        self.assertEqual(mon.watched(), {"glass", "alarm", "scream", "smoke_alarm"})
        # Spenta è spenta: ascoltare un suono in più costa a ogni finestra di audio.
        azioni = c.get("actions.items")
        azioni[0]["enabled"] = False
        c.set("actions.items", azioni)
        self.assertEqual(mon.watched(), {"smoke_alarm"})

    def test_nothing_is_lost_when_a_sound_disappears_from_the_model(self):
        """Una chiave che il modello non riconosce più non diventa un'azione che non scatterà mai."""
        c = self.config(watch=("glass", "suono_inventato"), always=())  # noqa: E501
        self.converti(c)
        self.assertEqual([a["targets"] for a in c.get("actions.items")], [["sound:glass"]])

    def test_with_nothing_ticked_nothing_is_created(self):
        c = self.config(watch=(), always=())
        self.assertEqual(self.converti(c), [])
        self.assertEqual(c.get("actions.items"), [])
        self.assertIsNone(c.get("audio.watch"), "le chiavi vanno via comunque: erano vuote, non assenti")

    def test_a_name_already_taken_does_not_overwrite_anything(self):
        c = self.config(azioni=[{"name": "Avvisi dei suoni", "node": "n", "action": "sirena",
                                 "kind": "siren"}])
        nati = self.converti(c)
        self.assertNotIn("Avvisi dei suoni", nati, "ha riusato un nome che c'era già")
        self.assertEqual(len({a["name"] for a in c.get("actions.items")}), 3)

    def test_only_the_conversion_reads_the_old_keys(self):
        """Il guardiano: quelle due chiavi restano in `DEFAULTS` come **seme**, e nessun altro le legge.

        È la forma del difetto di stamattina scritta al contrario: lì due posti scrivevano la stessa
        chiave, qui il rischio è che qualcuno ricominci a leggerla — e una chiave letta da due parti,
        di cui una la cancella, è un comportamento che cambia al riavvio.
        """
        import ast
        from pathlib import Path

        radice = Path(__file__).resolve().parents[1] / "mirto"
        colpevoli, trovata = [], False
        for f in sorted(radice.rglob("*.py")):
            albero = ast.parse(f.read_text(encoding="utf-8"))
            dentro = {n.name for n in ast.walk(albero) if isinstance(n, ast.FunctionDef)
                      for s in ast.walk(n) if isinstance(s, ast.Constant)
                      and s.value in ("audio.watch", "audio.always_notify")}
            for nome in dentro:
                if nome == "porta_le_spunte_nelle_azioni":
                    trovata = True
                else:
                    colpevoli.append(f"{f.relative_to(radice).as_posix()}::{nome}")
        # Prima di tutto: il guardiano **vede** qualcosa. Un `ast` che non trova niente passa
        # sempre, ed è il modo più silenzioso di avere una prova che non prova niente.
        self.assertTrue(trovata, "il guardiano è cieco: non trova nemmeno la conversione")
        self.assertEqual(colpevoli, [], "qualcuno è tornato a leggere le spunte vecchie")


if __name__ == "__main__":
    unittest.main()


class ModificareUnPezzoNonGliCambiaQuelloCheNonSiChiedeTest(unittest.TestCase):
    """La parte senza Qt del difetto che la CI ha trovato il 6/12.

    La finestra del pezzo lo ricostruisce **da zero** dalle sue caselle: quello che non chiede
    nascerebbe al valore di partenza. Il 25/10 era `nel_gruppo` (un gruppo si scioglieva aprendo il
    cog e premendo OK), e si corresse ricopiando due campi per nome; il 6/12 è nato
    `anche_in_pausa` ed è caduto nello stesso buco — cioè l'unica regola di sicurezza che un'azione
    di avviso porta, persa aprendo e chiudendo una finestra senza toccare niente.

    La prova che l'ha visto apre la finestra, e quindi gira solo in CI. Questa no: prova la stessa
    promessa dove si può vedere fallire.
    """

    def test_every_field_the_window_does_not_ask_for_survives(self):
        import dataclasses

        from mirto.actions.pannello_catena import CHIESTI, conserva_quello_che_non_si_chiede
        from mirto.actions.passi import Passo

        valori = {"bool": True, "float": 7.5, "int": 3, "str": "x"}
        restanti = {f.name: valori[f.type] for f in dataclasses.fields(Passo)
                    if f.name not in CHIESTI}
        self.assertTrue(restanti, "se la finestra chiede tutto, questa promessa non serve più")
        self.assertIn("anche_in_pausa", restanti, "il campo del 6/12 deve essere fra quelli conservati")
        prima = Passo(comando="sirena", durata=3, **restanti)
        # Quello che esce da `passo_da_scelte`: costruito da zero, coi campi non chiesti a zero.
        nuovo = Passo(comando="audio_generato", durata=9, volte=2)
        conserva_quello_che_non_si_chiede(nuovo, prima)
        for nome, atteso in restanti.items():
            self.assertEqual(getattr(nuovo, nome), atteso, f"«{nome}» si è perso")

    def test_what_the_window_does_ask_for_is_not_overwritten(self):
        """L'altro verso, che conta uguale: ricopiare troppo vorrebbe dire buttare via la modifica.

        Chi apre il cog e cambia il suono o la durata deve ritrovare quello che ha scritto, non
        quello che c'era prima.
        """
        from mirto.actions.pannello_catena import conserva_quello_che_non_si_chiede
        from mirto.actions.passi import Passo

        prima = Passo(comando="sirena", suono="vecchio", durata=3, volte=1, ripeti=2,
                      dispositivo="nodo:a", uscita="usb:Vecchia", nel_gruppo=True)
        nuovo = Passo(comando="audio_generato", suono="natale", durata=9, volte=2, ripeti=1,
                      dispositivo="nodo:b", uscita="usb:Nuova")
        conserva_quello_che_non_si_chiede(nuovo, prima)
        self.assertEqual((nuovo.comando, nuovo.suono, nuovo.durata, nuovo.volte, nuovo.ripeti,
                          nuovo.dispositivo, nuovo.uscita),
                         ("audio_generato", "natale", 9, 2, 1, "nodo:b", "usb:Nuova"))
        self.assertTrue(nuovo.nel_gruppo, "e quello che non si chiede resta")


class IlCampanelloCheTiSegueTest(unittest.TestCase):
    """Marco, 9/12: *«voglio nella libreria un'azione campanello che però suoni dalla cassa Bluetooth
    perché è mobile»*.

    Il perché è tutto in quell'ultima parola. Una cassa col filo sta dove è attaccata; una Bluetooth
    la si porta in cucina o in giardino, e un campanello che segue chi è in casa è **un altro scopo**,
    non una preferenza di configurazione dello stesso. Per questo è una voce sua nella libreria e non
    una casella nel campanello di prima.

    Il nodo e Mirto sapevano già suonare da una cassa scelta (API 1.10, 24/10) e la finestra del passo
    ha la tendina «Da quale cassa» da allora: mancava solo che la libreria lo sapesse fare da sé,
    invece di lasciarlo da configurare a mano su ogni nodo.
    """

    COMANDI = [{"nome": "audio_generato", "tipo": "deterrent",
                "suoni": ["ufo", "jingle", "dindon", "matrix", "natale"]},
               {"nome": "dissuasore", "tipo": "deterrent", "suoni": ["rapace"]},
               {"nome": "sirena", "tipo": "siren"}]
    BT = {"uscita": "bluetooth", "scheda": "", "mac": "AA:BB:CC:DD:EE:FF",
          "chiave": "bluetooth:AA:BB:CC:DD:EE:FF", "etichetta": "Cassa Bluetooth — JBL Go"}
    JACK = {"uscita": "jack", "scheda": "Headphones", "mac": "",
            "chiave": "jack:Headphones", "etichetta": "Jack 3,5 mm"}

    def _pronte(self, uscite):
        from mirto.actions.presets import proposte_per_scopo

        return {a["name"].split(" – ")[0]: a
                for a in proposte_per_scopo("ingresso", "Ingresso", self.COMANDI, set(), uscite=uscite)}

    def test_senza_cassa_bluetooth_la_voce_non_compare(self):
        """Un'uscita **chiesta** non ripiega (API 1.10): senza quella cassa non suonerebbe affatto.

        Ed è il guasto peggiore possibile per un campanello: non dice niente, e chi l'ha importato
        scopre che non suona il giorno che arriva qualcuno. Meglio una libreria più corta.
        """
        self.assertNotIn("Campanello portatile", self._pronte([self.JACK]),
                         "propone un campanello sulla cassa che quel nodo non ha")
        self.assertNotIn("Campanello portatile", self._pronte(None),
                         "senza sapere le casse del nodo lo propone comunque")
        self.assertIn("Campanello", self._pronte([self.JACK]),
                      "il campanello di prima deve restare: quello suona dove è configurato")

    def test_con_la_cassa_bluetooth_la_voce_compare_e_la_nomina(self):
        a = self._pronte([self.JACK, self.BT]).get("Campanello portatile")
        self.assertIsNotNone(a, "col Bluetooth abbinato la voce non compare")
        self.assertEqual([p["uscita"] for p in a["passi"]], [self.BT["chiave"]],
                         "il passo non punta alla cassa Bluetooth del nodo")

    def test_la_chiave_della_cassa_la_dice_il_nodo_non_la_componiamo_noi(self):
        """Un indirizzo di cassa scritto in due posti diventa due indirizzi.

        Il giorno che se ne abbina una nuova, una chiave composta da noi resterebbe quella vecchia e
        il campanello smetterebbe di suonare senza che nulla sembri cambiato. Qui si copia quella che
        il nodo dichiara, anche quando è scritta in un modo che non ci aspettiamo.
        """
        strana = dict(self.BT, chiave="bluetooth:11:22:33:44:55:66", mac="99:99:99:99:99:99")
        a = self._pronte([strana])["Campanello portatile"]
        self.assertEqual(a["passi"][0]["uscita"], "bluetooth:11:22:33:44:55:66",
                         "la chiave non è quella dichiarata dal nodo: qualcuno la ricompone")

    def test_suona_una_volta_e_con_un_suono_scelto(self):
        """«Quante volte», non «per quanti secondi»: è la lezione del Natale strozzato del 6/12.

        E il suono è scelto: senza nome il nodo ne pesca uno **a caso** fra quelli che ha, e un
        campanello che fa l'UFO una volta e la slitta di Natale la volta dopo non è un campanello.
        """
        a = self._pronte([self.BT])["Campanello portatile"]
        passo = a["passi"][0]
        self.assertEqual(passo.get("volte"), 1, "non dice quante volte: il nodo riempirà dei secondi")
        self.assertFalse(passo.get("durata"), "torna a contare secondi, e un din-don non dura un numero")
        self.assertEqual(passo.get("suono"), "dindon", "lascia scegliere il suono al caso")

    def test_e_il_motore_la_accetta(self):
        """Una proposta che il motore rifiuta è peggio di nessuna proposta: la importi e sparisce."""
        a = self._pronte([self.BT])["Campanello portatile"]
        spec = ActionSpec.from_dict(a)
        self.assertTrue(spec.targets, "non riconosce niente")
        self.assertEqual(spec.quando, "sempre")

    def test_in_libreria_i_due_campanelli_non_sono_due_righe_identiche(self):
        """La riga della libreria la scrive `describe_action` leggendo i campi, e non è un'etichetta.

        Finché non diceva da quale cassa, due voci che si distinguono **solo** per quello mostravano
        la stessa riga due volte — ed è lo stesso motivo per cui il 26/10 qui dentro è entrato
        «quando è attiva».
        """
        pronte = self._pronte([self.JACK, self.BT])
        fisso = describe_action(pronte["Campanello"])
        mobile = describe_action(pronte["Campanello portatile"])
        self.assertNotEqual(fisso, mobile, "in libreria si leggono due righe uguali")
        self.assertIn("dalla cassa Bluetooth", mobile)
        self.assertNotIn("cassa Bluetooth", fisso,
                         "il campanello fisso dice una cassa che non ha scelto")

    def test_la_riga_non_scrive_secondi_per_un_suono_che_va_a_volte(self):
        """Diceva «60 s» anche per il Natale, che suona una volta sola.

        Sessanta era il valore di serie di una chiave che quell'azione non ha nemmeno: la riga
        mostrava un numero che nessuno avrebbe mai eseguito. È la stessa confusione fra durata e
        ripetizioni del 6/12, travestita da etichetta.
        """
        mobile = describe_action(self._pronte([self.BT])["Campanello portatile"])
        self.assertIn("una volta", mobile)
        self.assertNotIn(" s  ·", mobile, "scrive ancora dei secondi che non esegue")
        tre = describe_action({"name": "X", "kind": "generic", "quando": "sempre", "mode": "auto",
                               "passi": [{"comando": "audio_generato", "suono": "dindon", "volte": 3}]})
        self.assertIn("3 volte", tre)
        # Una catena di due pezzi non ha **un** numero da scrivere: resta sui secondi dell'azione.
        due = describe_action({"name": "Y", "kind": "generic", "quando": "sempre", "mode": "auto",
                               "duration": 12,
                               "passi": [{"comando": "a", "volte": 1}, {"comando": "b", "volte": 2}]})
        self.assertIn("12 s", due)


class ChiAbbiaGiaUnAzioneSiDecideConUnaChiaveSolaTest(unittest.TestCase):
    """Marco, 22/12: con «Christmas is coming» installata, il **campanello** spariva dalla libreria.

    Due posti decidevano «sono la stessa azione» con due chiavi diverse: `libreria_aggregata`
    guardava comando, tipo, quando, suoni e bersagli, mentre il filtro delle «già importate»
    guardava solo comando e quando. `audio_generato|sempre` ce l'hanno uguale il campanello, il
    Natale e il campanello portatile; `dissuasore|sempre` tutti e tre i dissuasori.

    Quindi non era il difetto di Christmas: bastava importare **un** dissuasore per far sparire gli
    altri due, e nessuno se ne sarebbe accorto — perché una voce che sparisce dalla libreria non
    lascia traccia, e chi non la trova pensa che Mirto non ce l'abbia.

    Queste prove guardano `chiave_azione`, che adesso è l'unico posto dove quella domanda ha una
    risposta. Il giorno che qualcuno aggiunge un campo che distingue due azioni, lo aggiunge lì e
    tutt'e due i posti lo imparano insieme.
    """

    COMANDI = ({"nome": "sirena", "tipo": "siren"},
               {"nome": "audio_generato", "tipo": "generic"},
               {"nome": "dissuasore", "tipo": "deterrent"})
    USCITE = ({"nome": "jack", "tipo": "analog"},)

    def _proposte(self):
        from mirto.actions.presets import proposte_per_scopo

        return proposte_per_scopo("n1", "Porta", list(self.COMANDI), set(), uscite=list(self.USCITE))

    def test_two_different_ready_made_actions_never_share_a_key(self):
        from mirto.actions.pannello_azioni import chiave_azione

        visto: dict[str, str] = {}
        for a in self._proposte():
            k = chiave_azione(a)
            if k in visto:
                self.fail(f"«{a['name']}» e «{visto[k]}» hanno la stessa chiave ({k}): "
                          f"importata una, l'altra sparirebbe dalla libreria")
            visto[k] = a["name"]
        self.assertGreater(len(visto), 3, "il banco deve avere abbastanza proposte da far male")

    def test_taking_one_deterrent_leaves_the_other_two(self):
        """Il caso che nessuno avrebbe visto: tre voci, una chiave sola prima del 22/12."""
        from mirto.actions.pannello_azioni import chiave_azione

        tutte = self._proposte()
        dissuasori = [a for a in tutte if str(a.get("action")) == "dissuasore"]
        self.assertEqual(len(dissuasori), 3, [a["name"] for a in dissuasori])
        preso = {chiave_azione(dissuasori[0])}
        restano = [a["name"] for a in dissuasori[1:] if chiave_azione(a) not in preso]
        self.assertEqual(len(restano), 2,
                         f"importato «{dissuasori[0]['name']}» devono restare gli altri due: {restano}")

    def test_the_kind_of_a_deterrent_does_not_name_animals(self):
        """Un prank usa l'uscita del dissuasore per fare uno scherzo **a una persona**.

        Finché il tipo si chiamava «Dissuasore (uccelli e animali)», sotto «Azioni attivate da
        persone» si leggeva una riga che parlava di uccelli — e Marco l'ha letta come una
        categoria sbagliata, che è una lettura giusta di una riga che si contraddice. Per chi sia
        lo dice «per: …» accanto, che è l'unico posto dove è vero caso per caso.

        Lo stesso difetto era già stato corretto sulla riga accanto (`generic`) il 26/10.
        """
        from mirto.actions.presets import ACTION_KINDS

        detto = str(ACTION_KINDS["deterrent"])
        for bestia in ("animali", "uccelli", "animals", "birds"):
            self.assertNotIn(bestia, detto.casefold(),
                             f"il nome del tipo non deve dire a chi è rivolto: {detto!r}")
