"""Camere dei nodi: create con il nodo, adottate se già presenti, tolte con il nodo."""
import tempfile
import types
import unittest
from pathlib import Path

from mirto.actions.node_cameras import (
    camera_credentials,
    camera_url,
    node_camera_url,
    remove_node_cameras,
    sync_node_cameras,
)
from mirto.credentials import rtsp_name

from tests import senza_rete  # noqa: E402

_vere_rete = None


def setUpModule():
    """La rete vera resta fuori da questo file (vedi tests/senza_rete.py)."""
    global _vere_rete
    _vere_rete = senza_rete.attiva()


def tearDownModule():
    senza_rete.disattiva(_vere_rete)


class MemSecrets:
    """Portachiavi finto (come quello dei test delle azioni)."""

    def __init__(self):
        self.data = {}

    def get(self, name):
        return self.data.get(name)

    def set(self, name, value):
        self.data[name] = value

    def delete(self, name):
        self.data.pop(name, None)

NODE = {"id": "ingressotricks", "name": "Ingresso Tricks", "url": "https://mirto-ingresso.local:8443"}
INFO = {"versione_api": "1.1", "host": "mirto-ingresso.local", "indirizzi": ["192.168.1.18"],
        "camere": [{"id": "cam", "nome": "cam", "rtsp_porta": 8554, "percorso": "/cam",
                    "utente": "mirto", "password": "p@ss"}]}


class SyncTest(unittest.TestCase):
    def test_new_node_creates_camera_without_credentials_in_the_url(self):
        secrets = MemSecrets()
        nets, changed = sync_node_cameras([], NODE, INFO, secrets)
        self.assertTrue(changed)
        self.assertEqual(nets, [{"id": "ingresso-tricks", "name": "Ingresso Tricks",
                                 "url": "rtsp://mirto-ingresso.local:8554/cam",
                                 "node": "ingressotricks", "node_cam": "cam"}])
        self.assertEqual(secrets.data, {rtsp_name("ingresso-tricks"): "mirto:p@ss"})
        again, changed = sync_node_cameras(nets, NODE, INFO, secrets)
        self.assertFalse(changed)  # nessun doppione e niente da riscrivere
        self.assertEqual(again, nets)

    def test_existing_camera_is_adopted(self):
        old = [{"id": "ingresso", "name": "Ingresso", "url": "rtsp://192.168.1.18:8554/cam",
                "mdns": "Mirto Cam mirto-ingresso._rtsp._tcp.local."},
               {"id": "giardino", "name": "Giardino", "url": "rtsp://10.0.0.5:554/s1"}]
        nets, changed = sync_node_cameras(old, NODE, INFO)
        self.assertTrue(changed)
        ing = nets[0]
        self.assertEqual((ing["id"], ing["name"], ing["node"], ing["node_cam"]),
                         ("ingresso", "Ingresso", "ingressotricks", "cam"))
        self.assertNotIn("mdns", ing)
        self.assertEqual(len(nets), 2)
        self.assertNotIn("node", nets[1])  # la camera di altri resta com'è

    def test_credentials_update_but_not_runtime_host(self):
        secrets = MemSecrets()
        nets, _ = sync_node_cameras([], NODE, INFO, secrets)
        nets[0]["url"] = nets[0]["url"].replace("mirto-ingresso.local", "192.168.1.18")  # scelto a runtime
        _, changed = sync_node_cameras(nets, NODE, INFO, secrets)
        self.assertFalse(changed)
        info2 = dict(INFO, camere=[dict(INFO["camere"][0], password="nuova")])
        nets2, changed = sync_node_cameras(nets, NODE, info2, secrets)
        self.assertTrue(changed, "password cambiata sul nodo: la camera va riaperta")
        self.assertNotIn("nuova", nets2[0]["url"])
        self.assertEqual(secrets.data[rtsp_name("ingresso-tricks")], "mirto:nuova")

    def test_old_api_untouched(self):
        nets, changed = sync_node_cameras([], NODE, {"versione_api": "1.0", "camere": ["/cam"]})
        self.assertFalse(changed)
        self.assertEqual(nets, [])

    def test_remove_and_url(self):
        nets, _ = sync_node_cameras([{"id": "x", "url": "rtsp://a/1"}], NODE, INFO)
        keep, gone = remove_node_cameras(nets, "ingressotricks")
        self.assertEqual(gone, ["net:ingresso-tricks"])
        self.assertEqual(keep, [{"id": "x", "url": "rtsp://a/1"}])
        url = node_camera_url(nets[1], NODE, {"indirizzi": ["192.0.2.1", "192.168.1.18"]},
                              pick=lambda addrs, port, host: "192.168.1.18")
        self.assertEqual(url, "rtsp://192.168.1.18:8554/cam")
        self.assertEqual(camera_url("h", {"porta": 554, "percorso": "x"}), "rtsp://h:554/x")
        self.assertEqual(camera_credentials(INFO["camere"][0]), "mirto:p@ss")
        self.assertEqual(camera_credentials({"utente": "solo"}), "")


