# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Test di movimento e riconoscimento persone.

I test con il modello reale richiedono:
  MIRTO_MODELS_DIR  cartella con yolox_nano.onnx
  MIRTO_TEST_IMAGES cartella con un'immagine con persone (sunjian.png) e una senza (dog.jpg),
                      ad es. gli esempi del repository YOLOX (cartella assets).
Altrimenti vengono saltati.
"""

import os
import tempfile
import time
import unittest
from pathlib import Path

import cv2
import numpy as np

from mirto.cameras.discovery import CameraInfo
from mirto.config import Config
from mirto.detection.motion import MotionDetector, brightness
from mirto.events import Event, EventStore

MODELS = os.environ.get("MIRTO_MODELS_DIR", "")
IMAGES = os.environ.get("MIRTO_TEST_IMAGES", "")
HAVE_MODEL = bool(MODELS) and Path(MODELS, "yolox_nano.onnx").exists()
HAVE_IMAGES = bool(IMAGES) and Path(IMAGES, "sunjian.png").exists() and Path(IMAGES, "dog.jpg").exists()


def background():
    rng = np.random.default_rng(0)
    bg = rng.integers(60, 120, (480, 640, 3), dtype=np.uint8)
    return cv2.GaussianBlur(bg, (21, 21), 0)


def paste(bg, img):
    out = bg.copy()
    small = cv2.resize(img, (300, 300))
    out[90:390, 170:470] = small
    return out


class MotionTest(unittest.TestCase):
    def test_static_then_change(self):
        md = MotionDetector(min_area=0.01)
        bg = background()
        results = [md.update(bg) for _ in range(30)]
        self.assertFalse(any(results))
        changed = bg.copy()
        cv2.rectangle(changed, (200, 100), (400, 400), (255, 255, 255), -1)
        self.assertTrue(md.update(changed))

    def test_ignore_zone(self):
        md = MotionDetector(min_area=0.01, ignore_zones=[[0.0, 0.0, 1.0, 1.0]])
        bg = background()
        for _ in range(30):
            md.update(bg)
        changed = bg.copy()
        cv2.rectangle(changed, (200, 100), (400, 400), (255, 255, 255), -1)
        self.assertFalse(md.update(changed))

    def test_brightness(self):
        self.assertLess(brightness(np.zeros((10, 10, 3), np.uint8)), 1)


class EventStoreTest(unittest.TestCase):
    def test_save_purge(self):
        with tempfile.TemporaryDirectory() as d:
            store = EventStore(Path(d), retention_days=1)
            old = Event("c", "Cam", 0.8, np.zeros((20, 20, 3), np.uint8), ts=time.time() - 3 * 86400)
            new = Event("c", "Cam", 0.7, np.zeros((20, 20, 3), np.uint8))
            store.save(old); store.save(new)
            store.update(new.id, telegram_link="https://t.me/c/1/2")
            self.assertEqual(store.get(new.id)["telegram_link"], "https://t.me/c/1/2")
            self.assertEqual(store.purge(), 1)
            self.assertFalse(Path(old.image_path).exists())
            self.assertEqual([e["id"] for e in store.recent()], [new.id])
            store.close()

    def test_delete(self):
        with tempfile.TemporaryDirectory() as d:
            store = EventStore(Path(d))
            evs = [store.save(Event("c", "Cam", 0.5, np.zeros((20, 20, 3), np.uint8))) for _ in range(3)]
            self.assertEqual(store.delete([evs[0].id]), 1)
            self.assertFalse(Path(evs[0].image_path).exists())
            self.assertEqual(len(store.recent()), 2)
            self.assertEqual(store.delete_all(), 2)
            self.assertEqual(store.recent(), [])
            store.close()

    def test_the_last_time_each_camera_saw_something(self):
        """Serve alla vista di flotta per dire da quanto un nodo non vede niente.

        Una domanda sola per tutte le camere, non una per camera: con otto nodi sarebbero otto
        letture a ogni aggiornamento della schermata, ogni due secondi.
        """
        with tempfile.TemporaryDirectory() as d:
            store = EventStore(Path(d))
            vuoto = np.zeros((20, 20, 3), np.uint8)
            store.save(Event("c1", "Ingresso", 0.5, vuoto, ts=1000.0))
            store.save(Event("c1", "Ingresso", 0.5, vuoto, ts=3000.0))
            store.save(Event("c2", "Garage", 0.5, vuoto, ts=2000.0))
            ultimi = store.ultimo_per_camera()
            self.assertEqual(ultimi["c1"], 3000.0, "di ogni camera conta l'ultima volta, non la prima")
            self.assertEqual(ultimi["c2"], 2000.0)
            self.assertNotIn("c3", ultimi, "una camera che non ha mai visto niente non compare")
            store.close()

    def test_label_and_old_archive_migration(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            db = sqlite3.connect(str(Path(d) / "events.sqlite"))  # archivio della versione precedente
            db.execute("""CREATE TABLE events (id TEXT PRIMARY KEY, ts REAL, camera_id TEXT, camera_name TEXT,
                score REAL, action_level INTEGER, image_path TEXT, telegram_link TEXT, false_alarm INTEGER DEFAULT 0)""")
            db.execute("INSERT INTO events VALUES ('old', 1, 'c', 'Cam', 0.9, 0, NULL, NULL, 0)")
            db.commit(); db.close()
            store = EventStore(Path(d))
            store.save(Event("c", "Cam", 0.6, np.zeros((20, 20, 3), np.uint8), label="car"))
            labels = {e["id"]: e["label"] for e in store.recent()}
            self.assertEqual(labels["old"], "person")
            self.assertIn("car", labels.values())
            store.close()

    def test_jpeg_size(self):
        img = np.random.default_rng(1).integers(0, 255, (2000, 3000, 3), dtype=np.uint8)
        data = Event("c", "Cam", 0.5, img).jpeg(max_bytes=500_000)
        dec = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        self.assertLessEqual(max(dec.shape[:2]), 1920)


class UnaMacchinaLentaVedeLoStessoLaPersonaTest(unittest.TestCase):
    """Se l'analisi gira di rado, l'evento deve arrivare lo stesso — più tardi, non mai.

    Questa prova nasce da `CoreNotifyTest.test_event_reaches_telegram_and_handlers`, che in CI è
    caduta quattro volte dicendo «eventi salvati: 0», e ogni volta sembrava lentezza. Non lo era:
    il finto fotogramma diventava chiaro e poi restava **identico**, MOG2 se lo imparava come
    sfondo in una quindicina di fotogrammi, e tre secondi dopo `process` azzerava le finestre di
    conferma. C'era **una sola occasione**; persa quella, non ne arrivavano altre.

    Qui non si aspetta niente e non si carica la macchina: la lentezza si fa succedere a comando,
    analizzando un fotogramma ogni *k* con l'orologio in mano. È la differenza fra una prova che
    cade una volta ogni tanto e una che dice cos'è rotto.
    """

    def _evento_con_un_fotogramma_ogni(self, k: int) -> bool:
        from mirto.detection.pipeline import CameraPipeline
        from tests.test_core import fotogramma_con_persona

        with tempfile.TemporaryDirectory() as d:
            cfg = Config(Path(d) / "c.yaml")
            src = type("S", (), {"info": CameraInfo("cam1", "Ingresso", index=0)})()
            eventi = []
            t = [1000.0]
            rng = np.random.default_rng(7)

            class Detector:
                @staticmethod
                def detect(frame, threshold=0.3, classes=None):
                    from mirto.detection.person import Detection
                    return [Detection((10, 10, 50, 90), 0.9)] if frame.mean() > 150 else []

            pipe = CameraPipeline(src, Detector(), cfg, eventi.append, clock=lambda: t[0])
            for i in range(1, 1500):
                frame = fotogramma_con_persona(i, rng)   # la camera legge sempre tutto
                if i % k == 0:                           # la macchina analizza solo ogni k
                    pipe.process(frame)
                    t[0] += 0.01 * k                     # il finto legge a 100 al secondo
                if eventi:
                    return True
        return False

    def test_the_event_arrives_even_when_only_one_frame_in_ten_is_looked_at(self):
        for k in (1, 5, 10, 20):
            with self.subTest(un_fotogramma_ogni=k):
                self.assertTrue(self._evento_con_un_fotogramma_ogni(k),
                                f"analizzando un fotogramma ogni {k} non arriva nessun evento: "
                                "il movimento muore e le finestre di conferma si azzerano per sempre")


@unittest.skipUnless(HAVE_MODEL and HAVE_IMAGES, "modello o immagini di test non disponibili")
class PersonPipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mirto.detection.person import PersonDetector
        cls.det = PersonDetector(Path(MODELS, "yolox_nano.onnx"), 416)
        cls.person = cv2.imread(str(Path(IMAGES, "sunjian.png")))
        cls.dog = cv2.imread(str(Path(IMAGES, "dog.jpg")))

    def test_detector(self):
        self.assertTrue(self.det.detect(self.person, threshold=0.4))
        self.assertFalse(self.det.detect(self.dog, threshold=0.4))

    def _run(self, intruder, frames=12, watch=None):
        from mirto.detection.pipeline import CameraPipeline

        with tempfile.TemporaryDirectory() as d:
            cfg = Config(Path(d) / "c.yaml")
            if watch:
                cfg.set("detection.watch", watch)
            src = type("S", (), {"info": CameraInfo("cam1", "Ingresso", index=0)})()
            events, actions = [], []
            t = [1000.0]
            pipe = CameraPipeline(src, self.det, cfg, events.append, actions.append, clock=lambda: t[0])
            bg = background()
            for _ in range(20):
                pipe.process(bg); t[0] += 0.2
            scene = paste(bg, intruder)
            for _ in range(frames):
                pipe.process(scene); t[0] += 0.2
            return events, actions

    def test_person_triggers_once_with_cooldown(self):
        events, actions = self._run(self.person)
        self.assertEqual(len(events), 1, "un solo evento per pausa anti-spam")
        self.assertEqual(events[0].camera_name, "Ingresso")
        self.assertGreaterEqual(events[0].score, 0.4)
        self.assertEqual(len(actions), 1)

    def test_no_person_no_event(self):
        events, actions = self._run(self.dog)
        self.assertEqual(events, [])
        self.assertEqual(actions, [])

    def test_detector_other_categories(self):
        from mirto.detection.labels import INDEX
        dets = self.det.detect(self.dog, threshold=0.4, classes=[INDEX["dog"], INDEX["bicycle"], INDEX["truck"]])
        labels = {d.label for d in dets}
        self.assertIn("dog", labels)
        self.assertTrue(labels & {"bicycle", "truck"})
        self.assertFalse(self.det.detect(self.dog, threshold=0.4, classes=[INDEX["cat"]]))

    def test_watched_animal_creates_labelled_event_without_actions(self):
        events, actions = self._run(self.dog, watch=["person", "dog"])
        self.assertEqual([e.label for e in events], ["dog"])
        self.assertEqual(events[0].headline(), "🐾 Rilevato: Cane")
        self.assertIn("rilevato: cane", events[0].title())
        self.assertEqual(actions, [], "le azioni (trappole) partono solo per le persone")

    def test_person_not_watched_no_event(self):
        events, actions = self._run(self.person, watch=["dog"])
        self.assertEqual(events, [])
        self.assertEqual(actions, [])


if __name__ == "__main__":
    unittest.main()


class ProviderPromiseTest(unittest.TestCase):
    """W-04: quello che il README promette e quello che si installa devono coincidere."""

    ROOT = Path(__file__).resolve().parents[1]

    def test_windows_installs_the_package_that_has_directml(self):
        # il provider DmlExecutionProvider esiste solo in onnxruntime-directml, non in onnxruntime
        for nome in ("requirements.txt", "pyproject.toml"):
            testo = (self.ROOT / nome).read_text(encoding="utf-8")
            righe = [r for r in testo.splitlines() if "onnxruntime" in r and not r.strip().startswith("#")]
            self.assertTrue(any("onnxruntime-directml" in r and "win32" in r for r in righe),
                            f"{nome}: manca onnxruntime-directml per Windows")
            self.assertTrue(any(r for r in righe
                                if "onnxruntime-directml" not in r and "onnxruntime" in r and "win32" in r),
                            f"{nome}: onnxruntime senza marcatore di piattaforma si scontra con directml")

    def test_preferred_providers_put_the_accelerators_first(self):
        from mirto.detection.person import _providers

        class FakeOrt:
            @staticmethod
            def get_available_providers():
                return ["CPUExecutionProvider", "DmlExecutionProvider"]

        import sys as _sys

        vecchio = _sys.modules.get("onnxruntime")
        _sys.modules["onnxruntime"] = FakeOrt
        try:
            self.assertEqual(_providers(), ["DmlExecutionProvider", "CPUExecutionProvider"])
        finally:
            if vecchio is not None:
                _sys.modules["onnxruntime"] = vecchio
            else:
                _sys.modules.pop("onnxruntime", None)


class InferenzaInParalleloTest(unittest.TestCase):
    """Q-03: con più camere le inferenze non si mettono in fila una dietro l'altra.

    Prima un `Lock` sul rilevatore ne lasciava passare **una sola**: con quattro camere la quarta
    aspettava le altre tre, e la cadenza promessa («due fotogrammi su cinque») per lei diventava
    secondi. Qui il modello è finto e lento apposta: quello che si misura è quante inferenze
    riescono a stare dentro insieme.
    """

    def rilevatore(self, run):
        """Un PersonDetector senza onnxruntime: sessione finta, il resto costruito a mano."""
        import threading

        from mirto.detection import person as P

        d = P.PersonDetector.__new__(P.PersonDetector)
        d.session = type("Sessione", (), {"run": staticmethod(run)})()
        d.input_name = "images"
        d.size = (64, 64)
        d._grid, d._strides = P.PersonDetector._make_grid(d)
        d._posti = threading.BoundedSemaphore(P.INFERENZE_IN_PARALLELO)
        return d

    def test_more_than_one_camera_at_a_time_gets_through(self):
        import threading

        from mirto.detection import person as P

        dentro = 0
        massimo = 0
        guardia = threading.Lock()

        def run(_out, _feed):
            nonlocal dentro, massimo
            with guardia:
                dentro += 1
                massimo = max(massimo, dentro)
            time.sleep(0.15)
            with guardia:
                dentro -= 1
            punti = sum((64 // s) ** 2 for s in (8, 16, 32))
            return [np.zeros((1, punti, 85), np.float32)]

        d = self.rilevatore(run)
        fotogramma = np.zeros((64, 64, 3), np.uint8)
        thread = [threading.Thread(target=d.detect, args=(fotogramma,)) for _ in range(4)]
        for th in thread:
            th.start()
        for th in thread:
            th.join(10)

        self.assertGreaterEqual(massimo, 2, "le inferenze passano ancora una alla volta")
        self.assertLessEqual(massimo, P.INFERENZE_IN_PARALLELO,
                             "il tetto serve a non prendersi tutta la macchina: va rispettato")

    def test_the_ceiling_is_at_least_two_even_on_a_small_machine(self):
        from mirto.detection.person import _inferenze_in_parallelo

        self.assertGreaterEqual(_inferenze_in_parallelo(), 2)



class IlRecintoDiceDoveGuardareTest(unittest.TestCase):
    """Marco, 14/12/2026: *«voglio monitorare solo una parte della cam… devo poter disegnare un
    recinto sull'immagine. Il filmato finale contiene tutto, logicamente»*.

    Le tre scelte sue: poligono a mano libera, **basta che tocchi**, e vale anche per il movimento.
    Qui si prova la geometria, che decide tutto e non ha bisogno di uno schermo.
    """

    QUADRATO = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]

    def test_senza_recinto_si_guarda_tutto(self):
        """La regola che rende la cosa innocua: chi non disegna niente non perde niente.

        Vale anche per un recinto **rotto** — due punti, una cosa che non è una lista, un `None`:
        un disegno a metà non deve accecare una camera.
        """
        from mirto.detection import recinto as R

        for niente in (None, [], [(0.1, 0.1)], [(0.1, 0.1), (0.2, 0.2)], "ciao", 7):
            self.assertTrue(R.tocca((0.0, 0.0, 0.01, 0.01), niente), f"con {niente!r} ha detto no")

    def test_chi_sta_dentro_conta_e_chi_sta_fuori_no(self):
        from mirto.detection import recinto as R

        self.assertTrue(R.tocca((0.4, 0.4, 0.5, 0.5), self.QUADRATO))
        self.assertFalse(R.tocca((0.85, 0.85, 0.95, 0.95), self.QUADRATO))

    def test_basta_sfiorarlo(self):
        """La scelta di Marco: mezza persona dentro è dentro."""
        from mirto.detection import recinto as R

        self.assertTrue(R.tocca((0.75, 0.75, 0.9, 0.9), self.QUADRATO))

    def test_il_recinto_tutto_dentro_la_persona(self):
        """Recinto piccolo e lontano: nessun angolo del riquadro gli cade dentro, eppure si toccano.

        Senza questo controllo una persona che riempie l'inquadratura risulterebbe **fuori** da un
        recinto che le sta in mezzo al petto.
        """
        from mirto.detection import recinto as R

        self.assertTrue(R.tocca((0.0, 0.0, 1.0, 1.0), self.QUADRATO))

    def test_una_croce_senza_vertici_dentro(self):
        """Due figure che si attraversano senza che nessun vertice dell'una stia nell'altra."""
        from mirto.detection import recinto as R

        self.assertTrue(R.tocca((0.0, 0.4, 1.0, 0.6), self.QUADRATO))

    def test_un_recinto_storto_non_e_un_rettangolo(self):
        """È il motivo per cui si disegna un poligono: un triangolo esclude l'angolo che un rettangolo prenderebbe."""
        from mirto.detection import recinto as R

        triangolo = [(0.0, 1.0), (1.0, 1.0), (0.0, 0.0)]      # metà in basso a sinistra
        self.assertTrue(R.tocca((0.1, 0.8, 0.2, 0.9), triangolo))
        self.assertFalse(R.tocca((0.8, 0.05, 0.95, 0.2), triangolo), "ha preso l'angolo fuori dal triangolo")

    def test_la_maschera_si_disegna_alla_misura_chiesta(self):
        """Il rilevatore di movimento lavora su 320 pixel: il recinto va disegnato **lì**, non scalato."""
        from mirto.detection import recinto as R

        m = R.maschera(self.QUADRATO, 100, 60)
        self.assertEqual(m.shape, (60, 100))
        self.assertEqual(int(m[30, 50]), 255, "il centro del recinto risulta fuori")
        self.assertEqual(int(m[3, 3]), 0, "l'angolo fuori dal recinto risulta dentro")
        self.assertIsNone(R.maschera([], 100, 60), "senza recinto non c'è maschera: si guarda tutto")


