# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Eventi audio: riconoscimento (YAMNet finto), conferma, pause, microfono del nodo, azioni."""
import io
import os
import sys
import tempfile
import threading
import time
import types
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "node"))

from mirto_node.mic import Microphone, MicError  # noqa: E402

from mirto.actions.engine import ActionEngine  # noqa: E402
from mirto.actions.nodes import NodeClient, NodeConfig, fetch_certificate  # noqa: E402
from mirto.actions.simulator import SimulatorServer  # noqa: E402
from mirto.audio.classifier import RATE, WINDOW, SoundClassifier, to_mono_16k  # noqa: E402
from mirto.audio.monitor import AudioMonitor, MicSource  # noqa: E402
from mirto.config import Config  # noqa: E402
from tests.test_actions import mem_secrets  # noqa: E402

NAMES = ["Speech", "Dog", "Bark", "Glass", "Shatter", "Smoke detector, smoke alarm", "Fire alarm", "Music"]


class FakeSession:
    """Come onnxruntime: un ingresso, uscite con 521 (qui 8) colonne; i punteggi li decide il test."""

    def __init__(self):
        self.next = np.zeros(len(NAMES), np.float32)
        self.calls = 0

    def get_inputs(self):
        return [types.SimpleNamespace(name="waveform")]

    def get_outputs(self):
        return [types.SimpleNamespace(name="emb", shape=[None, 1024]),
                types.SimpleNamespace(name="scores", shape=[None, len(NAMES)])]

    def run(self, names, feed):
        assert names == ["scores"] and feed["waveform"].shape == (WINDOW,)
        self.calls += 1
        return [self.next[None]]


def set_scores(sess, **kw):
    sess.next = np.zeros(len(NAMES), np.float32)
    for name, v in kw.items():
        sess.next[NAMES.index(name.replace("_", " "))] = v


class ClassifierTest(unittest.TestCase):
    def test_groups_and_output_choice(self):
        sess = FakeSession()
        clf = SoundClassifier(None, NAMES, session=sess)
        self.assertEqual(clf.output_name, "scores", "sceglie l'uscita con una colonna per classe")
        self.assertIn("glass", clf.groups)
        self.assertNotIn("scream", clf.groups, "nessuna classe di 'urla' nel modello finto")
        set_scores(sess, Bark=0.7, Dog=0.2)
        k = clf.kinds(np.zeros(100, np.float32))  # finestra corta: completata con zeri
        self.assertAlmostEqual(k["dog"], 0.7, places=5)
        self.assertEqual(clf.top(np.zeros(WINDOW))[0][0], "Bark")

    def test_resampling(self):
        stereo48 = np.zeros(48000 * 2, np.int16)
        self.assertEqual(len(to_mono_16k(stereo48, 48000, 2)), 16000)
        self.assertEqual(len(to_mono_16k(np.zeros(44100, np.float32), 44100)), 16000)
        x = to_mono_16k(np.full(16000, 16384, np.int16), 16000)
        self.assertAlmostEqual(float(x.mean()), 0.5, places=3)