class EngineSyncTest(unittest.TestCase):
    def test_pairing_brings_cameras(self):
        import os

        from mirto.actions.engine import ActionEngine
        from mirto.actions.nodes import fetch_certificate, pair_node
        from mirto.actions.simulator import SimulatorServer
        from mirto.config import Config
        from mirto.credentials import SecretStore

        with tempfile.TemporaryDirectory() as d:
            os.environ["MIRTO_CONFIG_DIR"] = d
            os.environ["MIRTO_DATA_DIR"] = d
            srv = SimulatorServer("ingresso", cert_dir=Path(d, "c"), cameras=[
                {"id": "cam", "nome": "cam", "rtsp_porta": 8554, "percorso": "/cam"}]).start()
            try:
                cfg = Config(Path(d) / "config.yaml")
                secrets = SecretStore(); secrets._kr = None
                pem, _ = fetch_certificate(srv.url)
                pair_node(cfg, secrets, "ingresso", "Ingresso", srv.url, pem, srv.key_hex)
                reloads = []
                core = types.SimpleNamespace(config=cfg, secrets=secrets, notifier=None,
                                             cameras=types.SimpleNamespace(reload=lambda: reloads.append(1)))
                eng = ActionEngine(core)
                eng.check_nodes()
                nets = cfg.get("cameras.network")
                self.assertEqual([(n["node"], n["node_cam"]) for n in nets], [("ingresso", "cam")])
                self.assertEqual(reloads, [1])
                self.assertEqual(eng.node_meta["ingresso"]["tipo"], "simulato")
                self.assertEqual(eng.node_camera_url("net:" + nets[0]["id"]), "rtsp://127.0.0.1:8554/cam")
                self.assertIn("127.0.0.1", eng.node_hosts())
            finally:
                srv.stop()


if __name__ == "__main__":
    unittest.main()


class IlFlussoPiccoloArrivaDalNodoNonDaMirtoTest(unittest.TestCase):
    """La metà Mirto della decisione del 12/12: registrare il flusso piccolo delle camere dei nodi.

    Il percorso lo **dichiara il nodo** (`percorso_basso`, API 1.15) e Mirto lo copia. Comporlo qui
    sarebbe un secondo posto che dice la stessa cosa: il giorno che il nodo cambia quel nome, i due
    non andrebbero più d'accordo e la registrazione punterebbe a un indirizzo che non risponde —
    plausibile, e muto.
    """

    def _cam(self, **extra) -> dict:
        return {"id": "cam", "nome": "cam", "rtsp_porta": 8554, "percorso": "/cam", **extra}

    def test_l_indirizzo_piccolo_e_quello_che_dice_il_nodo(self):
        from mirto.actions.node_cameras import camera_url

        cam = self._cam(percorso_basso="/un-nome-che-non-ci-aspettiamo")
        self.assertEqual(camera_url("n.local", cam, basso=True),
                         "rtsp://n.local:8554/un-nome-che-non-ci-aspettiamo",
                         "l'indirizzo non è quello dichiarato dal nodo: qualcuno lo ricompone")

    def test_un_nodo_che_non_lo_dichiara_non_ne_ha_uno(self):
        """E soprattutto non deve uscire «rtsp://host:8554/None», che è un indirizzo plausibile e muto.

        È il difetto che una prova ha preso al primo giro: `x if basso else y or "/"` lega l'`or` al
        ramo sbagliato, e `str(None)` vale `"None"`.
        """
        from mirto.actions.node_cameras import camera_url

        self.assertEqual(camera_url("n.local", self._cam(), basso=True), "")
        self.assertEqual(camera_url("n.local", self._cam(percorso_basso=""), basso=True), "")

    def test_il_grande_resta_quello_di_prima(self):
        from mirto.actions.node_cameras import camera_url

        cam = self._cam(percorso_basso="/cam-basso")
        self.assertEqual(camera_url("n.local", cam), "rtsp://n.local:8554/cam")

    # --- e quello che il nodo smette di dichiarare, Mirto lo deve dimenticare -------------------
    #
    # Il 12/12 sera: il flusso piccolo e stato spento sul nodo perche il codificatore hardware del
    # Raspberry non regge due codifiche H.264. Mirto aveva gia imparato
    # `url_basso: rtsp://…/cam-basso` e ha continuato a chiederlo — e MediaMTX risponde **401** a un
    # percorso che non esiste, per non rivelare quali percorsi ha. Quindi il registratore si
    # arrendeva scrivendo «Server returned 401 Unauthorized (authorization failed)», su un difetto
    # di configurazione: il messaggio mandava a cercare la causa in un altro posto.
    #
    # Il meccanismo che chiude quel giro c'era gia, con il commento giusto accanto, e **non aveva
    # nessuna prova**: `grep url_basso tests/` non trovava niente. Queste sono quelle prove.

    def _info(self, **extra_cam) -> dict:
        return {"versione_api": "1.16", "host": "mirto-ingresso.local",
                "indirizzi": ["192.168.1.18"],
                "camere": [{"id": "cam", "nome": "cam", "rtsp_porta": 8554, "percorso": "/cam",
                            **extra_cam}]}

    def test_un_nodo_che_lo_dichiara_lo_fa_memorizzare(self):
        nets, changed = sync_node_cameras([], NODE, self._info(percorso_basso="/cam-basso"))
        self.assertTrue(changed)
        self.assertEqual(nets[0].get("url_basso"), "rtsp://mirto-ingresso.local:8554/cam-basso")

    def test_e_quando_il_nodo_smette_di_dichiararlo_il_campo_se_ne_va(self):
        """Il giro vero del 12/12 sera, in due passaggi.

        Senza questo, Mirto continua a chiedere un percorso che non esiste e si prende un 401 per
        sempre: la registrazione di quella camera non riparte mai piu da sola, e il motivo scritto
        nel registro parla di autorizzazioni invece che di un percorso mancante.
        """
        nets, _ = sync_node_cameras([], NODE, self._info(percorso_basso="/cam-basso"))
        self.assertIn("url_basso", nets[0])

        dopo, changed = sync_node_cameras(nets, NODE, self._info())
        self.assertTrue(changed, "il nodo non lo dichiara piu e Mirto non si e accorto di niente")
        self.assertNotIn("url_basso", dopo[0],
                         "Mirto continua a chiedere il flusso piccolo: prendera 401 per sempre")
        self.assertEqual(dopo[0]["url"], "rtsp://mirto-ingresso.local:8554/cam",
                         "e intanto deve tornare a registrare il flusso grande, non niente")

    def test_un_percorso_piccolo_che_cambia_nome_viene_seguito(self):
        """Il nodo lo dichiara, quindi puo anche cambiarlo: Mirto copia, non ricompone."""
        nets, _ = sync_node_cameras([], NODE, self._info(percorso_basso="/cam-basso"))
        dopo, changed = sync_node_cameras(nets, NODE, self._info(percorso_basso="/cam-mini"))
        self.assertTrue(changed)
        self.assertEqual(dopo[0]["url_basso"], "rtsp://mirto-ingresso.local:8554/cam-mini")

    def test_due_giri_di_fila_non_cambiano_niente(self):
        """Un «changed» di troppo riscrive la configurazione e riapre i flussi a ogni battito."""
        nets, _ = sync_node_cameras([], NODE, self._info(percorso_basso="/cam-basso"))
        _, changed = sync_node_cameras(nets, NODE, self._info(percorso_basso="/cam-basso"))
        self.assertFalse(changed)