class IlRecintoValeAncheSulMovimentoTest(unittest.TestCase):
    """Scelta di Marco: *«a tutti e due»*. Quello che si muove fuori non sveglia nemmeno l'AI.

    Non è solo un filtro in più: il rilevatore di movimento è il cancello di tutta la pipeline —
    se non scatta lui, il riconoscimento non gira proprio. Con un ramo che si muove tutto il giorno
    fuori dal recinto, è la differenza fra una CPU ferma e una che lavora per niente.
    """

    def _fermo(self, md, bg, quanti=30):
        for _ in range(quanti):
            md.update(bg)

    def test_il_movimento_fuori_dal_recinto_non_conta(self):
        from mirto.detection.motion import MotionDetector

        # recinto nella metà sinistra; il cambiamento avviene tutto a destra
        md = MotionDetector(min_area=0.01, recinto=[(0.0, 0.0), (0.45, 0.0), (0.45, 1.0), (0.0, 1.0)])
        bg = background()
        self._fermo(md, bg)
        changed = bg.copy()
        cv2.rectangle(changed, (400, 100), (620, 400), (255, 255, 255), -1)
        self.assertFalse(md.update(changed), "un cambiamento fuori dal recinto ha svegliato il rilevatore")

    def test_il_movimento_dentro_conta(self):
        """Il contrario, se no la prova di sopra la supererebbe anche un rilevatore rotto."""
        from mirto.detection.motion import MotionDetector

        md = MotionDetector(min_area=0.01, recinto=[(0.0, 0.0), (0.45, 0.0), (0.45, 1.0), (0.0, 1.0)])
        bg = background()
        self._fermo(md, bg)
        changed = bg.copy()
        cv2.rectangle(changed, (20, 100), (240, 400), (255, 255, 255), -1)
        self.assertTrue(md.update(changed), "un cambiamento dentro al recinto è stato ignorato")

    def test_cambiare_recinto_vale_subito(self):
        """Chi disegna un recinto deve vederlo valere senza riavviare Mirto.

        La maschera è tenuta da parte apposta per non ridisegnarla a ogni fotogramma: il rischio è
        che resti quella **vecchia**, e il recinto nuovo non valga finché non si riapre il programma.
        """
        from mirto.detection.motion import MotionDetector

        md = MotionDetector(min_area=0.01, recinto=[(0.0, 0.0), (0.45, 0.0), (0.45, 1.0), (0.0, 1.0)])
        bg = background()
        self._fermo(md, bg)
        md.set_recinto([(0.55, 0.0), (1.0, 0.0), (1.0, 1.0), (0.55, 1.0)])   # ora guarda a destra
        changed = bg.copy()
        cv2.rectangle(changed, (400, 100), (620, 400), (255, 255, 255), -1)
        self.assertTrue(md.update(changed), "il recinto nuovo non vale: è rimasta la maschera di prima")

    def test_le_zone_da_ignorare_restano_valide_dentro_al_recinto(self):
        """Il recinto prende, le zone da ignorare tolgono: si sommano, non si escludono."""
        from mirto.detection.motion import MotionDetector

        md = MotionDetector(min_area=0.01,
                            recinto=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
                            ignore_zones=[[0.0, 0.0, 1.0, 1.0]])
        bg = background()
        self._fermo(md, bg)
        changed = bg.copy()
        cv2.rectangle(changed, (200, 100), (400, 400), (255, 255, 255), -1)
        self.assertFalse(md.update(changed), "il recinto ha cancellato una zona da ignorare")