def avvisi_dei_suoni(cfg, suoni=("glass", "alarm", "scream"), fumo=True):
    """Mette in configurazione le azioni di avviso, come le creerebbe chi le prende dalla libreria.

    Fino al 7/12 queste prove chiamavano la conversione delle spunte (`porta_le_spunte_nelle_azioni`)
    perché gli avvisi di serie nascevano da due chiavi nei valori predefiniti. Quelle chiavi non ci
    sono più — erano il seme di una conversione che non poteva finire, e ripartiva a ogni avvio — e
    un'installazione nuova non ha avvisi accesi: li si prende dalla libreria. Una prova sul
    riconoscitore non deve passare per una migrazione: si scrive l'azione e si prova quella.
    """
    from mirto.actions.presets import azione_di_avviso

    az = []
    if suoni:
        a = azione_di_avviso(suoni[0], "Avvisi dei suoni")
        a["targets"] = [f"sound:{x}" for x in suoni]
        az.append(a)
    if fumo:
        az.append(azione_di_avviso("smoke_alarm", "🔥 Allarme fumo", anche_in_pausa=True))
    cfg.set("actions.items", list(cfg.get("actions.items") or []) + az)
    return az


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Config(Path(self.tmp.name) / "c.yaml")
        # I suoni che avvisano sono **azioni**: il riconoscitore ascolta quello che un'azione gli
        # chiede, e niente altro. Qui le si scrive, invece di farle nascere da una migrazione.
        avvisi_dei_suoni(self.cfg)
        self.sess = FakeSession()
        self.events = []
        self.now = [1000.0]
        self.mon = AudioMonitor(self.cfg, lambda: SoundClassifier(None, NAMES, session=self.sess), self.events.append,
                                snapshot=lambda cam: np.full((4, 4, 3), 7, np.uint8), clock=lambda: self.now[0])
        self.src = MicSource("mac", "Microfono del Mac", camera_id="mac:cam")
        self.hist = {}

    def tearDown(self):
        self.mon.stop()
        self.tmp.cleanup()

    def window(self, loud=True):
        return np.full(WINDOW, 0.2 if loud else 0.0, np.float32)

    def test_confirmation_and_cooldown(self):
        self.sess.next[NAMES.index("Smoke detector, smoke alarm")] = 0.8
        self.assertEqual(self.mon.analyze(self.src, self.window(), self.hist), [], "serve una seconda finestra")
        ev = self.mon.analyze(self.src, self.window(), self.hist)[0]
        self.assertEqual(ev.label, "sound:smoke_alarm")
        self.assertEqual(ev.camera_id, "mac:cam")
        self.assertEqual(ev.image[0, 0, 0], 7, "foto dalla camera associata al microfono")
        self.assertEqual(self.mon.analyze(self.src, self.window(), self.hist), [])
        self.assertEqual(self.mon.analyze(self.src, self.window(), self.hist), [], "pausa anti-raffica")
        self.now[0] += 121
        self.assertEqual(len(self.mon.analyze(self.src, self.window(), self.hist)), 1,
                         "il suono continua: nuovo avviso appena finita la pausa")

    def test_glass_needs_one_window_and_silence_skips_model(self):
        self.sess.next[NAMES.index("Shatter")] = 0.5
        self.assertEqual(len(self.mon.analyze(self.src, self.window(), self.hist)), 1)
        calls = self.sess.calls
        self.mon.analyze(self.src, self.window(loud=False), self.hist)
        self.assertEqual(self.sess.calls, calls, "silenzio: il modello non lavora")

    def test_the_peak_is_kept_so_the_gain_can_be_judged(self):
        """`level` e' l'RMS dell'ultima finestra e fra una parola e l'altra va a zero: su quello non si
        puo' dire se il guadagno va bene. Il picco tenuto si', ed e' quello che fa dire alla riga di
        *Sistema* perche' la barretta e' vuota (26/10)."""
        from mirto.actions.pannello_audio import PICCO_TENUTO, giudizio_livello

        self.mon.analyze(self.src, self.window(), self.hist)
        self.assertGreaterEqual(self.src.picco, self.src.level, "il picco non sta sotto l'RMS")
        self.assertGreater(self.src.picco, 0.0, "con un suono dentro, il picco c'e'")
        picco = self.src.picco
        self.mon.analyze(self.src, self.window(loud=False), self.hist)
        self.assertEqual(self.src.picco, picco, "silenzio subito dopo: il picco si tiene")
        self.assertLess(self.src.level, picco, "ma il livello e' quello di adesso")
        # Passata la tenuta, il picco scende: un giudizio non resta appeso a un rumore di dieci minuti fa.
        self.now[0] += PICCO_TENUTO + 1
        self.mon.analyze(self.src, self.window(loud=False), self.hist)
        self.assertLess(self.src.picco, picco)
        self.assertEqual(giudizio_livello(self.src.picco)[0], "silenzio")
        # E Mirto lo deve poter leggere: la sorgente si registra (il thread che consuma la coda
        # vuota non fa niente) e si guarda cosa esce da `status()`.
        self.mon.add_source(self.src)
        self.addCleanup(self.mon.remove_source, self.src.id)
        letto = self.mon.status()[0]
        self.assertIn("picco", letto)
        self.assertEqual(letto["picco"], self.src.picco)

    def test_only_watched_or_targeted_kinds(self):
        self.sess.next[NAMES.index("Bark")] = 0.9
        for _ in range(3):
            self.mon.analyze(self.src, self.window(), self.hist)
        self.assertEqual(self.events, [], "nessuna azione ascolta il cane: non si calcola nemmeno")
        self.cfg.set("actions.items", [{"name": "D", "node": "n", "action": "dissuasore", "kind": "deterrent",
                                        "targets": ["sound:dog"]}])
        self.assertIn("dog", self.mon.watched())
        for _ in range(2):
            self.mon.analyze(self.src, self.window(), self.hist)
        self.assertEqual([e.label for e in self.events], ["sound:dog"])

    def test_an_action_that_listens_with_blocks_is_heard_too(self):
        """Il buco silenzioso: `watched()` leggeva solo il vecchio campo `targets`.

        Un'azione scritta coi **blocchi** — il modello del 23/10, dove quello che ascolta e' un
        mattone come gli altri — mette i suoi suoni in `soggetti` di un blocco «microfono». Nessuno
        li guardava, quindi il riconoscitore non li calcolava nemmeno: l'azione non scattava **mai**,
        senza un errore, senza una riga nel registro, senza niente da cercare.

        E' il difetto peggiore da trovare perche' non succede niente: una cosa che non parte non
        lascia tracce. Si vede solo chiedendo al riconoscitore cosa sta ascoltando — cioe' quello che
        fa questa prova.
        """
        # **Si isola.** «glass» ha un'azione di avviso di serie, quindi senza riscrivere l'elenco
        # la prova sarebbe verde anche sul codice rotto: lo trovavo fra i suoni ascoltati per un
        # motivo che non c'entra niente con quello che sto provando. Scrivere `actions.items`
        # sostituisce tutto, e qui dentro resta solo l'azione coi blocchi.
        self.cfg.set("actions.items", [{
            "name": "Vetro", "node": "n", "action": "dissuasore", "kind": "generic",
            "blocchi": [{"tipo": "microfono", "soggetti": ["sound:glass"]},
                        {"tipo": "comando", "comando": "sirena", "durata": 5}]}])
        self.assertIn("glass", self.mon.watched(),
                      "un'azione che ascolta coi blocchi non viene sentita: non scattera' mai")

    def test_a_switched_off_action_is_not_listened_to(self):
        """Vale per i blocchi come per gli obiettivi: spenta e' spenta, e ascoltare costa."""
        self.cfg.set("actions.items", [{
            "name": "Vetro", "node": "n", "action": "dissuasore", "kind": "generic", "enabled": False,
            "blocchi": [{"tipo": "microfono", "soggetti": ["sound:glass"]}]}])
        self.assertNotIn("glass", self.mon.watched())

    def test_threaded_feed(self):
        self.sess.next[NAMES.index("Glass")] = 0.9
        self.mon.add_source(MicSource("mac", "Mac"))
        for _ in range(4):
            self.mon.feed("mac", np.full(RATE // 2, 0.1, np.float32))
        for _ in range(50):
            if self.events:
                break
            threading.Event().wait(0.05)
        self.assertEqual(self.events[0].label, "sound:glass")
        self.assertTrue(self.mon.status()[0]["live"])


class FakeProc:
    def __init__(self, data: bytes):
        self.stdout = io.BytesIO(data)
        self.stderr = io.BytesIO(b"")
        self.terminated = False

    def terminate(self):
        self.terminated = True


class NodeMicTest(unittest.TestCase):
    def test_shared_recording(self):
        procs = []

        def popen(cmd, **kw):
            self.assertIn("plughw:CARD=Device", cmd)
            procs.append(FakeProc(b"\x01\x00" * 16000 * 3))
            return procs[-1]

        mic = Microphone("Device", popen=popen)
        wav = mic.record(1.0)
        with wave.open(io.BytesIO(wav)) as w:
            self.assertEqual((w.getframerate(), w.getnchannels(), w.getnframes()), (16000, 1, 16000))
        self.assertEqual(mic.listeners(), 0, "a fine registrazione nessuno ascolta più")
        self.assertTrue(procs[0].terminated or procs[0].stdout.tell() > 0)

    def test_stream_ends_with_error_when_unplugged(self):
        mic = Microphone("", popen=lambda cmd, **kw: FakeProc(b"\x00\x00" * 100))
        got = b""
        with self.assertRaises(MicError):
            for chunk in mic.stream():
                got += chunk
        self.assertEqual(len(got), 200)


class NodeStreamTest(unittest.TestCase):
    def test_stream_from_simulator(self):
        with tempfile.TemporaryDirectory() as d:
            srv = SimulatorServer("orto", cert_dir=Path(d)).start()
            try:
                pem, _fp = fetch_certificate(srv.url)
                c = NodeClient(NodeConfig("orto", "Orto", srv.url), pem, srv.key_hex)
                data = b"".join(c.stream_audio())
                self.assertEqual(len(data), 64000, "2 s di audio a 16 kHz, 16 bit")
            finally:
                srv.stop()


class FakeNotifier:
    def __init__(self):
        self.events, self.texts = [], []
        self.salute = []

    def notify_event(self, ev, extra=None, force=False):
        self.events.append((ev.label, force, [b[0] for b in (extra or [])]))

    def notify_text(self, text):
        self.texts.append(text)

    def notify_salute(self, text):
        """Il canale che non tace a protezione spenta (vedi `notify_salute` nel dispatcher).

        Finisce anche in `texts`, perche' per chi guarda da fuori l'avviso **e' uscito**; e in
        `salute`, perche' una prova deve poter distinguere il canale che tace da quello che non tace.
        """
        self.salute.append(text)
        self.texts.append(text)


class CoreSoundTest(unittest.TestCase):
    def test_handle_sound_event(self):
        """Dal 6/12 questa prova passa **dalle azioni**: l'avviso non ha più una strada sua.

        Le prime due azioni sono quelle del nodo, le altre due gli avvisi dei suoni: dal 7/12 non li
        crea più nessuna conversione al primo avvio, si prendono dalla libreria — quindi qui si
        scrivono, come farebbe chi li prende.

        È lei che ha fatto vedere il difetto di `recently_active`: un allarme fumo mandava l'avviso,
        l'azione risultava «in corso», e il vetro rotto subito dopo veniva scartato come rumore
        nostro. Una prova che c'era già, diventata rossa nel momento giusto.
        """
        from mirto.core import MirtoCore
        from mirto.events import Event

        with tempfile.TemporaryDirectory() as d:
            os.environ["MIRTO_DATA_DIR"] = d
            cfg = Config(Path(d) / "c.yaml")
            cfg.set("actions.items", [
                {"name": "Sirena", "node": "n", "action": "sirena", "kind": "siren", "mode": "confirm",
                 "targets": ["person", "sound:glass"]},
                {"name": "Corvi", "node": "n", "action": "dissuasore", "kind": "deterrent", "targets": ["sound:bird"]},
            ])
            avvisi_dei_suoni(cfg)   # gli avvisi: dal 7/12 non li crea nessuna conversione
            core = MirtoCore(cfg, mem_secrets(), detector=object(), discover=list)
            core.notifier = FakeNotifier()
            calls = []
            client = types.SimpleNamespace(activate=lambda *a, **k: calls.append(a[0]))
            core.actions = ActionEngine(core, client_factory=lambda nd, s: client)
            core.actions.clients = {"n": client}
            core.actions._pool = types.SimpleNamespace(submit=lambda fn, *a: fn(*a), shutdown=lambda **k: None)
            img = np.zeros((4, 4, 3), np.uint8)
            try:
                core.handle_sound_event(Event("mic:mac", "Mac", 0.9, img, label="sound:smoke_alarm"))
                self.assertEqual(core.notifier.events[-1][:2], ("sound:smoke_alarm", True),
                                 "allarme fumo: avviso anche a protezione disattivata")
                core.actions.set_armed(True)
                core.handle_sound_event(Event("mic:mac", "Mac", 0.9, img, label="sound:glass"))
                self.assertEqual(core.notifier.events[-1], ("sound:glass", False, ["Attiva Sirena"]),
                                 "vetro rotto: avviso con il pulsante della sirena")
                core.handle_sound_event(Event("mic:mac", "Mac", 0.9, img, label="sound:bird"))
                self.assertEqual(calls, ["dissuasore"], "versi di uccelli: solo il dissuasore, nessun avviso")
                self.assertNotIn("sound:bird", [e[0] for e in core.notifier.events])
            finally:
                core.actions.stop()
                core.store.close()


    def test_avvisare_is_one_road_with_two_callers(self):
        """`core.avvisa` è l'unico posto che sa come si avvisa, e ci passano tutti e due.

        Fino al 6/12 quel pezzo stava dentro `handle_sound_event`, e valeva per i suoni e basta:
        un'azione non poteva avvisare. Ora il comando `avvisa` di «questo computer» chiama **questa**
        funzione — non una copia che somiglia — e il silenzio lo guarda lei, perché è l'unica che sa
        cosa vuol dire avvisare. Chi chiama decide solo *se la cosa interessa*.
        """
        from mirto.core import MirtoCore
        from mirto.events import Event

        with tempfile.TemporaryDirectory() as d:
            os.environ["MIRTO_DATA_DIR"] = d
            cfg = Config(Path(d) / "c.yaml")
            core = MirtoCore(cfg, mem_secrets(), detector=object(), discover=list)
            core.notifier = FakeNotifier()
            core.actions = None
            img = np.zeros((4, 4, 3), np.uint8)
            try:
                ev = Event("c", "Mac", 0.9, img, label="sound:glass")
                self.assertTrue(core.avvisa(ev), "un avviso senza niente contro non è partito")
                self.assertEqual(core.notifier.events[-1][:2], ("sound:glass", False))
                core.paused_until = time.time() + 60
                self.assertFalse(core.avvisa(ev), "il silenzio non ha trattenuto l'avviso")
                self.assertEqual(len(core.notifier.events), 1)
                self.assertTrue(core.avvisa(ev, anche_in_pausa=True),
                                "«anche in pausa» non ha scavalcato il silenzio")
                self.assertEqual(core.notifier.events[-1][:2], ("sound:glass", True),
                                 "scavalcare il silenzio vuol dire anche «force» al notificatore")
            finally:
                core.store.close()


if __name__ == "__main__":
    unittest.main()


class ReviewFixesAudioTest(unittest.TestCase):
    def test_the_smoke_alarm_is_listened_to_because_it_has_an_action(self):
        """Prima era una riga a parte: `watched()` sommava `audio.watch` e `always_notify`, e
        l'allarme fumo arrivava dalla seconda anche con la prima vuota.

        Dal 6/12 non ci sono due liste da sommare: c'è un'azione, ed è lei che lo fa ascoltare. La
        promessa che resta è la stessa — dopo la conversione l'allarme fumo si sente — ma adesso chi
        la guarda vede **perché**, e può spegnerla.
        """
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(Path(d) / "c.yaml")
            mon = AudioMonitor(cfg, lambda: None, lambda e: None)
            self.assertEqual(mon.watched(), set(), "senza azioni non si ascolta niente")
            avvisi_dei_suoni(cfg, suoni=(), fumo=True)
            self.assertIn("smoke_alarm", mon.watched())

    def test_classifier_failure_backs_off(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Config(Path(d) / "c.yaml")
            # Senza niente da ascoltare `analyze` esce prima di toccare il modello, e questa prova
            # non proverebbe la rinuncia: proverebbe che non si lavora quando non c'è lavoro.
            avvisi_dei_suoni(cfg)
            calls, now = [], [0.0]

            def factory():
                calls.append(1)
                raise RuntimeError("niente rete")
            mon = AudioMonitor(cfg, factory, lambda e: None, clock=lambda: now[0])
            src, hist = MicSource("mac", "Mac"), {}
            for _ in range(5):
                mon.analyze(src, np.full(WINDOW, 0.2, np.float32), hist)
            self.assertEqual(len(calls), 1, "un solo tentativo, poi si aspetta")
            now[0] += 1801
            mon.analyze(src, np.full(WINDOW, 0.2, np.float32), hist)
            self.assertEqual(len(calls), 2)

    def test_mic_end_never_blocks_on_full_queue(self):
        import queue as q
        mic = Microphone("", popen=lambda cmd, **kw: FakeProc(b""))
        lst = mic.subscribe()
        for _ in range(lst.maxsize - lst.qsize()):
            lst.put_nowait(b"x")
        done = threading.Event()
        threading.Thread(target=lambda: (mic._pump(FakeProc(b"")), done.set()), daemon=True).start()
        self.assertTrue(done.wait(2), "il microfono non si blocca su una coda piena")
        self.assertIsInstance(lst, q.Queue)

    def test_a_sound_heard_while_a_node_is_sounding_is_ours(self):
        """La sola regola che **non** è un'azione, e che resta in `handle_sound_event`.

        Mentre un nodo suona — sirena, dissuasore, spari registrati — i suoni che Mirto riconosce
        sono probabilmente i suoi, e si scartano: il sistema non deve sentire sé stesso. L'eccezione
        è l'allarme antincendio, perché se sta suonando davvero mentre la sirena è accesa, scartarlo
        vuol dire non dirlo a nessuno (`audio.classes.SEMPRE`).

        Prima questa prova guardava gli avvisi che partivano; dal 6/12 l'avviso è un'azione, quindi
        si guarda **l'unica cosa che questa funzione decide ancora**: se l'evento arriva alle azioni
        o muore qui. Il silenzio degli avvisi non si prova più da qui perché non è più di qui: lo
        guarda `core.avvisa`, e ha la sua prova.
        """
        from mirto.core import MirtoCore
        from mirto.events import Event

        with tempfile.TemporaryDirectory() as d:
            os.environ["MIRTO_DATA_DIR"] = d
            cfg = Config(Path(d) / "c.yaml")
            core = MirtoCore(cfg, mem_secrets(), detector=object(), discover=list)
            core.notifier = FakeNotifier()
            arrivati = []
            core.actions = types.SimpleNamespace(recently_active=lambda: True, specs=[],
                                                 confirmation_buttons=lambda e: [],
                                                 on_detection=lambda e: arrivati.append(e.label))
            img = np.zeros((4, 4, 3), np.uint8)
            try:
                core.handle_sound_event(Event("c", "Mac", 0.9, img, label="sound:glass"))
                self.assertEqual(arrivati, [], "un nodo sta suonando: il suono è suo")
                core.handle_sound_event(Event("c", "Mac", 0.9, img, label="sound:smoke_alarm"))
                self.assertEqual(arrivati, ["sound:smoke_alarm"], "l'allarme fumo passa sempre")
                core.actions.recently_active = lambda: False
                core.handle_sound_event(Event("c", "Mac", 0.9, img, label="sound:glass"))
                self.assertEqual(arrivati, ["sound:smoke_alarm", "sound:glass"])
            finally:
                core.store.close()