class ChiRegistraPreferisceIlFlussoPiccoloTest(unittest.TestCase):
    """Ma non quando qualcuno ha chiesto l'audio, e quello non è un dettaglio.

    Il flusso piccolo lo scegliamo **noi**, per far stare la registrazione dentro un collegamento
    stretto. L'audio nelle registrazioni lo accende **una persona**, per nodo, e di serie è spento.
    Una scelta esplicita batte un'ottimizzazione automatica: togliere l'audio a chi l'ha chiesto, per
    risparmiare banda e senza dirglielo, è il modo di far smettere qualcuno di fidarsi.
    """

    def _rec(self, basso: str = "", audio: str = ""):
        import types

        from mirto.recording.recorder import CameraRecorder

        r = CameraRecorder.__new__(CameraRecorder)
        r.cam_id, r.name = "net:porta", "Porta"
        r.basso_resolver = (lambda _c: basso) if basso else None
        r.audio_resolver = (lambda _c: audio) if audio else None
        r.source = types.SimpleNamespace(info=types.SimpleNamespace(url="rtsp://n.local:8554/cam"))
        return r

    def test_col_flusso_piccolo_registra_quello(self):
        r = self._rec(basso="rtsp://n.local:8554/cam-basso")
        self.assertEqual(r._url_piccolo(), "rtsp://n.local:8554/cam-basso")

    def test_senza_flusso_piccolo_non_si_inventa_niente(self):
        self.assertEqual(self._rec()._url_piccolo(), "")

    def test_un_risolutore_che_esplode_non_ferma_la_registrazione(self):
        """Una registrazione muta è un peccato; una che non parte è una casa non sorvegliata."""
        r = self._rec()

        def scoppia(_c):
            raise RuntimeError("il nodo non risponde")

        r.basso_resolver = scoppia
        self.assertEqual(r._url_piccolo(), "", "un nodo che non risponde fa saltare la registrazione")

    def test_l_audio_vince_sul_flusso_piccolo(self):
        """Il guardiano della precedenza, letto dal codice: la riga che decide è un `elif`.

        Se diventasse un `if` separato, o se l'ordine si invertisse, chi ha acceso l'audio si
        ritroverebbe registrazioni mute senza che nulla sia cambiato nelle sue impostazioni.
        """
        import inspect

        from mirto.recording.recorder import CameraRecorder

        src = inspect.getsource(CameraRecorder._copy_once)
        i_audio, i_basso = src.index("if con_audio:"), src.index("elif piccolo:")
        self.assertLess(i_audio, i_basso, "il flusso piccolo viene scelto prima dell'audio chiesto")
        self.assertIn('piccolo = "" if con_audio else self._url_piccolo()', src,
                      "il flusso piccolo si cerca anche quando l'audio c'è: due strade per lo stesso posto")