class FuoriDalRecintoNonNasceUnEventoTest(unittest.TestCase):
    """L'ultimo anello: una persona vista fuori dal recinto non deve diventare un evento.

    Si butta via **prima** della finestra di conferma, non dopo: altrimenti una persona che passa in
    strada riempie la finestra e ruba il posto a quella che entra in giardino un secondo dopo — e
    l'evento che conta arriverebbe tardi o non arriverebbe.
    """

    def _eventi_con_recinto(self, punti, dove) -> int:
        from mirto.detection.pipeline import CameraPipeline
        from tests.test_core import fotogramma_con_persona

        with tempfile.TemporaryDirectory() as d:
            cfg = Config(Path(d) / "c.yaml")
            cfg.set("cameras.overrides", {"cam1": {"recinto": punti}})
            src = type("S", (), {"info": CameraInfo("cam1", "Ingresso", index=0)})()
            eventi = []
            t = [1000.0]
            rng = np.random.default_rng(7)

            class Detector:
                @staticmethod
                def detect(frame, threshold=0.3, classes=None):
                    from mirto.detection.person import Detection
                    return [Detection(dove, 0.9)] if frame.mean() > 150 else []

            pipe = CameraPipeline(src, Detector(), cfg, eventi.append, clock=lambda: t[0])
            for i in range(1, 400):
                pipe.process(fotogramma_con_persona(i, rng))
                t[0] += 0.05
            return len(eventi)

    # il fotogramma di prova è 640×480: il recinto copre la metà sinistra
    SINISTRA = [(0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0)]

    def test_una_persona_dentro_al_recinto_fa_evento(self):
        self.assertGreater(self._eventi_con_recinto(self.SINISTRA, (20, 100, 200, 400)), 0,
                           "una persona dentro al recinto non ha fatto scattare niente")

    def test_una_persona_fuori_dal_recinto_non_fa_evento(self):
        self.assertEqual(self._eventi_con_recinto(self.SINISTRA, (500, 100, 620, 400)), 0,
                         "una persona fuori dal recinto ha fatto scattare un evento")

    def test_senza_recinto_la_stessa_persona_fa_evento(self):
        """La controprova: è il recinto a fermarla, non qualcos'altro di quel fotogramma."""
        self.assertGreater(self._eventi_con_recinto([], (500, 100, 620, 400)), 0)
