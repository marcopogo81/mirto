# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Registrazione (NVR): spezzoni, conservazione, spazio, clip degli eventi, registratori."""

from __future__ import annotations

import calendar
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from unittest import mock

import numpy as np

from mirto.actions.nodes import NodeError
from mirto.recording import chi_registra as C
from mirto.recording import manager as M
from mirto.recording import recorder as R
from mirto.recording.ffmpeg import FFmpegInfo, candidate_encoders, detect
from mirto.recording.store import RecordingStore, parse_start, safe_dir_name


class Cfg:
    def __init__(self, **values):
        self.d = {f"recording.{k}": v for k, v in values.items()}

    def get(self, key, default=None):
        return self.d.get(key, default)


def name_at(ts: float) -> str:
    return time.strftime("%Y%m%d-%H%M%S.mp4", time.gmtime(ts))


def touch(folder: Path, ts: float, size: int = 4096) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name_at(ts)
    p.write_bytes(b"x" * size)
    import os

    os.utime(p, (ts + 60, ts + 60))
    return p


class StoreTest(unittest.TestCase):
    def test_parse_start_is_utc(self):
        self.assertEqual(parse_start("20261025-013000.mp4"), calendar.timegm((2026, 10, 25, 1, 30, 0)))
        self.assertIsNone(parse_start("camera.json"))
        self.assertIsNone(parse_start("20261399-999999.mp4"))

    def test_safe_dir_name(self):
        a, b = safe_dir_name("net:rtsp://x/y"), safe_dir_name("net:rtsp://x/z")
        self.assertNotEqual(a, b)
        self.assertRegex(a, r"^[A-Za-z0-9_-]+$")

    def test_segments_end_and_between(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = RecordingStore(Path(tmp))
            d = st.cam_dir("cam", "Camera")
            t = 1_800_000_000.0
            for i in range(3):
                touch(d, t + 60 * i)
            segs = st.segments("cam")
            self.assertEqual([s.start for s in segs], [t, t + 60, t + 120])
            self.assertEqual(segs[0].end, t + 60)
            self.assertEqual(segs[2].end, t + 180)  # ultimo: ora dell'ultima scrittura
            self.assertEqual(len(st.between(segs, t + 70, t + 130)), 2)
            # scelti dal nome, con un margine di 15 minuti prima (uno spezzone può essere iniziato prima)
            self.assertEqual(st.segments_in(d, t0=t + 2000, t1=t + 3000), [])
            self.assertEqual(len(st.segments_in(d, t0=t, t1=t + 30)), 1)
            self.assertEqual(st.camera_name("cam"), "Camera")
            self.assertIn("cam", st.cameras())


class FakeRecorder:
    def __init__(self, cam_id, name, source, store, ffmpeg, **kw):
        self.cam_id, self.name, self.source, self.store = cam_id, name, source, store
        self.folder = store.cam_dir(cam_id, name)
        self.state, self.error, self.started = R.STATE_RECORDING, "", False

    def start(self):
        self.started = True
        return self

    def stop(self):
        self.started = False

    def open_path(self):
        return None

    def status(self):
        return {"id": self.cam_id, "state": self.state}

    def stalled(self, now=None):
        """Lo chiede `_watchdog` nel ciclo del gestore: un finto imita il contratto intero, non la
        metà che serve alla prova di adesso (12/12: senza, la prova dello specchio riempiva il
        registro di AttributeError e il rumore nasconde i difetti veri)."""
        return False


def make_manager(tmp, clock, **cfg):
    sources = {}
    mgr = M.RecordingManager(Cfg(**cfg), N(sources=sources), Path(tmp), notify=lambda t: msgs.append(t),
                             clock=clock, ffmpeg_detect=lambda *a: FFmpegInfo(path="/bin/ffmpeg", encoder="libx264"))
    msgs: list[str] = []
    mgr.msgs = msgs
    mgr.notify = msgs.append
    return mgr, sources


class ManagerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.now = 1_800_000_000.0
        self.patch = mock.patch.object(M, "CameraRecorder", FakeRecorder)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def clock(self):
        return self.now

    def test_modes_and_folders(self):
        mgr, _src = make_manager(self.tmp.name, self.clock, mode="events", cameras={"b": "continuous", "c": "boh"})
        self.assertEqual(mgr.mode_for("a"), "events")
        self.assertEqual(mgr.mode_for("b"), "continuous")
        self.assertEqual(mgr.mode_for("c"), "events")
        self.assertEqual(mgr.folder_for("a", "A").name, M.BUFFER_DIR)
        self.assertEqual(mgr.folder_for("b", "B"), mgr.store.cam_dir("b"))
        self.assertEqual(mgr.root, Path(self.tmp.name) / "recordings")

    def test_sync_starts_and_stops(self):
        mgr, sources = make_manager(self.tmp.name, self.clock, mode="events", cameras={"off": "off"})
        sources["a"] = N(info=N(id="a", name="A", kind="local", url=None))
        sources["off"] = N(info=N(id="off", name="Spenta", kind="local", url=None))
        mgr.sync()
        self.assertEqual(set(mgr.recorders), {"a"})
        rec = mgr.recorders["a"]
        self.assertTrue(rec.started)
        mgr.config.d["recording.cameras"] = {"a": "continuous", "off": "off"}  # cambio di modalità → nuova cartella, riavvio
        mgr.sync()
        self.assertFalse(rec.started)
        self.assertEqual(mgr.recorders["a"].folder, mgr.store.cam_dir("a"))
        del sources["a"]
        mgr.sync()
        self.assertEqual(mgr.recorders, {})

    def test_no_ffmpeg_no_recorders(self):
        mgr, sources = make_manager(self.tmp.name, self.clock)
        mgr._detect = lambda *a: FFmpegInfo(error="ffmpeg non trovato")
        sources["a"] = N(info=N(id="a", name="A", kind="local", url=None))
        mgr.sync()
        self.assertEqual(mgr.recorders, {})
        self.assertEqual(mgr.status()["ffmpeg_error"], "ffmpeg non trovato")

    def test_disabled(self):
        mgr, sources = make_manager(self.tmp.name, self.clock, enabled=False)
        sources["a"] = N(info=N(id="a", name="A", kind="local", url=None))
        mgr.sync()
        self.assertEqual(mgr.recorders, {})

    def test_cleanup_buffer_and_retention(self):
        mgr, _ = make_manager(self.tmp.name, self.clock, mode="events", cameras={"c": "continuous"},
                              retention_days=1, max_gb=100, min_free_gb=0)
        buf = mgr.store.cam_dir("e", "E") / M.BUFFER_DIR
        old_buf = touch(buf, self.now - 600)
        new_buf = touch(buf, self.now - 60)
        main = mgr.store.cam_dir("c", "C")
        old_main = touch(main, self.now - 2 * 86400)
        new_main = touch(main, self.now - 3600)
        mgr.cleanup()
        self.assertFalse(old_buf.exists())
        self.assertTrue(new_buf.exists())
        self.assertFalse(old_main.exists())
        self.assertTrue(new_main.exists())

    def test_cleanup_keeps_segments_of_pending_clips(self):
        mgr, _ = make_manager(self.tmp.name, self.clock, mode="events", max_gb=100, min_free_gb=0)
        buf = mgr.store.cam_dir("e", "E") / M.BUFFER_DIR
        seg = touch(buf, self.now - 600)
        img = Path(self.tmp.name) / "ev.jpg"
        self.assertTrue(mgr.request_clip(N(id="1", camera_id="e", ts=self.now - 570, image_path=str(img))))
        mgr.cleanup()
        self.assertTrue(seg.exists())

    def test_quota_deletes_oldest_first(self):
        mgr, _ = make_manager(self.tmp.name, self.clock, mode="continuous", retention_days=30,
                              max_gb=10_000 / 1e9, min_free_gb=0)
        d = mgr.store.cam_dir("c", "C")
        files = [touch(d, self.now - 3600 * (5 - i), size=4000) for i in range(5)]  # 20 kB, limite 10 kB
        usage = mgr.cleanup()
        self.assertEqual([f.exists() for f in files], [False, False, False, True, True])
        self.assertLessEqual(usage["used"], 10_000)

    def test_free_space_is_told_even_with_recording_off(self):
        """Chiesto da Marco il 21/10: lo spazio del computer è un'informazione, non un dettaglio della
        registrazione. Lo misurava solo il giro di pulizia, quindi a registrazione spenta spariva."""
        mgr, _ = make_manager(self.tmp.name, self.clock, enabled=False)
        mgr.last_usage = {}                     # nessun giro di pulizia: è quello che succede da spenta
        uso = mgr.status()["usage"]
        self.assertFalse(mgr.enabled, "registrazione spenta")
        self.assertTrue(uso.get("total"), "lo spazio si sa lo stesso")
        self.assertGreater(uso.get("free", 0), 0)

    def test_disk_full_pauses_and_notifies(self):
        mgr, sources = make_manager(self.tmp.name, self.clock, min_free_gb=10)
        with mock.patch.object(RecordingStore, "usage", return_value={"used": 0, "free": 1e9, "total": 1e12,
                                                                     "oldest": None}):
            mgr.cleanup()
        self.assertTrue(mgr.paused_disk)
        self.assertEqual(len(mgr.msgs), 1)
        sources["a"] = N(info=N(id="a", name="A", kind="local", url=None))
        mgr.sync()
        self.assertEqual(mgr.recorders, {})
        with mock.patch.object(RecordingStore, "usage", return_value={"used": 0, "free": 50e9, "total": 1e12,
                                                                     "oldest": None}):
            mgr.cleanup()
        self.assertFalse(mgr.paused_disk)
        self.assertEqual(len(mgr.msgs), 2)

    def test_request_clip_rules(self):
        mgr, _ = make_manager(self.tmp.name, self.clock, mode="events", cameras={"off": "off"})
        ev = N(id="1", camera_id="sconosciuta", ts=self.now, image_path="/x/ev.jpg")
        self.assertFalse(mgr.request_clip(ev))  # nessuna registrazione di quella camera
        mgr.store.cam_dir("off", "Spenta")
        self.assertFalse(mgr.request_clip(N(id="2", camera_id="off", ts=self.now, image_path="/x/a.jpg")))
        mgr.store.cam_dir("c", "C")
        self.assertFalse(mgr.request_clip(N(id="3", camera_id="c", ts=self.now, image_path="")))
        self.assertTrue(mgr.request_clip(N(id="4", camera_id="c", ts=self.now, image_path="/x/b.jpg")))
        job = mgr.jobs[0]
        self.assertEqual((job.t0, job.t1, job.out.name), (self.now - 10, self.now + 20, "b.mp4"))

    def test_job_gives_up_without_segments(self):
        mgr, _ = make_manager(self.tmp.name, self.clock)
        mgr.ensure_ffmpeg()
        mgr.store.cam_dir("c", "C")
        mgr.request_clip(N(id="4", camera_id="c", ts=self.now, image_path=str(Path(self.tmp.name) / "b.jpg")))
        self.now += 30
        mgr._process_jobs()
        self.assertEqual(len(mgr.jobs), 1)  # si riprova più tardi
        self.now += M.CLIP_GIVE_UP_SECONDS
        mgr._process_jobs()
        self.assertEqual(mgr.jobs, [])

    def test_alerts_after_two_minutes(self):
        mgr, sources = make_manager(self.tmp.name, self.clock)
        sources["a"] = N(info=N(id="a", name="A", kind="local", url=None))
        mgr.sync()
        rec = mgr.recorders["a"]
        rec.state, rec.error = R.STATE_ERROR, "boom"
        mgr._check_alerts()
        self.now += M.ALERT_AFTER_SECONDS + 1
        mgr._check_alerts()
        mgr._check_alerts()
        self.assertEqual(len(mgr.msgs), 1)
        rec.state = R.STATE_RECORDING
        mgr._check_alerts()
        self.assertEqual(len(mgr.msgs), 2)


class HelpersTest(unittest.TestCase):
    def test_output_size_and_bitrate(self):
        self.assertEqual(R.output_size(1920, 1080, 1280), (1280, 720))
        self.assertEqual(R.output_size(641, 361, 1280), (640, 360))
        self.assertTrue(800 <= R.bitrate_kbps(1280, 720, 10) <= 1500)

    def test_copy_source(self):
        self.assertTrue(R.is_copy_source(N(kind="network", url="rtsp://a/b")))
        self.assertFalse(R.is_copy_source(N(kind="network", url="http://a/mjpeg")))
        self.assertFalse(R.is_copy_source(N(kind="local", url=None)))

    def test_audio_is_dropped_unless_the_node_publishes_it(self):
        """«-an» era una promessa, non una dimenticanza: fino al 26/10 l'interfaccia e le due guide
        dicevano che l'audio non viene mai registrato. Dal 26/10 un nodo puo' pubblicare il microfono
        accanto al video, e quando lo fa quel flusso si registra com'e'. Qui non si decide niente: si
        usa quello che il nodo dice di stare pubblicando."""
        rec = R.CameraRecorder.__new__(R.CameraRecorder)
        rec.cam_id, rec.name = "net:1", "Ingresso"
        rec.audio_resolver = None
        self.assertEqual(rec._url_con_audio(), "", "senza nessuno a cui chiedere, si registra come sempre")
        rec.audio_resolver = lambda cam: "rtsp://u:p@1.2.3.4:8554/cam-audio"
        self.assertEqual(rec._url_con_audio(), "rtsp://u:p@1.2.3.4:8554/cam-audio")

        def esplode(cam):
            raise RuntimeError("il nodo non risponde")

        rec.audio_resolver = esplode
        self.assertEqual(rec._url_con_audio(), "",
                         "una registrazione muta e' un peccato; una che non parte e' una casa non sorvegliata")

    def test_errors_hide_credentials(self):
        rec = R.CameraRecorder.__new__(R.CameraRecorder)
        from collections import deque

        rec._stderr = deque(["Connection refused", "rtsp://utente:segreta@nodo:8554/cam: 401 Unauthorized"])
        self.assertEqual(rec._last_error("x"), "Connection refused")

    def test_encoder_order(self):
        self.assertEqual(candidate_encoders("darwin")[0], "h264_videotoolbox")
        self.assertEqual(candidate_encoders("win32")[0], "h264_mf")
        self.assertEqual(candidate_encoders("linux")[-1], "mpeg4")
        self.assertEqual(FFmpegInfo(encoder="h264_mf").encoder_args(900), ["-c:v", "h264_mf", "-b:v", "900k"])


FF = detect()


@unittest.skipUnless(FF.ok and FF.encoder, "ffmpeg non disponibile")
class LiveTest(unittest.TestCase):
    """Con ffmpeg vero: camera "locale" finta → spezzoni → clip."""

    def test_frames_recording_and_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = RecordingStore(Path(tmp) / "rec")
            stop = threading.Event()
            src = N(info=N(id="mac", name="Mac", kind="local", url=None), frame=None, ts=0.0)
            src.latest = lambda: (src.frame, src.ts, 0)

            prodotti = [0]          # quanti fotogrammi il finto ha davvero messo a disposizione

            def feed():
                i = 0
                while not stop.is_set():
                    f = np.zeros((360, 640, 3), np.uint8)
                    f[:, (i * 16) % 600:(i * 16) % 600 + 40] = 255
                    src.frame, src.ts = f, time.time()
                    i += 1
                    prodotti[0] = i
                    time.sleep(1 / 15)

            threading.Thread(target=feed, daemon=True).start()
            rec = R.CameraRecorder("mac", "Mac", src, store, FF, segment_seconds=2, local_fps=10)
            t0 = time.time()
            rec.start()
            try:
                deadline = time.time() + 20
                while time.time() < deadline and len(store.segments("mac")) < 3:
                    time.sleep(0.5)
                self.assertEqual(rec.state, R.STATE_RECORDING, rec.error)
            finally:
                rec.stop()
                stop.set()
            segs = store.segments("mac")
            # Il 21/12 questa prova e' caduta sul Mac di Marco dicendo soltanto «2 not greater than
            # or equal to 3», e quel numero non distingue le due cose che vuol dire: una macchina
            # lenta, oppure una registrazione locale che non chiude gli spezzoni — che sarebbe un
            # difetto vero, perche' una clip di un evento avrebbe dei buchi. Nel contenitore sono
            # 40 giri su 40 verdi, quindi da qui non si vede: l'unico modo di sapere quale delle
            # due e' far dire alla prova cosa ha misurato. «Quello che spiega un fallimento si
            # tiene almeno fin dove il fallimento si vede» (26/10).
            quanto = time.time() - t0
            come_e_andata = (
                f"encoder={FF.encoder} · stato={rec.state} · errore={rec.error!r} · "
                f"{prodotti[0]} fotogrammi dal finto in {quanto:.1f}s "
                f"({prodotti[0] / quanto:.1f}/s, il finto ne offre 15) · "
                f"spezzoni chiesti da 2s, avuti {len(segs)}: "
                + (", ".join(f"{s.end - s.start:.1f}s" for s in segs) or "nessuno"))
            self.assertGreaterEqual(len(segs), 3, come_e_andata)
            self.assertLess(abs(segs[0].start - t0), 5, come_e_andata)
            out = Path(tmp) / "ev.mp4"
            err = M.ffmpeg_concat_clip(FF.path, segs, segs[0].start + 1, segs[-1].end - 0.5, out, Path(tmp) / ".tmp")
            self.assertEqual(err, "")
            self.assertGreater(out.stat().st_size, M.MIN_READABLE_BYTES)


@unittest.skipUnless(FF.ok, "ffmpeg non disponibile")
class ClipDalMomentoGiustoTest(unittest.TestCase):
    """Q-05: la clip deve contenere **quel** momento, non un pezzo qualunque della registrazione.

    La promessa è «10 secondi prima e 20 dopo l'evento». Finora il test controllava solo che il file
    fosse più grande di 2 KB: un video dell'ora sbagliata lo supera benissimo. Qui i tre spezzoni
    sono di tre colori diversi — rosso, verde, blu, cinque secondi l'uno — e si chiede la finestra
    che cade **dentro il secondo**: se la clip comincia col verde è partita dal punto giusto, se
    comincia col rosso ha sbagliato spezzone.
    """

    DURATA = 5.0
    COLORI = {"rosso": (0, 0, 255), "verde": (0, 255, 0), "blu": (255, 0, 0)}   # BGR, come li legge OpenCV

    def spezzoni(self, cartella: Path, inizio: float) -> list:
        """Tre spezzoni consecutivi, uno per colore, con l'ora di inizio nel nome come quelli veri."""
        from mirto.recording.store import Segment

        segs = []
        for i, nome in enumerate(("rosso", "verde", "blu")):
            percorso = cartella / f"{int(inizio) + i * int(self.DURATA)}-{nome}.mp4"
            subprocess.run([FF.path, "-v", "error", "-y", "-f", "lavfi",
                            "-i", f"color=c={nome.replace('rosso', 'red').replace('verde', 'green').replace('blu', 'blue')}:"
                                  f"s=320x240:r=10:d={self.DURATA:.0f}",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "10",
                            # frammentati come li scrive il registratore: la durata nell'intestazione è 0
                            "-movflags", "+frag_keyframe+empty_moov+default_base_moof", str(percorso)],
                           check=True, capture_output=True)
            segs.append(Segment(path=percorso, start=inizio + i * self.DURATA,
                                end=inizio + (i + 1) * self.DURATA, size=percorso.stat().st_size))
        return segs

    def primo_colore(self, video: Path) -> str:
        """Il colore del primo fotogramma della clip, letto davvero dal file."""
        import cv2

        cap = cv2.VideoCapture(str(video))
        try:
            ok, frame = cap.read()
        finally:
            cap.release()
        self.assertTrue(ok, f"clip illeggibile: {video}")
        b, g, r = (int(x) for x in frame[frame.shape[0] // 2, frame.shape[1] // 2])
        vicino = min(self.COLORI, key=lambda n: sum(abs(a - b2) for a, b2 in zip(self.COLORI[n], (b, g, r))))
        return vicino

    def test_the_clip_starts_in_the_right_segment(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            inizio = 1_760_000_000.0
            segs = self.spezzoni(cartella, inizio)
            out = cartella / "clip.mp4"
            # finestra tutta dentro il secondo spezzone (verde): da +6 s a +9 s dall'inizio
            err = M.ffmpeg_concat_clip(FF.path, segs, inizio + 6.0, inizio + 9.0, out, cartella / ".tmp")
            self.assertEqual(err, "")
            self.assertEqual(self.primo_colore(out), "verde",
                             "la clip è partita dallo spezzone sbagliato: è questo che un file da 2 KB non vede")

    def test_the_clip_lasts_what_was_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            inizio = 1_760_000_000.0
            segs = self.spezzoni(cartella, inizio)
            out = cartella / "clip.mp4"
            err = M.ffmpeg_concat_clip(FF.path, segs, inizio + 3.0, inizio + 11.0, out, cartella / ".tmp")
            self.assertEqual(err, "")
            misurata = durata_vera(out)
            self.assertAlmostEqual(misurata, 8.0, delta=2.0,
                                   msg=f"chiesti 8 secondi, il file ne dura {misurata:.1f}")

    def test_the_list_declares_how_long_each_piece_lasts(self):
        """Il file lista dichiara la durata di ogni pezzo, tranne l'ultimo.

        Senza «duration», il concat crede alla durata scritta nell'intestazione del file, che in un MP4
        frammentato può essere 0: allora il salto a «dieci secondi prima dell'evento» cade nello
        spezzone sbagliato. La durata si conosce dai nomi, che sono orari.

        **Onestà sul perché questo test guarda il file lista e non il risultato**: con ffmpeg 7.0.2 su
        questa macchina il salto finisce comunque nel punto giusto anche senza le durate — il difetto
        che il piano temeva non si riproduce qui. Ma la correttezza non deve dipendere da quanto bene
        una certa versione di ffmpeg indovina: dichiarare la durata la rende indipendente
        dall'intestazione, e questo si verifica solo dove la scelta viene fatta.
        """
        righe = []
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            segs = self.spezzoni(cartella, 1_760_000_000.0)
            vera = M.subprocess.run

            def spia(cmd, *a, **k):     # intercetta la chiamata e legge il file lista prima che sparisca
                lista = Path(cmd[cmd.index("-i") + 1])
                righe.extend(lista.read_text(encoding="utf-8").splitlines())
                return vera(cmd, *a, **k)

            M.subprocess.run = spia
            try:
                M.ffmpeg_concat_clip(FF.path, segs, segs[0].start + 1, segs[-1].end, cartella / "c.mp4",
                                     cartella / ".tmp")
            finally:
                M.subprocess.run = vera
        durate = [r for r in righe if r.startswith("duration ")]
        self.assertEqual(len(durate), 2, f"una durata per spezzone tranne l'ultimo, trovate {len(durate)}: {righe}")
        self.assertEqual(durate[0], f"duration {self.DURATA:.3f}")
        self.assertTrue(righe[-1].startswith("file "),
                        "l'ultimo spezzone resta senza durata: può essere ancora in scrittura")


def durata_vera(video: Path) -> float:
    """Quanto dura davvero il file, misurato decodificandolo con ffmpeg.

    Prima si chiedeva a ``ffprobe``, e dove ffprobe manca la prova si saltava: ``imageio-ffmpeg``
    porta solo ``ffmpeg``, quindi su Windows — il sistema che il piano vuole poter dichiarare
    provato — la promessa «la clip dura quanto chiesto» non la verificava nessuno (W-01, 19/10).

    ``-progress`` stampa ``out_time=HH:MM:SS.ffffff`` mentre decodifica: l'ultimo valore è quanto
    video è davvero uscito, che è più di quanto direbbe l'intestazione — in un MP4 frammentato la
    durata dichiarata può essere 0. I primi valori possono essere ``N/A``, per questo si scorre
    all'indietro. Il formato ``out_time`` esiste in tutte le versioni di ffmpeg, a differenza di
    ``out_time_us``.
    """
    res = subprocess.run([FF.path, "-v", "error", "-i", str(video), "-f", "null",
                          "-progress", "pipe:1", "-"], capture_output=True, text=True)
    tempi = [r.split("=", 1)[1].strip() for r in res.stdout.splitlines() if r.startswith("out_time=")]
    for valore in reversed(tempi):
        try:
            ore, minuti, secondi = valore.split(":")
            return int(ore) * 3600 + int(minuti) * 60 + float(secondi)
        except ValueError:
            continue
    return -1.0


class EventClipTest(unittest.TestCase):
    def test_delete_removes_clip(self):
        from mirto.events import Event, EventStore

        with tempfile.TemporaryDirectory() as tmp:
            store = EventStore(Path(tmp))
            ev = store.save(Event(camera_id="c", camera_name="C", score=0.9, image=np.zeros((10, 10, 3), np.uint8)))
            clip = Path(ev.image_path).with_suffix(".mp4")
            clip.write_bytes(b"x")
            self.assertEqual(ev.clip_path, clip)
            store.delete([ev.id])
            self.assertFalse(clip.exists())
            store.close()


if __name__ == "__main__":
    unittest.main()


class TelegramClipTest(unittest.TestCase):
    def _bot(self):
        from mirto.notify.telegram import BotHandlers, TelegramBot
        from tests.test_notify import FakeAPI

        class H(BotHandlers):
            def __init__(self):
                self.asked = []

            def clip(self, camera_query, seconds):
                self.asked.append((camera_query, seconds))
                return (b"MP4", "🎞 Ingresso", "c.mp4") if camera_query != "garage" else "Camera non trovata."

        api, h = FakeAPI(), H()
        return api, h, TelegramBot(api, "-100", [111], h)

    def test_clip_replies_to_event_photo(self):
        from mirto.events import Event

        api, _h, bot = self._bot()
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "a.mp4"
            clip.write_bytes(b"VIDEO")
            self.assertFalse(bot.send_event_clip("ev1", clip, "x"))  # foto non ancora inviata
            ev = Event(camera_id="c", camera_name="C", score=0.9, image=np.zeros((10, 10, 3), np.uint8))
            ev.id = "ev1"
            bot.send_event(ev)
            photo_id = api.next_id
            self.assertTrue(bot.send_event_clip("ev1", clip, "🎞 C"))
        method, params, files = api.calls[-1]
        self.assertEqual(method, "sendVideo")
        self.assertEqual(params["reply_parameters"]["message_id"], photo_id)
        self.assertEqual(files["video"][1], b"VIDEO")

    def test_clip_command(self):
        api, h, bot = self._bot()
        bot.handle_update({"message": {"chat": {"id": 5}, "from": {"id": 111}, "text": "/clip ingresso 45"}})
        bot.handle_update({"message": {"chat": {"id": 5}, "from": {"id": 111}, "text": "/video 500"}})
        bot.handle_update({"message": {"chat": {"id": 5}, "from": {"id": 111}, "text": "/clip garage"}})
        self.assertEqual(h.asked, [("ingresso", 45), ("", 120), ("garage", 30)])
        self.assertEqual([c[0] for c in api.calls], ["sendVideo", "sendVideo", "sendMessage"])

    def test_dispatcher_waits_for_photo(self):
        from mirto.notify.dispatcher import NotificationDispatcher

        d = NotificationDispatcher.__new__(NotificationDispatcher)
        d.config = N(get=lambda k, default=None: default)
        sent = {"ok": False}
        d.bot = N(chat_id="-100", send_event_clip=lambda eid, p, c: sent["ok"])
        item = ("ev1", "/x.mp4", "c", time.time())
        self.assertFalse(d._send_clip(item))           # foto non ancora partita: si aspetta
        sent["ok"] = True
        self.assertTrue(d._send_clip(item))
        self.assertTrue(d._send_clip(("ev1", "/x.mp4", "c", time.time() - 3600)))  # troppo vecchia: si lascia


class ReviewFixesTest(unittest.TestCase):
    """Correzioni dopo la revisione: niente cancellazioni alla cieca, arresti che non si bloccano."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.now = time.time()
        self.patch = mock.patch.object(M, "CameraRecorder", FakeRecorder)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def clock(self):
        return self.now

    def test_unknown_disk_space_deletes_nothing(self):
        mgr, _ = make_manager(self.tmp.name, self.clock, mode="continuous", retention_days=30)
        d = mgr.store.cam_dir("c", "C")
        files = [touch(d, self.now - 3600 * i) for i in range(1, 4)]
        with mock.patch.object(RecordingStore, "usage", return_value={"used": 12288, "free": 0, "total": 0,
                                                                     "oldest": None}):
            mgr.cleanup()
        self.assertTrue(all(f.exists() for f in files))
        self.assertFalse(mgr.paused_disk)

    def test_disk_filled_by_others_keeps_last_day(self):
        mgr, _ = make_manager(self.tmp.name, self.clock, mode="continuous", retention_days=30, max_gb=1000,
                              min_free_gb=10)
        d = mgr.store.cam_dir("c", "C")
        old = touch(d, self.now - 3 * 86400)
        recent = touch(d, self.now - 3600)
        with mock.patch.object(RecordingStore, "usage", return_value={"used": 8192, "free": 1e9, "total": 1e12,
                                                                     "oldest": None}):
            mgr.cleanup()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
        self.assertTrue(mgr.paused_disk)

    def test_relative_folder_ignored(self):
        mgr, _ = make_manager(self.tmp.name, self.clock, folder="registrazioni")
        self.assertEqual(mgr.root, Path(self.tmp.name) / "recordings")

    def test_no_new_recorders_after_stop(self):
        mgr, sources = make_manager(self.tmp.name, self.clock)
        sources["a"] = N(info=N(id="a", name="A", kind="local", url=None))
        mgr._stop.set()
        mgr.sync()
        self.assertEqual(mgr.recorders, {})

    def test_covers(self):
        from mirto.recording.store import Segment

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.mp4"
            p.write_bytes(b"x")
            import os

            os.utime(p, (1000, 1000))
            seg = Segment(p, 900, 1000, 1)
            self.assertTrue(M.RecordingManager._covers([seg], 998))
            self.assertFalse(M.RecordingManager._covers([seg], 1000))
            self.assertTrue(M.RecordingManager._covers([seg, Segment(p, 1001, 1002, 1)], 1000))
            self.assertFalse(M.RecordingManager._covers([], 1))

    def test_kill_only_ffmpeg(self):
        import os

        self.assertFalse(M.kill_if_ffmpeg(os.getpid()))

    def test_percent_in_folder(self):
        import os as _os

        cartella = Path("/dati/100%/cam")
        atteso = str(cartella).replace("%", "%%") + _os.sep  # su Windows il separatore è un altro
        out = R.segment_output(cartella, 60)
        self.assertTrue(out[-1].startswith(atteso), out[-1])
        self.assertTrue(out[-1].endswith("%Y%m%d-%H%M%S.mp4"))


@unittest.skipIf(__import__("sys").platform == "win32", "script di shell")
class StuckFfmpegTest(unittest.TestCase):
    def test_stop_does_not_hang_when_ffmpeg_stops_reading(self):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "ffmpeg"
            fake.write_text("#!/bin/sh\nexec sleep 1000\n")
            fake.chmod(0o755)
            ff = FFmpegInfo(path=str(fake), encoder="libx264")
            src = N(info=N(id="mac", name="Mac", kind="local", url=None))
            frame = np.zeros((360, 640, 3), np.uint8)
            src.latest = lambda: (frame, time.time(), 0)
            store = RecordingStore(Path(tmp) / "rec")
            rec = R.CameraRecorder("mac", "Mac", src, store, ff, local_fps=10)
            rec.start()
            time.sleep(1.5)  # il registratore è bloccato a scrivere: sleep non legge
            pid = rec._proc.pid
            t0 = time.monotonic()
            rec.stop()
            self.assertLess(time.monotonic() - t0, 8)
            self.assertIsNotNone(rec._proc.poll())
            self.assertEqual(store.stale_pids(), [])
            self.assertTrue(pid)


class ArmedOnlyTest(unittest.TestCase):
    """Camere che registrano solo con la protezione attiva."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(M, "CameraRecorder", FakeRecorder)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_follows_protection(self):
        mgr, sources = make_manager(self.tmp.name, time.time, armed_only={"a": True})
        mgr.config.d["actions.armed"] = False
        sources["a"] = N(info=N(id="a", name="A", kind="local", url=None))
        sources["b"] = N(info=N(id="b", name="B", kind="local", url=None))
        mgr.sync()
        self.assertEqual(set(mgr.recorders), {"b"})
        self.assertEqual(mgr.status()["waiting_armed"], ["a"])
        mgr.store.cam_dir("a", "A")
        self.assertFalse(mgr.request_clip(N(id="1", camera_id="a", ts=time.time(), image_path="/x/a.jpg")))
        self.assertIsNone(mgr.live_clip("a", 30)[0])
        mgr.config.d["actions.armed"] = True
        mgr.sync()
        self.assertEqual(set(mgr.recorders), {"a", "b"})
        self.assertEqual(mgr.status()["waiting_armed"], [])
        mgr.config.d["actions.armed"] = False
        mgr.sync()
        self.assertEqual(set(mgr.recorders), {"b"})


class CameraStateTest(unittest.TestCase):
    """Colonna «Adesso» delle Impostazioni: cosa fa la registrazione di ogni camera."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(M, "CameraRecorder", FakeRecorder)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_states(self):
        mgr, sources = make_manager(self.tmp.name, time.time, mode="events",
                                    cameras={"c": "continuous", "o": "off"}, armed_only={"p": True})
        mgr.config.d["actions.armed"] = False
        for cid in ("a", "c", "p"):
            sources[cid] = N(info=N(id=cid, name=cid.upper(), kind="local", url=None))
        mgr.sync()
        cam = lambda cid, **kw: dict({"id": cid, "enabled": True, "connected": True}, **kw)  # noqa: E731
        self.assertEqual(mgr.camera_state(cam("a"))[0], "ok")
        self.assertIn("eventi", mgr.camera_state(cam("a"))[1])
        self.assertEqual(mgr.camera_state(cam("c")), ("ok", "registra tutto"))
        self.assertEqual(mgr.camera_state(cam("o"))[0], "off")
        self.assertEqual(mgr.camera_state(cam("p"))[0], "paused")
        self.assertEqual(mgr.camera_state(cam("x", enabled=False))[0], "off")
        self.assertEqual(mgr.camera_state(cam("x", connected=False))[0], "off")
        mgr.recorders["a"].state, mgr.recorders["a"].error = R.STATE_ERROR, "boom"
        self.assertEqual(mgr.camera_state(cam("a")), ("error", "ferma: boom"))
        mgr.paused_disk = True
        self.assertEqual(mgr.camera_state(cam("c"))[0], "error")


class TimelineTest(unittest.TestCase):
    """Logica della vista Rivedi."""

    def seg(self, a, b):
        from mirto.recording.store import Segment

        return Segment(Path(f"/x/{int(a)}.mp4"), a, b, 1)

    @unittest.skipUnless(hasattr(time, "tzset"), "time.tzset non esiste su Windows")
    def test_day_bounds_dst(self):
        import datetime as dt
        import os

        from mirto.recording import timeline as TL

        old = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Rome"
        time.tzset()
        try:
            a, b = TL.day_bounds(dt.date(2026, 10, 25))  # cambio dell'ora: la giornata dura 25 ore
            self.assertEqual(b - a, 25 * 3600)
            a, b = TL.day_bounds(dt.date(2026, 10, 17))
            self.assertEqual(b - a, 24 * 3600)
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()

    def test_spans_merge_small_gaps(self):
        from mirto.recording import timeline as TL

        segs = [self.seg(0, 60), self.seg(61, 120), self.seg(300, 360)]
        self.assertEqual(TL.spans(segs, 0, 1000), [(0, 120), (300, 360)])
        self.assertEqual(TL.spans(segs, 30, 330), [(30, 120), (300, 330)])

    def test_covered(self):
        from mirto.recording import timeline as TL

        segs = [self.seg(0, 60), self.seg(30, 90), self.seg(200, 260)]
        self.assertEqual(TL.covered(segs, 0, 120), 90)  # sovrapposti contati una volta sola
        self.assertEqual(TL.covered(segs, 100, 190), 0)
        self.assertEqual(TL.covered(segs, 230, 300), 30)

    def test_locate_and_next(self):
        from mirto.recording import timeline as TL

        segs = [self.seg(0, 60), self.seg(60, 120), self.seg(300, 360)]
        p = TL.locate(segs, 75)
        self.assertEqual((p.segment.start, p.offset, p.exact), (60, 15, True))
        p = TL.locate(segs, 200)  # buco: si parte dal tratto dopo
        self.assertEqual((p.segment.start, p.offset, p.exact), (300, 0, False))
        self.assertIsNone(TL.locate(segs, 500))
        self.assertEqual(TL.next_segment(segs, segs[1]).start, 300)
        self.assertIsNone(TL.next_segment(segs, segs[2]))

    def test_events(self):
        from mirto.recording import timeline as TL

        evs = [{"ts": 10, "label": "person"}, {"ts": 50, "label": "sound:glass"}, {"ts": 90, "label": "bird:pigeon"}]
        self.assertEqual(TL.neighbor_event(evs, 10, True)["ts"], 50)
        self.assertEqual(TL.neighbor_event(evs, 50, False)["ts"], 10)
        self.assertIsNone(TL.neighbor_event(evs, 95, True))
        self.assertEqual([TL.event_color_kind(e["label"]) for e in evs], ["person", "sound", "other"])
        segs = [self.seg(40, 60)]  # solo l'evento delle 50 ha un video: gli altri hanno solo la foto
        self.assertEqual([e["ts"] for e in TL.playable_events(evs, segs)], [50])

    def test_store_between(self):
        from mirto.events import Event, EventStore

        with tempfile.TemporaryDirectory() as tmp:
            store = EventStore(Path(tmp))
            for i, cam in enumerate(("a", "b", "a")):
                ev = Event(camera_id=cam, camera_name=cam, score=0.9, image=np.zeros((4, 4, 3), np.uint8))
                ev.ts = 1000 + i
                store.save(ev)
            self.assertEqual([e["ts"] for e in store.between(0, 2000, "a")], [1000, 1002])
            self.assertEqual(len(store.between(1001, 2000)), 2)
            store.close()


@unittest.skipUnless(FF.ok and FF.encoder, "ffmpeg non disponibile")
class ExportTest(unittest.TestCase):
    def test_export_and_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = M.RecordingManager(Cfg(), N(sources={}), Path(tmp))
            d = mgr.store.cam_dir("c", "C")
            t0 = float(int(time.time()) - 100)
            # due spezzoni veri da 3 s ciascuno
            import subprocess

            for i in range(2):
                name = time.strftime("%Y%m%d-%H%M%S.mp4", time.gmtime(t0 + 3 * i))
                subprocess.run([FF.path, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10",
                                "-t", "3", "-c:v", FF.encoder, "-pix_fmt", "yuv420p", "-g", "10", str(d / name)],
                               check=True)
            out = Path(tmp) / "export.mp4"
            self.assertEqual(mgr.export("c", t0 + 1, t0 + 5, out), "")
            self.assertGreater(out.stat().st_size, 1000)
            self.assertIn("Nessuna", mgr.export("c", t0 + 1000, t0 + 1005, Path(tmp) / "x.mp4"))
            seg = mgr.segments("c")[0]
            jpg = Path(tmp) / "f.jpg"
            self.assertEqual(mgr.frame_at(seg, 1.5, jpg), "")
            self.assertGreater(jpg.stat().st_size, 500)
            self.assertEqual([c for c, _n in mgr.recorded_cameras()], ["c"])


class ClipSegmentsTest(unittest.TestCase):
    def test_clips_become_playable_spans(self):
        from mirto.recording import timeline as TL
        from mirto.recording.store import Segment

        with tempfile.TemporaryDirectory() as tmp:
            img1, img2, img3 = (Path(tmp) / f"{i}.jpg" for i in range(3))
            img1.with_suffix(".mp4").write_bytes(b"x" * 10)
            img2.with_suffix(".mp4").write_bytes(b"x" * 10)  # coperta dalla registrazione continua
            events = [{"ts": 100.0, "image_path": str(img1)}, {"ts": 1000.0, "image_path": str(img2)},
                      {"ts": 2000.0, "image_path": str(img3)}]  # senza clip
            segs = [Segment(Path("/x/a.mp4"), 900, 1200, 1)]
            clips = TL.clip_segments(events, segs, 10, 20)
            self.assertEqual([(c.start, c.end, c.path.name) for c in clips], [(90.0, 120.0, "0.mp4")])


class TimelineZoomTest(unittest.TestCase):
    """Zoom della barra di Rivedi (serve PySide6: sul Mac sì, nell'ambiente dei test automatici forse no)."""

    def test_zoom_history(self):
        import importlib.util

        if importlib.util.find_spec("PySide6") is None:
            self.skipTest("PySide6 non disponibile")
        from PySide6.QtWidgets import QApplication

        from mirto.gui.review import MIN_WINDOW, TimelineBar

        _app = QApplication.instance() or QApplication([])
        b = TimelineBar()
        b.set_day(0.0, 86400.0)
        self.assertFalse(b.zoomed)
        b.zoom_to(3600, 7200)
        b.zoom_to(3600, 3610)  # troppo stretto: si allarga al minimo
        self.assertEqual(b.t1 - b.t0, MIN_WINDOW)
        b.set_cursor(5000)  # la riproduzione esce dalla finestra: la finestra la segue
        self.assertTrue(b.t0 <= 5000 <= b.t1)
        b.zoom_back()
        self.assertEqual((b.t0, b.t1), (3600, 7200))
        b.zoom_back()
        self.assertFalse(b.zoomed)


class DimensioneDuranteLaScritturaTest(unittest.TestCase):
    """Il registratore capisce che il flusso è vivo guardando se l'ultimo spezzone cresce.

    Su Windows i dati della voce di cartella non si aggiornano finché il file è aperto: ``os.scandir``
    continua a dichiarare la dimensione di quando il file è nato. Il risultato, su un PC vero (W-01,
    19/10): «Registrazione ferma: nessun dato dalla camera da 30 s» ogni trenta secondi, ffmpeg
    ammazzato e riavviato all'infinito, mentre nello stesso minuto il registro diceva «cancellati 2
    spezzoni» — cioè i file c'erano e si rinnovavano.

    Qui la voce di cartella mente come su Windows, e la dimensione deve venire lo stesso dal file.
    """

    def test_the_size_comes_from_the_file_not_from_the_folder(self):
        from mirto.recording import store as S

        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            spezzone = cartella / "20261019-182352.mp4"
            spezzone.write_bytes(b"x" * 4096)

            class VoceBugiarda:          # os.scandir su Windows, con lo spezzone ancora aperto
                name = spezzone.name
                path = str(spezzone)

                def stat(self, *a, **k):
                    return os.stat_result((0,) * 10)     # dimensione 0: per la cartella il file è fermo

            class Scansione:
                def __enter__(self): return [VoceBugiarda()]
                def __exit__(self, *a): return False

            vero = S.os.scandir
            S.os.scandir = lambda _cartella: Scansione()
            try:
                percorso, dimensione = S.RecordingStore.newest(cartella)
            finally:
                S.os.scandir = vero

        self.assertEqual(percorso, spezzone)
        self.assertEqual(dimensione, 4096,
                         "la dimensione deve arrivare dal file aperto, non dalla voce di cartella")

    def test_a_file_that_cannot_be_opened_falls_back_to_the_folder(self):
        """Se il file sparisce fra una riga e l'altra non si alza un'eccezione: zero e si va avanti."""
        from mirto.recording.store import dimensione_vera

        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(dimensione_vera(Path(tmp) / "non-esiste.mp4"), 0)


class PuntiniDegliEventiTest(unittest.TestCase):
    """I puntini della barra di Rivedi: raggruppati per posizione, e calcolati una volta sola.

    Con una giornata piena di eventi la barra diventava lenta: il raggruppamento si rifaceva a ogni
    ridisegno, cioè dieci volte al secondo mentre il video scorre (segnalato sul PC Windows il
    19/10). Qui si prova la regola, che adesso vive fuori dal disegno e si può misurare.
    """

    @staticmethod
    def x_of(ts):
        return (ts - 1_000_000) / 10          # dieci secondi = un pixel

    def eventi(self, *tempi, label="person"):
        return [{"ts": 1_000_000 + t, "label": label} for t in tempi]

    def test_events_closer_than_four_pixels_become_one_dot(self):
        from mirto.recording import timeline as TL

        # 0 s, 10 s e 20 s stanno in tre pixel: un puntino solo, che dice «qui ce ne sono tre»
        gruppi = TL.group_events(self.eventi(0, 10, 20), 1_000_000, 1_000_100, self.x_of)
        self.assertEqual(len(gruppi), 1)
        x, genere, quanti = gruppi[0]
        self.assertEqual((genere, quanti), ("person", 3))

    def test_events_far_apart_stay_separate(self):
        from mirto.recording import timeline as TL

        gruppi = TL.group_events(self.eventi(0, 60, 120), 1_000_000, 1_000_200, self.x_of)
        self.assertEqual([q for _x, _g, q in gruppi], [1, 1, 1])

    def test_a_person_wins_over_an_animal_and_a_sound_in_the_same_dot(self):
        from mirto.recording import timeline as TL

        misti = (self.eventi(0, label="sound:dog") + self.eventi(10, label="cat")
                 + self.eventi(20, label="person"))
        gruppi = TL.group_events(misti, 1_000_000, 1_000_100, self.x_of)
        self.assertEqual(len(gruppi), 1)
        self.assertEqual(gruppi[0][1], "person",
                         "il puntino deve dire che lì c'è una persona, non fare una media")

    def test_events_outside_the_visible_window_are_not_drawn(self):
        from mirto.recording import timeline as TL

        gruppi = TL.group_events(self.eventi(-500, 50, 5000), 1_000_000, 1_000_100, self.x_of)
        self.assertEqual(len(gruppi), 1, "solo quello dentro la finestra visibile")



class CancellareUnaCameraTest(unittest.TestCase):
    """Togliere di mezzo una camera che non c'è più, senza aprire il Finder.

    Marco, 14/11: *«la combo in Rivedi mostra tutti i dispositivi che hanno registrato ma non c'è
    modo di eliminare tutto dalla memoria; non so neanche cosa ci sia salvato sotto bagno perché
    chissà di che giorni era»*. Una voce che resta per sempre, con dentro chissà che, è peggio di
    una voce in meno: sembra un difetto e non si sa da che parte prenderla.
    """

    def setUp(self):
        import tempfile
        from pathlib import Path

        from mirto.recording.store import RecordingStore

        self.cartella = tempfile.TemporaryDirectory()
        self.addCleanup(self.cartella.cleanup)
        self.radice = Path(self.cartella.name)
        self.store = RecordingStore(self.radice)
        self.store.ensure()

    def _camera(self, cam_id: str, nome: str, quanti: int = 3) -> None:
        d = self.store.cam_dir(cam_id, nome)
        for i in range(quanti):
            (d / f"pezzo{i}.mp4").write_bytes(b"x" * 1024)

    def test_misura_quello_che_c_e(self):
        self._camera("bagno", "Bagno", quanti=4)
        quanti, byte = self.store.misura_camera("bagno")
        self.assertEqual(quanti, 4, "camera.json è il cartellino col nome, non una registrazione")
        self.assertGreaterEqual(byte, 4 * 1024, "lo spazio invece si conta tutto: è quello che si libera")

    def test_di_una_camera_che_non_ha_niente_non_misura_niente(self):
        self.assertEqual(self.store.misura_camera("mai_vista"), (0, 0))

    def test_cancellarla_la_toglie_dal_disco_e_dall_elenco(self):
        self._camera("bagno", "Bagno")
        self._camera("porta", "Porta")
        self.assertIn("bagno", self.store.cameras())
        self.assertEqual(self.store.rimuovi_camera("bagno"), "")
        self.assertNotIn("bagno", self.store.cameras(),
                         "senza camera.json la voce deve sparire dall'elenco di Rivedi")
        self.assertFalse(self.store.cam_dir("bagno").exists())

    def test_non_tocca_le_altre(self):
        self._camera("bagno", "Bagno")
        self._camera("porta", "Porta")
        self.store.rimuovi_camera("bagno")
        self.assertIn("porta", self.store.cameras())
        self.assertEqual(self.store.misura_camera("porta")[0], 3)

    def test_cancellare_una_che_non_c_e_non_e_un_errore(self):
        self.assertEqual(self.store.rimuovi_camera("mai_vista"), "")

    def test_la_prima_serratura_un_id_storto_non_esce_dalla_cartella(self):
        """``safe_dir_name`` neutralizza i «..»: la cartella resta sotto la radice."""
        d = self.store.cam_dir("../non_toccare")
        self.assertTrue(d.resolve().is_relative_to(self.radice.resolve()), f"{d} è uscita")

    def test_la_seconda_serratura_un_percorso_fuori_si_rifiuta(self):
        """E se un giorno la prima venisse tolta, questa deve reggere da sola.

        La prova di prima non bastava: passava anche togliendo il controllo, perché il «..» non
        arrivava mai fin lì. Qui il percorso fuori si impone a mano — è l'unico modo di provare la
        serratura invece di quella davanti — e con un ``rmtree`` dall'altra parte non è una
        verifica che si possa lasciare a una sola.
        """
        import shutil
        from pathlib import Path

        fuori = Path(self.cartella.name).parent / "non_toccare"
        fuori.mkdir(exist_ok=True)
        (fuori / "importante.txt").write_text("non cancellarmi")
        self.addCleanup(lambda: shutil.rmtree(fuori, ignore_errors=True))
        self.store.cam_dir = lambda _cam_id, name=None: fuori      # la prima serratura non c'è più
        guaio = self.store.rimuovi_camera("qualunque")
        self.assertTrue(guaio, "doveva rifiutarsi e dire perché")
        self.assertTrue((fuori / "importante.txt").exists(),
                        "ha cancellato fuori dalla cartella delle registrazioni")

    def test_una_camera_senza_registrazioni_sta_comunque_nell_elenco(self):
        """Il caso che il pulsante «Elimina» sbagliava il 15/11.

        A far comparire una camera in *Rivedi* è ``camera.json``, non i video: quando i video sono
        stati cancellati da sé per vecchiaia o per spazio, la voce resta e dentro non c'è niente.
        È il caso normale di una camera smessa da un po', non un caso limite — ed è quello in cui
        «non c'è niente da cancellare» era la risposta più inutile possibile, perché togliere la
        voce era proprio quello che serviva.
        """
        self.store.cam_dir("bagno", "Bagno")        # solo il cartellino, nessun video
        quanti, byte = self.store.misura_camera("bagno")
        self.assertEqual(quanti, 0, "nessuna registrazione")
        self.assertGreater(byte, 0, "ma la cartella c'è, col cartellino dentro")
        self.assertIn("bagno", self.store.cameras(), "senza video resta comunque nell'elenco")

    def test_toglierla_funziona_anche_quando_non_ha_registrazioni(self):
        self.store.cam_dir("bagno", "Bagno")
        self.assertEqual(self.store.rimuovi_camera("bagno"), "")
        self.assertNotIn("bagno", self.store.cameras())

    def test_chi_registra_si_rifa_la_cartella_da_solo(self):
        """Per questo si può cancellare tutto senza pensarci: la cartella non è una cosa da salvare.

        ``cam_dir`` col nome la ricrea, ed è quello che fa ``folder_for`` al primo video. Quindi
        l'elenco di *Rivedi* finisce per mostrare quello che esiste davvero: se la camera c'è,
        torna da sola; se non c'è più, resta sparita.
        """
        self._camera("porta", "Porta")
        self.store.rimuovi_camera("porta")
        self.assertFalse(self.store.cam_dir("porta").exists())
        self.store.cam_dir("porta", "Porta")        # come fa «folder_for» quando riparte
        self.assertIn("porta", self.store.cameras(), "ricomparsa da sé, col suo nome")


class ChiRiprovaSuUnCollegamentoCheNonCeLaFaPeggioraLeCoseTest(unittest.TestCase):
    """Il 12/12/2026 la registrazione di una camera è ripartita **26 volte in 90 minuti**, per otto ore.

    Il difetto era di quattro secondi:

        if time.monotonic() - t0 > 120:   # il tentativo è durato più di due minuti
            backoff = 2.0                 # ...allora è andata bene: riparti da due secondi

    e nel registro i tentativi duravano **124 secondi** — MediaMTX scollegava il lettore lento poco
    dopo i due minuti. Ogni tentativo si qualificava come «sano», azzerava l'attesa, e il giro
    ripartiva da due secondi. La scala di attesa c'era, ed è questo che la rende una lezione: non
    mancava, non è mai salita di un gradino, e nessuno poteva accorgersene guardando il codice.

    E ogni martellata riempiva il canale che era la causa del fallimento.
    """

    def test_un_tentativo_che_tiene_azzera_l_attesa(self):
        from mirto.recording.recorder import PRIMA_ATTESA, TENTATIVO_SANO, quanto_aspettare

        attesa, resa = quanto_aspettare([TENTATIVO_SANO, TENTATIVO_SANO + 5])
        self.assertEqual((attesa, resa), (PRIMA_ATTESA, False))

    def test_due_minuti_non_sono_un_tentativo_riuscito(self):
        """Il cuore del difetto: 124 secondi non dicono «il collegamento regge»."""
        from mirto.recording.recorder import PRIMA_ATTESA, quanto_aspettare

        attese = [quanto_aspettare([124.0] * n)[0] for n in range(1, 5)]
        self.assertEqual(attese, [PRIMA_ATTESA, PRIMA_ATTESA * 2, PRIMA_ATTESA * 4, PRIMA_ATTESA * 8],
                         f"l'attesa non sale: {attese} — è il difetto del 12/12")

    def test_dopo_troppi_tentativi_corti_si_arrende_e_lo_dice(self):
        from mirto.recording.recorder import RESA_RIPROVA, TROPPI_RIAVVII, quanto_aspettare

        attesa, resa = quanto_aspettare([124.0] * TROPPI_RIAVVII)
        self.assertTrue(resa, "continua a provare per sempre su un collegamento che non porta il flusso")
        self.assertEqual(attesa, RESA_RIPROVA)
        self.assertGreaterEqual(RESA_RIPROVA, 300,
                                "si «arrende» e riprova dopo pochi minuti: è martellare con un altro nome")

    def test_ma_se_poi_il_collegamento_torna_riprende_subito(self):
        """Una resa che non si sblocca è una registrazione spenta per sempre: quello è un altro guasto."""
        from mirto.recording.recorder import PRIMA_ATTESA, TENTATIVO_SANO, quanto_aspettare

        storia = [124.0] * 8 + [TENTATIVO_SANO + 1]
        self.assertEqual(quanto_aspettare(storia), (PRIMA_ATTESA, False))

    def test_in_otto_ore_non_fa_ventisei_ripartenze(self):
        """La prova che riproduce la notte del 12/12 e misura il prima e il dopo.

        Si simulano otto ore in cui ogni tentativo dura 124 secondi (quello che è successo davvero) e
        si contano le ripartenze. Prima erano 26 ogni 90 minuti; con la resa devono essere poche
        decine in tutta la notte, non centinaia.
        """
        from mirto.recording.recorder import quanto_aspettare

        durata_tentativo, trascorso, ripartenze, durate = 124.0, 0.0, 0, []
        while trascorso < 8 * 3600:
            durate.append(durata_tentativo)
            trascorso += durata_tentativo
            attesa, _resa = quanto_aspettare(durate)
            trascorso += attesa
            ripartenze += 1
        self.assertLess(ripartenze, 60,
                        f"{ripartenze} ripartenze in otto ore: con il difetto erano circa 140")


class IlComandoCheSiMandaDavveroAFfmpegTest(unittest.TestCase):
    """La prova che mancava, e che il 12/12/2026 mi avrebbe fermato prima di Marco.

    Quel giorno ho aggiunto il ramo del flusso piccolo dentro `_copy_once` e ho rotto **due** cose con
    un inserimento solo, perché il pezzo nuovo si è mangiato una riga di quello che c'era:

    * `indirizzo = piccolo` — ma `indirizzo` serve al confronto «la camera ha cambiato indirizzo?»,
      che guarda `source.info.url`, cioè il flusso **grande**. Scrivendoci il piccolo, il confronto era
      sempre diverso: il registratore si credeva davanti a una camera che cambiava indirizzo ogni volta
      e si riavviava di continuo. Nel registro di Marco «avviata» e «ferma» ogni quaranta secondi, e
      **zero file scritti in quaranta minuti**;
    * e il ramo dell'audio ha perso il suo `-map 0:a:0?`, che era finito sotto il ramo nuovo.

    Le prove che avevo scritto guardavano `_url_piccolo()` e l'**ordine** delle righe nel sorgente:
    tutte verdi, e il programma non registrava niente. Nessuna costruiva il comando che si manda
    davvero a ffmpeg, e il difetto era proprio lì. Questa lo costruisce.
    """

    def _rec(self, *, piccolo: str = "", audio: str = ""):
        import types

        from mirto.recording.recorder import CameraRecorder

        r = CameraRecorder.__new__(CameraRecorder)
        r.cam_id, r.name = "net:porta", "Porta"
        r.folder = Path(tempfile.mkdtemp())
        r.segment_seconds = 60
        r.ffmpeg = types.SimpleNamespace(path="/finto/ffmpeg")
        r.basso_resolver = (lambda _c: piccolo) if piccolo else None
        r.audio_resolver = (lambda _c: audio) if audio else None
        # **Il finto deve perdere le credenziali se il programma le perde.** Fino al 13/12/2026 qui
        # `info.url` e `stream_url()` rispondevano la stessa identica stringa, e quello nascondeva
        # tutto: nel programma vero `info.url` è **senza** utente e password (restano nel
        # portachiavi, fuori da configurazione e registri) e `stream_url()` le rimette. Un finto che
        # non fa questa differenza non può vedere un indirizzo che le perde per strada — ed è
        # esattamente quello che succedeva passando al flusso del nodo col microfono.
        grande = "rtsp://n.local:8554/cam"
        r.source = types.SimpleNamespace(info=types.SimpleNamespace(url=grande),
                                         stream_url=lambda: "rtsp://marco:segreta@n.local:8554/cam")
        r._stop, r._kick = threading.Event(), threading.Event()
        r._codec = {}
        r.visto = []
        r._probe_codec = lambda _u: "h264"
        r._newest_size = lambda: ("", 0)
        r._last_error = lambda t: t

        def finto_spawn(cmd):
            r.visto = list(cmd)
            return types.SimpleNamespace(poll=lambda: 0, returncode=0)

        r._spawn = finto_spawn
        return r

    def _indirizzo(self, cmd: list[str]) -> str:
        return cmd[cmd.index("-i") + 1]

    def test_senza_flusso_piccolo_registra_il_grande_e_senza_audio(self):
        r = self._rec()
        r._copy_once()
        self.assertEqual(self._indirizzo(r.visto), "rtsp://marco:segreta@n.local:8554/cam")
        self.assertIn("-an", r.visto)

    def test_col_flusso_piccolo_registra_quello(self):
        r = self._rec(piccolo="rtsp://n.local:8554/cam-basso")
        r._copy_once()
        self.assertEqual(self._indirizzo(r.visto), "rtsp://marco:segreta@n.local:8554/cam-basso")

    def test_lindirizzo_col_microfono_porta_le_credenziali(self):
        """Il 13/12/2026 non le portava, e il nodo rispondeva **401 Unauthorized**.

        Gli indirizzi che il nodo dichiara arrivano nudi di proposito: utente e password stanno nel
        portachiavi. Chi apre il flusso normale le rimette (`stream_url()`); passando all'indirizzo
        col microfono si buttava via quell'indirizzo e con lui le credenziali. Cinque 401 di fila,
        la resa, l'archivio che rimbalza fra computer e nodo, e tre avvisi di salute in una sera.
        """
        r = self._rec(audio="rtsp://n.local:8554/cam-audio")
        r._copy_once()
        self.assertEqual(self._indirizzo(r.visto), "rtsp://marco:segreta@n.local:8554/cam-audio",
                         "l'indirizzo col microfono parte senza utente e password: il nodo risponde 401")

    def test_lindirizzo_piccolo_porta_le_credenziali(self):
        """Stesso difetto, stessa riga: il flusso piccolo arriva nudo com'è arrivato quello audio."""
        r = self._rec(piccolo="rtsp://n.local:8554/cam-basso")
        r._copy_once()
        self.assertEqual(self._indirizzo(r.visto), "rtsp://marco:segreta@n.local:8554/cam-basso")

    def test_una_camera_senza_password_resta_senza(self):
        """Non si inventa un utente dove non ce n'è: una camera aperta si apre aperta."""
        import types

        r = self._rec(audio="rtsp://n.local:8554/cam-audio")
        nudo = "rtsp://n.local:8554/cam"
        r.source = types.SimpleNamespace(info=types.SimpleNamespace(url=nudo), stream_url=lambda: nudo)
        r._copy_once()
        self.assertEqual(self._indirizzo(r.visto), "rtsp://n.local:8554/cam-audio")

    def test_col_flusso_piccolo_non_chiede_un_audio_che_non_c_e(self):
        """`cam-basso` è un video solo: chiedergli una traccia audio è chiedere niente a nessuno."""
        r = self._rec(piccolo="rtsp://n.local:8554/cam-basso")
        r._copy_once()
        self.assertIn("-an", r.visto)
        self.assertNotIn("0:a:0?", r.visto)

    def test_con_l_audio_chiesto_lo_mappa_davvero(self):
        """Il ramo che si era perso la sua riga: `url` cambiava e `-map 0:a:0?` restava indietro."""
        r = self._rec(audio="rtsp://n.local:8554/cam-audio")
        r._copy_once()
        self.assertEqual(self._indirizzo(r.visto), "rtsp://marco:segreta@n.local:8554/cam-audio")
        self.assertIn("0:a:0?", r.visto, "chiede il flusso con l'audio e poi non mappa l'audio")
        self.assertNotIn("-an", r.visto)

    def test_il_flusso_piccolo_non_fa_credere_che_la_camera_abbia_cambiato_indirizzo(self):
        """Il difetto vero, e si vede solo facendo girare il giro due volte.

        Il registratore chiede `_kick` quando `source.info.url` non combacia con l'indirizzo con cui
        ha aperto ffmpeg. Se quell'indirizzo diventa quello del flusso piccolo, non combacia **mai**, e
        il registratore riparte per sempre senza scrivere niente.
        """
        r = self._rec(piccolo="rtsp://n.local:8554/cam-basso")
        # ffmpeg resta vivo: così il giro arriva al confronto dell'indirizzo invece di uscire subito.
        import types
        vivo = types.SimpleNamespace(poll=lambda: None, returncode=None)
        r._spawn = lambda cmd: (setattr(r, "visto", list(cmd)), vivo)[1]
        chiamate = {"n": 0}

        def ferma_il_giro():
            chiamate["n"] += 1
            if chiamate["n"] > 2:
                r._stop.set()
            return ("", 0)

        r._newest_size = ferma_il_giro
        r._copy_once()
        self.assertFalse(r._kick.is_set(),
                         "si crede davanti a una camera che cambia indirizzo e si riavvia a vuoto")


class NodoFinto:
    """Un nodo che tiene spezzoni in memoria e li «scarica» scrivendo byte finti."""

    def __init__(self, spezzoni: list[tuple[float, float, int]], nome: str = "Porta"):
        # (inizio, fine, byte)
        self.spezzoni = spezzoni
        self.node = N(name=nome)
        self.chiesti: list[tuple[float, float]] = []
        self.scaricati: list[str] = []
        self.esplode = False
        self.prima_del_download = None   # per provare che un download lento non blocca il battito
        # Nomi che il nodo elenca e poi non ha più: l'anello di MediaMTX li cancella da sé, e fra
        # l'elenco e lo scaricamento può passare un minuto. Rispondono 404, come il nodo vero.
        self.svaniti: set[str] = set()
        self.guasti: set[str] = set()     # nomi su cui il collegamento cade: un guasto, non un 404
        self.chiamate: list[str] = []     # ogni richiesta partita, anche quelle che non finiscono
        self.dopo_il_download = None      # per far cadere la camera *fra* un file e l'altro
        self.lenti: set[str] = set()      # nomi che non arrivano: il collegamento non ce la fa
        self.scadenze: list[float | None] = []   # quanto tempo gli e' stato dato, file per file
        # Lo stato che il nodo vero allega all'elenco. `None` = un nodo di versione vecchia, che non
        # lo manda affatto: quel caso deve restare muto, non diventare un allarme.
        self.stato: dict | None = None

    def recordings(self, t0=None, t1=None):
        if self.esplode:
            raise RuntimeError("nodo spento")
        self.chiesti.append((t0, t1))
        res = {"spezzoni": [{"nome": name_at(a), "inizio": a, "fine": b, "byte": n}
                            for a, b, n in self.spezzoni
                            if (t0 is None or b >= t0) and (t1 is None or a <= t1)]}
        if self.stato is not None:
            res["stato"] = self.stato
        return res

    def download_recording(self, name, dest, stop=None, timeout=None, scade_dopo=None):
        # La firma e' quella del nodo vero, parametro per parametro: un finto che ne accetta meno
        # fa passare le prove e poi rompe sul campo, e un finto che ne accetta di piu' non prova
        # niente di quello che succede davvero.
        self.chiamate.append(name)
        self.scadenze.append(scade_dopo)
        if name in self.lenti:
            raise NodeError(f"Lo spezzone {name} non arriva: lasciato dopo {int(scade_dopo or 0)} secondi",
                            {"troppo_lento": True})
        if self.prima_del_download is not None:
            self.prima_del_download(stop)
        # **Come il nodo vero**: `stop` viene consultato ogni 256 KB, e se si accende a meta' il
        # file resta nel temporaneo e la chiamata muore con «Download interrotto». Un finto che
        # ignorasse lo stop renderebbe verdi delle prove che sul campo non proteggono niente.
        if stop is not None and stop.is_set():
            raise NodeError(f"Download dello spezzone {name} interrotto")
        if name in self.svaniti:
            raise NodeError(f"Nodo {self.node.name}: 404 spezzone sconosciuto", {"stato_http": 404})
        if name in self.guasti:
            raise NodeError(f"Nodo {self.node.name}: collegamento interrotto")
        byte = next((n for a, b, n in self.spezzoni if name_at(a) == name), 0)
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"x" * byte)
        self.scaricati.append(name)
        if self.dopo_il_download is not None:
            self.dopo_il_download(name)
        return byte


class LoSpecchioDegliSpezzoniDelNodoTest(unittest.TestCase):
    """**Una copia di file non è un flusso in diretta, ed è tutta la differenza.**

    Il 12/12/2026 la registrazione del Mac dalla camera di un nodo si rompeva ogni due minuti: a
    −75 dBm il Mac non stava al passo, MediaMTX scollegava il lettore lento, ffmpeg usciva con codice
    0 e Mirto ripartiva — ventisei volte in novanta minuti. La cura tentata quella mattina, un secondo
    flusso piccolo dal sensore, ha mandato in ginocchio il codificatore hardware del Raspberry (600
    errori al minuto) e tolto la camera a tutti, Mirto e nodo compresi.

    Marco, quella sera: *«però esiste la sincronizzazione in parallelo che manda gli spezzoni, no?»*.
    Esiste dal 17/10 e nessuno la faceva girare da sé. Ed è migliore, perché il flusso piccolo
    cercava di rendere il video **più piccolo** quando il problema era farlo **in tempo reale**: una
    copia di file rallenta e riprende invece di spezzarsi, recupera un buco invece di perderlo, e non
    chiede niente al codificatore. *Un collegamento non deve essere veloce: deve essere veloce in
    media.*
    """

    T = 1_800_000_000.0

    @staticmethod
    def _spezzone_locale(cartella, quando: float, byte: int):
        """Uno spezzone registrato da **questo** computer, come lo lascia ffmpeg.

        La data di modifica del file va messa a mano: lo store calcola la fine di uno spezzone da
        lì, e un file scritto adesso con un nome del 2027 risulterebbe lungo zero secondi. Non è un
        dettaglio della prova: è lo stesso calcolo che gira in casa di Marco.
        """
        import os  # noqa: PLC0415

        p = cartella / name_at(quando)
        p.write_bytes(b"x" * byte)
        os.utime(p, (quando + 60, quando + 60))
        return p

    def banco(self, tmp, ora, spezzoni, stato="online", **cfg):
        mgr, sources = make_manager(tmp, lambda: ora[0], **{"mode": "continuous", **cfg})
        # `status` come lo pubblica CameraSource: «online», «offline», «connecting». Di serie in
        # linea, perché queste prove parlano della copia e non della camera.
        sources["cam"] = N(info=N(name="Porta"), status=stato)
        nodo = NodoFinto(spezzoni)
        mgr.node_client_for = lambda cid: nodo if cid == "cam" else None
        return mgr, nodo

    def test_uno_spezzone_copiato_e_uno_spezzone_normale(self):
        """Il punto di tutto: non serve nessun concetto nuovo.

        Il nodo nomina i suoi spezzoni `%Y%m%d-%H%M%S` e `store.NAME_RE` è esattamente quel nome;
        `segments_in` li scopre **dai nomi dei file in una cartella**. Scritto nella cartella della
        camera, uno spezzone del nodo *è* una registrazione come le altre: la vede Rivedi, la conta
        lo spazio, la pota la conservazione, la taglia `export`.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096)])
            self.assertEqual(mgr.un_giro_di_specchio(), 2)
            segs = mgr.store.segments("cam")
            self.assertEqual([s.start for s in segs], [self.T, self.T + 60],
                             "la copia non è finita fra le registrazioni: è una cache travestita")
            self.assertGreaterEqual(mgr.store.usage()["used"], 8192, "non viene contata nello spazio")
            self.assertEqual(len(nodo.scaricati), 2)

    def test_non_riscarica_quello_che_la_conservazione_ha_potato(self):
        """Il difetto che fa girare la rete per sempre, e che guardando un solo giro sembra normale.

        `cleanup()` pota per conservazione e per spazio; se lo specchio non tenesse un segno di dove
        è arrivato, al giro dopo ritroverebbe quegli spezzoni sul nodo e li riscaricherebbe, e i due
        si combatterebbero in eterno su un collegamento stretto.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            self.assertEqual(mgr.un_giro_di_specchio(), 1)
            for s in mgr.store.segments("cam"):   # come farebbe la conservazione
                mgr.store.delete(s)
            self.assertEqual(mgr.store.segments("cam"), [])
            self.assertEqual(mgr.un_giro_di_specchio(), 0,
                             "riscarica quello che la conservazione ha appena cancellato")
            self.assertEqual(len(nodo.scaricati), 1)
            # **La domanda al nodo copre sempre la finestra intera, e adesso va bene così.** Fino al
            # 12/12 sera partiva dal segno «ho tutto fino a qui», per non farsi elencare tre ore ogni
            # minuto. Ma quel segno funziona solo camminando in avanti, e andare a rovescio è il
            # punto (vedi `specchia_una`): i minuti di adesso valgono più di quelli di tre ore fa, e
            # il bordo vecchio è proprio quello che il nodo sta cancellando. Il prezzo del cambio è
            # un *elenco* — qualche chilobyte di JSON al minuto — contro i dodici megabyte di uno
            # spezzone: a proteggere il collegamento ci pensa il non riscaricare, non il non chiedere.
            da_secondo_giro, a_secondo_giro = nodo.chiesti[-1]
            self.assertAlmostEqual(da_secondo_giro, ora[0] - M.SPECCHIO_FINESTRA, delta=1,
                                   msg="la domanda non copre la finestra intera: il vecchio non si recupera più")
            self.assertAlmostEqual(a_secondo_giro, ora[0], delta=1)

    def test_prima_i_minuti_di_adesso_poi_il_vecchio(self):
        """**Il verso conta, e la prima stesura l'aveva al rovescio.**

        Partiva dal bordo vecchio della finestra e camminava in avanti. Sembra ordinato, ed è
        sbagliato due volte: i minuti che valgono sono quelli di adesso (il Raspberry lo rubano ora,
        e chi riguarda parte dall'ultima mezz'ora), e il bordo vecchio è **esattamente quello che il
        nodo sta cancellando** — sulla microSD l'anello tiene 2 GB, cioè tre ore e mezza.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096),
                                              (self.T + 120, self.T + 180, 4096)])
            self.assertEqual(mgr.un_giro_di_specchio(), 3)
            self.assertEqual(nodo.scaricati,
                             [name_at(self.T + 120), name_at(self.T + 60), name_at(self.T)],
                             "copia dal più vecchio: su un collegamento lento i minuti di adesso non arrivano mai")

    def test_un_minuto_cancellato_dal_nodo_non_ferma_gli_altri(self):
        """**Il difetto visto sull'impianto di Marco il 12/12 alle 21:44**, cinque giri di fila:

            Spezzone 20261212-174405.mp4 del nodo non copiato: Nodo Porta: 404 spezzone sconosciuto
            Specchio: 1 spezzoni copiati dai nodi

        Il nodo aveva **172** spezzoni e il Mac ne ha copiati **due**. Un solo 404 — un minuto che
        l'anello di MediaMTX aveva appena cancellato — fermava il giro intero, perché qui arrivava
        come un'eccezione e basta, indistinguibile da un collegamento caduto. Un file sparito e un
        timeout non sono lo stesso guasto: il primo dice «quel minuto non c'è, gli altri sì».
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096),
                                              (self.T + 120, self.T + 180, 4096)])
            nodo.svaniti.add(name_at(self.T + 120))        # il più recente: così il giro muore subito
            self.assertEqual(mgr.un_giro_di_specchio(), 2, "un minuto cancellato ferma anche gli altri")
            self.assertEqual([s.start for s in mgr.store.segments("cam")], [self.T, self.T + 60])
            # E non lo si richiede mai più: cancellato è per sempre, e insistere è traffico buttato.
            prima = len(nodo.scaricati)
            self.assertEqual(mgr.un_giro_di_specchio(), 0)
            self.assertEqual(len(nodo.scaricati), prima, "richiede di nuovo un minuto che non esiste più")

    def test_un_collegamento_caduto_ferma_il_giro(self):
        """L'altra metà della distinzione, e senza di lei la prima non vale niente.

        Su un collegamento che annaspa insistere peggiora le cose: lì il giro si molla e si riprova
        al minuto dopo. Se trattassimo *tutti* gli errori come un minuto svanito, un nodo mezzo
        irraggiungibile si prenderebbe centosettanta tentativi di fila.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096),
                                              (self.T + 120, self.T + 180, 4096)])
            nodo.guasti.add(name_at(self.T + 120))
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "insiste su un collegamento caduto")
            self.assertEqual(nodo.scaricati, [], "ha provato anche gli altri mentre il nodo annaspava")
            nodo.guasti.clear()                             # il collegamento torna
            self.assertEqual(mgr.un_giro_di_specchio(), 3, "dopo un guasto non riprova più")

    def test_un_giro_non_dura_per_sempre(self):
        """Su un collegamento lento la finestra intera sono ore, e un elenco vecchio di ore mente.

        Senza un limite di tempo il giro continuerebbe a chiedere file che nel frattempo l'anello ha
        cancellato, e le altre camere starebbero in fila dietro a questa.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096),
                                              (self.T + 120, self.T + 180, 4096)])
            nodo.prima_del_download = lambda _stop: ora.__setitem__(0, ora[0] + M.SPECCHIO_GIRO_MAX)
            self.assertEqual(mgr.un_giro_di_specchio(), 1, "un giro si porta via tutto il tempo che vuole")
            self.assertEqual(nodo.scaricati, [name_at(self.T + 120)])

    def test_quello_che_e_gia_sul_disco_non_si_riscarica(self):
        """Un riavvio di Mirto non deve rimettere in rete tre ore di video che sono già qui."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            cartella = mgr.store.cam_dir("cam", "Porta")
            cartella.mkdir(parents=True, exist_ok=True)
            (cartella / name_at(self.T)).write_bytes(b"x" * 4096)
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "conta come copiato quello che c'era già")
            self.assertEqual(nodo.scaricati, [], "riscarica uno spezzone che è già sul disco")

    def test_la_memoria_dei_nomi_non_cresce_per_sempre(self):
        """Si pota alla finestra: fuori da lì quel nome non lo chiederemo più comunque."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            self.assertEqual(mgr.un_giro_di_specchio(), 1)
            self.assertIn(name_at(self.T), mgr._specchio_fatti["cam"])
            ora[0] = self.T + 60 + M.SPECCHIO_FINESTRA + 60      # quel minuto è uscito dalla finestra
            mgr.un_giro_di_specchio()
            self.assertEqual(mgr._specchio_fatti["cam"], {}, "la memoria dei nomi cresce senza fine")

    # --- la precedenza alla diretta ---------------------------------------------------------------
    def test_con_la_camera_offline_non_si_copia_niente(self):
        """**Il difetto che il 12/12 alle 22:55 ha fatto sparire la camera di casa di Marco.**

        Appena riaperto Mirto la memoria dei nomi era vuota, lo specchio si è trovato davanti 170
        spezzoni da recuperare e li ha tirati senza una pausa. Quel collegamento porta **un flusso
        solo** — 116 KB/s misurati, 90 ne costa uno — e il flusso se l'è preso la copia:

            22:55:09  Camera Porta: impossibile aprire la camera
            22:55:45  impossibile aprire la camera
            22:56:21  impossibile aprire la camera        (ogni trenta secondi, per cinque minuti)

        Il rimedio non è un acceleratore più piccolo: con un flusso solo disponibile qualunque limite
        lascia uno dei due a secco. È una precedenza, e ce l'ha l'immagine che l'utente sta guardando.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096)], stato="offline")
            with self.assertLogs("mirto.recording.manager", "INFO") as registro:
                self.assertEqual(mgr.un_giro_di_specchio(), 0, "copia mentre la camera non si vede")
            self.assertEqual(nodo.scaricati, [])
            self.assertEqual(nodo.chiesti, [], "chiede al nodo l'elenco anche se poi non copierebbe")
            self.assertTrue(any("in pausa" in r for r in registro.output), "cede il passo in silenzio")

    def test_se_la_camera_cade_mentre_copio_mollo_il_giro(self):
        """E la riprova non è al giro dopo: si sta fermi un po', o si ricomincia a litigare."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096),
                                              (self.T + 120, self.T + 180, 4096)])
            sorgente = mgr.cameras.sources["cam"]

            # Il primo spezzone passa; subito dopo la diretta non ce la fa più e la camera cade.
            def cade_dopo_il_primo(_stop):
                if nodo.scaricati:
                    sorgente.status = "offline"
            nodo.prima_del_download = cade_dopo_il_primo

            self.assertEqual(mgr.un_giro_di_specchio(), 1, "continua a copiare con la camera caduta")
            self.assertEqual(len(nodo.scaricati), 1, "ha tirato altri file mentre la camera era giù")
            # E adesso riposa: un giro subito dopo non deve ripartire, anche se la camera è tornata.
            sorgente.status = "online"
            nodo.prima_del_download = None
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "riprova subito, e ricomincia il litigio")
            ora[0] += M.SPECCHIO_RIPOSO + 1
            self.assertEqual(mgr.un_giro_di_specchio(), 2, "dopo il riposo non riprende più")

    def test_se_la_camera_e_gia_giu_non_si_bussa_nemmeno(self):
        """La camera cade **fra** un file e l'altro: il giro finisce senza aprire un'altra richiesta.

        Senza questo controllo lo specchio partirebbe lo stesso con lo spezzone dopo e si fermerebbe
        solo al primo blocco, cioe' dopo aver aperto una connessione e chiesto il file — lavoro
        buttato proprio sul collegamento che sta gia' annaspando. Si vede solo contando le
        **richieste partite**, non i file arrivati: i due numeri sono diversi, ed e' quello il punto.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096),
                                              (self.T + 120, self.T + 180, 4096)])
            sorgente = mgr.cameras.sources["cam"]
            nodo.dopo_il_download = lambda _n: setattr(sorgente, "status", "offline")
            self.assertEqual(mgr.un_giro_di_specchio(), 1)
            self.assertEqual(nodo.chiamate, [name_at(self.T + 120)],
                             "ha bussato per un altro spezzone con la camera gia' giu'")

    def test_i_minuti_che_abbiamo_gia_non_si_riscaricano(self):
        """**Lo specchio riempie i buchi, non raddoppia il pieno.**

        Il 13/12/2026, sul collegamento di Marco, il registratore dal vivo cadeva e ripartiva una
        dozzina di volte al giorno: sul disco c'erano minuti interi e minuti mancanti, alternati.
        Senza questo controllo lo specchio riporta dal nodo **anche** i minuti che ci sono gia', e in
        *Rivedi* finiscono due video della stessa ora con due nomi diversi.

        Lo spezzone locale piu' recente non conta, e va bene cosi': finche' non ne nasce un altro
        dopo di lui non si sa dove finisca, e tirare a indovinare qui vorrebbe dire dichiarare
        coperto un minuto che magari e' lungo otto secondi. Al massimo si ricopia un minuto.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096),
                                              (self.T + 120, self.T + 180, 4096)])
            cartella = mgr.store.cam_dir("cam", "Porta")
            cartella.mkdir(parents=True, exist_ok=True)
            # Due minuti di fila registrati da questo computer: il primo dei due è chiuso dal
            # secondo. I nomi **non** coincidono con quelli del nodo, ed è il caso vero: il Mac
            # numera gli spezzoni col proprio orologio, e un minuto che comincia cinque secondi dopo
            # è lo stesso minuto di casa ma un altro nome. (Con lo stesso nome risponderebbe un
            # altro controllo, quello del file già sul disco, e questa prova non proverebbe niente:
            # me l'ha fatto notare il guastatore.)
            self._spezzone_locale(cartella, self.T + 65, 4096)
            self._spezzone_locale(cartella, self.T + 125, 4096)
            self.assertEqual(mgr.un_giro_di_specchio(), 1, "riscarica un minuto che è già qui")
            self.assertEqual(nodo.scaricati, [name_at(self.T)])
            self.assertNotIn(name_at(self.T + 60), nodo.chiamate,
                             "ha chiesto al nodo un minuto che il Mac aveva già registrato")

    def test_uno_straccio_da_centotrenta_kilobyte_non_e_un_minuto(self):
        """**«Ce l'abbiamo» vuol dire averlo intero.**

        Mentre il registratore del Mac annaspava, al posto di minuti da 5,4 MB nascevano file da
        137 KB. Contarli come «questo minuto c'è» lascerebbe un buco vero coperto da un file che non
        mostra niente — ed è il modo migliore di credere di avere un archivio e non averlo.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 100000),
                                              (self.T + 60, self.T + 120, 100000),
                                              (self.T + 120, self.T + 180, 100000)])
            cartella = mgr.store.cam_dir("cam", "Porta")
            cartella.mkdir(parents=True, exist_ok=True)
            self._spezzone_locale(cartella, self.T + 65, 2500)     # uno straccio
            self._spezzone_locale(cartella, self.T + 125, 2500)
            # Tre su tre: nessuno degli stracci vale come «questo minuto c'è». Il confronto con la
            # prova qui sopra è il punto — là, con un file intero al posto dello straccio, erano due.
            self.assertEqual(mgr.un_giro_di_specchio(), 3,
                             "ha creduto che uno straccio fosse il minuto che manca")
            self.assertIn(name_at(self.T + 60), nodo.scaricati)

    # --- quando il collegamento non ce la fa ------------------------------------------------------
    def test_a_ogni_spezzone_si_da_un_tempo_e_dipende_da_quanto_pesa(self):
        """**Senza una scadenza uno scaricamento non finisce mai di provarci.**

        La notte fra il 12 e il 13/12/2026, sul collegamento di Marco, quattro spezzoni da 5,4 MB
        sono rimasti attaccati al filo cinquanta minuti l'uno — si vede nel registro del nodo, che
        li ha chiusi lui per timeout dall'altra parte. In quelle ore la camera di casa non si vedeva:
        110 cadute. Il tempo non e' fisso ma viene da quanto pesa il file: sotto i 30 KB/s la copia
        non recupera comunque, e tiene occupato il filo che serve alla diretta.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            grosso = 30 * 1024 * 1024
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, grosso)])
            mgr.un_giro_di_specchio()
            self.assertEqual(len(nodo.scadenze), 2)
            # Il file grosso ha piu' tempo del piccolo, e il piccolo non scende sotto il minuto.
            self.assertAlmostEqual(nodo.scadenze[0], grosso / 1024 / M.SPECCHIO_MIN_KBS, delta=1,
                                   msg="allo spezzone grosso non si da' il tempo che gli serve")
            self.assertEqual(nodo.scadenze[1], M.SPECCHIO_SCADENZA_MINIMA,
                             "a uno spezzone piccolo si da' meno di un minuto")

    def test_un_collegamento_che_non_regge_si_ammette_invece_di_insistere(self):
        """**Otto ore a bussare copiando zero**, e intanto la camera che cade: e' quello che e'
        successo quella notte. Dopo tre giri di fila a mani vuote per lentezza non e' una giornata
        storta, e' la banda: ci si ferma a lungo e **lo si dice**, invece di riprovare in silenzio.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            nodo.lenti.add(name_at(self.T))
            for giro in range(1, M.SPECCHIO_RESE_PRIMA_DI_FERMARSI):
                self.assertEqual(mgr.un_giro_di_specchio(), 0)
                self.assertLess(mgr._specchio_riposo["cam"], ora[0] + M.SPECCHIO_RIPOSO_LUNGO,
                                f"al giro {giro} si arrende gia'")
                ora[0] += M.SPECCHIO_RIPOSO + 1
            with self.assertLogs("mirto.recording.manager", "WARNING") as registro:
                self.assertEqual(mgr.un_giro_di_specchio(), 0)
            self.assertGreaterEqual(mgr._specchio_riposo["cam"], ora[0] + M.SPECCHIO_RIPOSO_LUNGO - 1,
                                    "continua a bussare su un collegamento che non ce la fa")
            self.assertTrue(any("non regge" in r for r in registro.output),
                            "si arrende senza dirlo: nel registro non resta niente da capire")

    def test_uno_spezzone_che_arriva_azzera_il_conto(self):
        """Due lenti e uno buono non sono tre lenti: il conto serve a riconoscere una banda che non
        c'e', non a tenere il muso a un collegamento che ogni tanto fa il suo dovere."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096),
                                              (self.T + 60, self.T + 120, 4096)])
            nodo.lenti.add(name_at(self.T + 60))      # il piu' recente non arriva
            self.assertEqual(mgr.un_giro_di_specchio(), 0)
            self.assertEqual(mgr._specchio_a_vuoto["cam"], 1)
            nodo.lenti.clear()
            ora[0] += M.SPECCHIO_RIPOSO + 1
            self.assertEqual(mgr.un_giro_di_specchio(), 2)
            self.assertEqual(mgr._specchio_a_vuoto["cam"], 0, "il conto non si azzera mai piu'")

    def test_uno_spezzone_si_molla_anche_a_meta(self):
        """**Non si aspetta la fine dei 5 MB.** Lo ``stop`` che si passa allo scaricamento viene
        consultato ogni 256 KB: se la camera cade a metà file, il collegamento torna libero in un
        attimo invece che fra un minuto. E nell'archivio non entra niente di troncato, perché il
        pezzo scaricato resta nel temporaneo.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            sorgente = mgr.cameras.sources["cam"]
            visto = {}

            def cade_a_meta(stop):
                sorgente.status = "offline"
                visto["stop_acceso"] = stop.is_set()   # lo scaricamento lo consulta e si ferma
            nodo.prima_del_download = cade_a_meta
            self.assertEqual(mgr.un_giro_di_specchio(), 0)
            self.assertTrue(visto.get("stop_acceso"),
                            "lo stop passato allo scaricamento non si accende quando la camera cade")
            self.assertEqual(mgr.store.segments("cam"), [], "un file troncato è finito nell'archivio")
            self.assertGreater(mgr._specchio_riposo.get("cam", 0), ora[0], "non si riposa: ritenterà subito")

    def test_una_camera_senza_stato_non_blocca_la_copia(self):
        """Stato sconosciuto non vuol dire «offline»: non si decide sul nulla, e si copia."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)], stato="")
            self.assertEqual(mgr.un_giro_di_specchio(), 1)

    def test_lo_spezzone_che_il_nodo_sta_ancora_scrivendo_si_lascia_stare(self):
        """Un file troncato nell'archivio resterebbe troncato per sempre: nessuno lo riscarica."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 90]            # l'ultimo spezzone è finito 30 s fa: il nodo lo sta chiudendo
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "copia uno spezzone ancora aperto")
            self.assertEqual(mgr.store.segments("cam"), [])
            ora[0] = self.T + 200          # adesso è chiuso da un pezzo
            self.assertEqual(mgr.un_giro_di_specchio(), 1)

    def test_un_nodo_spento_non_sporca_niente_e_si_riprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            nodo.esplode = True
            # **Un nodo spento e una condizione normale, non un errore.** Falsificando si scopre che
            # togliere il controllo su «il nodo non risponde» lascia tutto verde — l'isolamento fra
            # camere c'e gia, per via del `try` per camera. Il valore di quella riga e questo: non
            # scrivere un traceback nel registro **ogni minuto** per un nodo staccato. E la lezione
            # dei 171 MB del 12/12: un registro pieno di rumore nasconde i guasti veri.
            with self.assertNoLogs("mirto.recording.manager", level="ERROR"):
                self.assertEqual(mgr.un_giro_di_specchio(), 0)
            self.assertEqual(list(mgr.store.cam_dir("cam").glob("*.mp4")), [],
                             "un nodo che non risponde lascia file nell'archivio")
            nodo.esplode = False
            self.assertEqual(mgr.un_giro_di_specchio(), 1, "non riprova quando il nodo torna")

    def test_un_nodo_spento_non_ferma_lo_specchio_degli_altri(self):
        """Un nodo spento e una **condizione normale**, non un errore.

        Scoperto falsificando: togliendo il controllo su «il nodo non risponde», `sorted(None)`
        solleva, l'eccezione viene catturata un livello piu su e la prova vedeva comunque zero — cioe
        il codice sembrava difeso e non lo era. Il valore vero di quella riga e questo: con due nodi,
        uno spento non deve portarsi dietro l'altro. In una casa con tre nodi, un nodo staccato
        altrimenti spegnerebbe la seconda copia di tutti.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, _sources = make_manager(tmp, lambda: ora[0], mode="continuous")
            _sources["morto"] = N(info=N(name="Garage"))
            _sources["vivo"] = N(info=N(name="Porta"))
            morto = NodoFinto([(self.T, self.T + 60, 4096)], nome="Garage")
            morto.esplode = True
            vivo = NodoFinto([(self.T, self.T + 60, 4096)], nome="Porta")
            mgr.node_client_for = lambda cid: {"morto": morto, "vivo": vivo}.get(cid)
            self.assertEqual(mgr.un_giro_di_specchio(), 1,
                             "il nodo spento si e portato dietro quello sano")
            self.assertEqual(vivo.scaricati, [name_at(self.T)])
            self.assertEqual(mgr.store.segments("morto"), [])

    def test_solo_le_camere_dei_nodi_e_solo_se_registra_tutto(self):
        """In «solo le clip degli eventi» l'utente ha chiesto di non tenere un archivio continuo qui.

        Riempirglielo sarebbe una sorpresa, non una funzione: lì il nodo registra comunque e Rivedi
        scarica a richiesta, come prima.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)], mode="events")
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "copia anche in modalità eventi")
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            mgr.node_client_for = lambda cid: None     # camera locale, non di un nodo
            self.assertEqual(mgr.un_giro_di_specchio(), 0)
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)], mode="off")
            self.assertEqual(mgr.un_giro_di_specchio(), 0)

    def test_a_registrazione_spenta_non_si_copia_niente(self):
        """Un interruttore che non spegne non e un interruttore.

        Senza questo, spegnere la registrazione fermerebbe i registratori e lascerebbe lo specchio a
        riempire il disco: il contrario di quello che l'utente ha chiesto premendolo.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            mgr.config.d["recording.enabled"] = False
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "copia a registrazione spenta")
            mgr.config.d["recording.enabled"] = True
            mgr.paused_disk = True
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "copia con la registrazione sospesa per spazio")
            mgr.paused_disk = False
            self.assertEqual(mgr.un_giro_di_specchio(), 1)

    def test_col_disco_quasi_pieno_lo_specchio_si_ferma(self):
        """Altrimenti la copia nuova fa cancellare a `cleanup()` le registrazioni che c'erano già."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            mgr.last_usage = {"used": 1, "free": M.SPECCHIO_MIN_LIBERO - 1, "total": 10}
            self.assertEqual(mgr.un_giro_di_specchio(), 0, "riempie il disco invece di fermarsi")
            mgr.last_usage = {"used": 1, "free": M.SPECCHIO_MIN_LIBERO + 1, "total": 10}
            self.assertEqual(mgr.un_giro_di_specchio(), 1)

    def test_non_si_chiede_piu_indietro_dell_anello_del_nodo(self):
        """Tre ore: oltre, la microSD del nodo non ce li ha più e chiedere è solo traffico."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 10 * 3600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            mgr.un_giro_di_specchio()
            da, a = nodo.chiesti[0]
            self.assertAlmostEqual(da, ora[0] - M.SPECCHIO_FINESTRA, delta=1)
            self.assertEqual(len(nodo.scaricati), 0, "ha scaricato uno spezzone di dieci ore fa")

    def test_uno_scaricamento_lento_non_tace_gli_avvisi_di_salute(self):
        """**Il filo separato, e il motivo per cui non è un dettaglio di stile.**

        Nel ciclo del gestore vivono `sync`, `_check_alerts` e `_watchdog`, cioè gli avvisi di salute
        sistemati il 12/12 — quelli che per otto ore Mirto si era tenuti per sé. Uno scaricamento su
        un collegamento stretto può durare minuti: se lo specchio girasse lì, Mirto **tacerebbe i
        guasti mentre copia**, cioè un rimedio che diventa il guasto.

        Qui lo scaricamento si blocca e si pretende che il battito continui: `cleanup()` gira ogni
        minuto e aggiorna `last_cleanup`, quindi è la prova che il ciclo non è appeso.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self.banco(tmp, ora, [(self.T, self.T + 60, 4096)])
            appeso, partito = threading.Event(), threading.Event()
            nodo.prima_del_download = lambda stop: (partito.set(), appeso.wait(10))
            self.enterContext(mock.patch.object(M, "CameraRecorder", FakeRecorder))
            mgr.start()
            try:
                self.assertTrue(partito.wait(5), "lo specchio non è mai partito")
                fine = time.monotonic() + 5
                while mgr.last_cleanup == 0.0 and time.monotonic() < fine:
                    time.sleep(0.05)
                self.assertNotEqual(mgr.last_cleanup, 0.0,
                                    "il battito è appeso dietro uno scaricamento: con un collegamento "
                                    "lento Mirto tacerebbe i propri guasti mentre copia")
            finally:
                appeso.set()
                mgr.stop(timeout=2)


class QuandoLArchivioPassaAlNodoIlMacSmetteDiTirareTest(unittest.TestCase):
    """La decisione collegata al gestore: chi tiene l'archivio decide **chi tira il flusso**.

    Il 13/12/2026 il registratore dal vivo di «Porta» cadeva e ripartiva una dozzina di volte al
    giorno — `Operation timed out`, cinque tentativi, resa, quindici minuti, daccapo — e intanto il
    nodo registrava sulla chiavetta senza un errore. Tenere aperto quel flusso non produceva un
    archivio: produceva stracci da centocinquanta kilobyte e un semaforo che lampeggiava.
    """

    T = 1800000000.0

    def banco(self, tmp, ora, **cfg):
        mgr, sources = make_manager(tmp, lambda: ora[0], **{"mode": "continuous", **cfg})
        # `latest` serve al registratore vero, che qui parte davvero: senza, il suo filo muore con
        # un AttributeError che non fa cadere la prova ma sporca l'uscita — e un rumore che si
        # impara a ignorare e' il posto dove il giorno dopo si nasconde un guasto.
        sources["cam"] = N(info=N(name="Porta"), status="online", latest=lambda: (None, 0.0, 0))
        nodo = NodoFinto([(self.T, self.T + 60, 4096)])
        mgr.node_client_for = lambda cid: nodo if cid == "cam" else None
        mgr._nodo_registra["cam"] = True
        self.addCleanup(lambda: mgr._stop_all(list(mgr.recorders.values())))
        return mgr, nodo

    def test_con_larchivio_al_nodo_non_si_avvia_il_registratore(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 10_000]
            mgr, _nodo = self.banco(tmp, ora)
            mgr.sync()
            self.assertIn("cam", mgr.recorders, "non registra nemmeno prima di arrendersi")
            # Due rese in un'ora: da qui l'archivio è del nodo.
            mgr._archivio["cam"]["rese"] = [ora[0] - 900, ora[0] - 300]
            mgr.sync()
            self.assertNotIn("cam", mgr.recorders,
                             "continua a tirare il flusso dal vivo dopo che l'archivio è passato al nodo")
            self.assertEqual(mgr.chi_tiene_l_archivio("cam").chi, "nodo")

    def test_le_rese_sopravvivono_al_registratore_che_le_ha_prodotte(self):
        """**La memoria deve sopravvivere a chi l'ha prodotta.** Il registratore sparisce proprio
        quando l'archivio passa al nodo: se le rese stessero lì, la decisione si azzererebbe nel
        momento esatto in cui serve, e il giro dopo ricomincerebbe a tirare il flusso."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 10_000]
            mgr, _nodo = self.banco(tmp, ora)
            mgr.sync()
            mgr.recorders["cam"].rese.extend([ora[0] - 900, ora[0] - 300])
            mgr.sync()                                   # l'archivio passa al nodo, il registratore sparisce
            self.assertNotIn("cam", mgr.recorders)
            self.assertEqual(mgr._archivio["cam"]["rese"], [ora[0] - 900, ora[0] - 300])
            mgr.sync()                                   # e al giro dopo non ci ripensa
            self.assertNotIn("cam", mgr.recorders, "ha dimenticato le rese e ha ricominciato a tirare")

    def test_la_scelta_dellutente_passa_dalle_impostazioni(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 10_000]
            mgr, _nodo = self.banco(tmp, ora)
            self.assertEqual(mgr.scelta_archivio("cam"), "auto", "di serie deve decidere Mirto")
            mgr.config.d["recording.archivio"] = {"": "nodo"}
            self.assertEqual(mgr.scelta_archivio("cam"), "nodo")
            mgr.sync()
            self.assertNotIn("cam", mgr.recorders, "«sempre il nodo» non viene rispettato")

    def test_lo_stato_dice_chi_tiene_larchivio(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 10_000]
            mgr, _nodo = self.banco(tmp, ora)
            mgr.sync()
            self.assertEqual(mgr.status().get("archivio"), [],
                             "elenca una camera che sta registrando qui: la riga direbbe due volte la stessa")
            mgr.config.d["recording.archivio"] = {"": "nodo"}
            mgr.sync()
            voci = mgr.status().get("archivio")
            self.assertEqual([v["id"] for v in voci], ["cam"])
            self.assertEqual(voci[0]["name"], "Porta")
            self.assertIs(voci[0]["nodo_registra"], True)


class ChiTieneLArchivioDiUnaCameraDiNodoTest(unittest.TestCase):
    """**La decisione si prova su un tavolo**, senza un nodo, senza una rete, senza aspettare sei ore.

    Il 12/12/2026, dalle 20:30 alle 21:30, la registrazione dal vivo della camera «Porta» sul Mac di
    Marco si è arresa quattro volte, e dove dovevano esserci minuti interi c'erano stracci da 137 KB.
    Nella stessa ora il nodo registrava bene da sé: 172 spezzoni, tutti interi. Due archivi della
    stessa cosa, uno a pezzi e uno sano — e nessuno che scegliesse.

    Qui dentro non c'è nessuna misura: a chi decide i fatti vengono *detti*. È la ragione per cui
    queste prove esistono: una decisione che guarda da sé l'orologio, la rete e il disco si può solo
    osservare sul campo, e sul campo un ramo su sei non lo vedi mai.
    """

    def fatti(self, **kw):
        base = {"adesso": 10_000.0, "chi_ora": C.MAC, "da_quando": 0.0}
        return C.Fatti(**{**base, **kw})

    # --- la scelta dell'utente viene prima di tutto ---------------------------------------------
    def test_la_scelta_dell_utente_non_si_discute(self):
        """Un automatismo che sbaglia non deve lasciare l'utente a mani vuote: le due vie di fuga.

        Marco ha scelto l'automatico, il 12/12 sera. *Sempre il nodo* e *sempre il Mac* esistono
        perché la misura su cui si regge l'automatico — il registratore che si arrende — può a sua
        volta sbagliare, e quando sbaglia bisogna poter dire «no, fai così» senza aspettare sei ore.
        """
        d = C.chi_deve_registrare(self.fatti(scelta="nodo", rese=(), nodo_registra=False))
        self.assertEqual(d.chi, C.NODO, "la scelta «sempre il nodo» cede a un nodo che dice di non registrare")
        d = C.chi_deve_registrare(self.fatti(scelta="mac", chi_ora=C.NODO,
                                             rese=(9_000.0, 9_500.0), nodo_registra=True))
        self.assertEqual(d.chi, C.MAC, "la scelta «sempre il Mac» cede alle rese del registratore")

    def test_una_scelta_che_non_cambia_niente_non_si_scrive_nel_registro(self):
        """``perche`` vuoto vuol dire «niente da raccontare»: se no è una riga al minuto per sempre."""
        d = C.chi_deve_registrare(self.fatti(scelta="mac", chi_ora=C.MAC))
        self.assertEqual((d.chi, d.perche, d.cambia), (C.MAC, "", False))
        d = C.chi_deve_registrare(self.fatti(scelta="mac", chi_ora=C.NODO))
        self.assertTrue(d.cambia, "il passaggio non lascia traccia nel registro")

    # --- da questo computer al nodo -------------------------------------------------------------
    def test_una_resa_sola_non_basta(self):
        """Una resa isolata capita anche a un collegamento sano: cinque tentativi li consuma un
        riavvio del nodo. Ci vogliono due rese in un'ora, cioè dieci tentativi falliti."""
        d = C.chi_deve_registrare(self.fatti(rese=(9_000.0,), nodo_registra=True))
        self.assertEqual((d.chi, d.cambia), (C.MAC, False))

    def test_due_rese_in_un_ora_e_il_nodo_registra_davvero(self):
        d = C.chi_deve_registrare(self.fatti(rese=(9_000.0, 9_900.0), nodo_registra=True, ritardo_ms=312))
        self.assertEqual(d.chi, C.NODO)
        self.assertIn("2 volte", d.perche)
        self.assertIn("312 ms", d.perche, "il ritardo del router non si racconta: era la spiegazione da leggere")

    def test_due_rese_vecchie_di_ieri_non_contano(self):
        """La finestra è un'ora. Senza, due rese a mesi di distanza accenderebbero la funzione."""
        d = C.chi_deve_registrare(self.fatti(rese=(100.0, 200.0), nodo_registra=True))
        self.assertEqual((d.chi, d.cambia), (C.MAC, False))

    def test_non_si_consegna_l_archivio_a_un_nodo_che_non_registra(self):
        """**Il caso che fa perdere i video per davvero**, e si vede solo scrivendolo.

        Un nodo con la chiavetta piena, o la registrazione spenta, si prenderebbe il compito proprio
        nel momento in cui questo computer rinuncia: due archivi creduti, nessuno vero. Si continua
        a registrare male — che è pur qualcosa — e il motivo si legge.
        """
        for dice in (False, None):
            with self.subTest(nodo_registra=dice):
                d = C.chi_deve_registrare(self.fatti(rese=(9_000.0, 9_900.0), nodo_registra=dice))
                self.assertEqual(d.chi, C.MAC)
                self.assertIn("non dice di registrare", d.perche)

    # --- dal nodo a questo computer -------------------------------------------------------------
    def test_se_il_nodo_smette_di_registrare_si_torna_subito(self):
        """Qui tornare indietro non costa niente: non c'è nulla da perdere, e niente da aspettare."""
        d = C.chi_deve_registrare(self.fatti(chi_ora=C.NODO, nodo_registra=False, da_quando=9_000.0))
        self.assertEqual(d.chi, C.MAC)
        self.assertIn("ha smesso", d.perche)

    def test_un_nodo_che_non_risponde_non_fa_cambiare_idea(self):
        """Non si cambia su quello che non si sa. E un nodo irraggiungibile non lo registrerebbe
        nemmeno questo computer: è la stessa rete.

        **La prima stesura di questa prova non provava niente**, e si è visto solo guastando il
        codice: metteva `da_quando` a mille secondi fa, cioè in un momento in cui la prova dal vivo
        non toccava comunque. Togliendo la riga che guarda il silenzio del nodo, restava verde. Il
        caso che conta è l'altro: sono passate le sei ore **e** il nodo non risponde — e lì una prova
        dal vivo contro un nodo che non c'è è traffico buttato su un collegamento che già annaspa.
        """
        d = C.chi_deve_registrare(self.fatti(chi_ora=C.NODO, nodo_registra=None,
                                             da_quando=10_000.0 - C.PROVA_OGNI - 60))
        self.assertEqual((d.chi, d.prova, d.cambia), (C.NODO, False, False),
                         "prova a registrare dal vivo da un nodo che non risponde")

    def test_dopo_sei_ore_si_riprova_dal_vivo(self):
        d = C.chi_deve_registrare(self.fatti(chi_ora=C.NODO, nodo_registra=True,
                                             da_quando=10_000.0 - C.PROVA_OGNI))
        self.assertEqual((d.chi, d.prova), (C.NODO, True))
        self.assertIn("riprovo", d.perche)
        # Un minuto prima, no: se no si riprova a ogni giro e la prova non è più una prova.
        d = C.chi_deve_registrare(self.fatti(chi_ora=C.NODO, nodo_registra=True,
                                             da_quando=10_000.0 - C.PROVA_OGNI + 60))
        self.assertEqual((d.chi, d.prova, d.cambia), (C.NODO, False, False))

    def test_la_prova_che_non_tiene_finisce_subito(self):
        """**Un solo riavvio la boccia.** Mezza registrazione non è una registrazione: è esattamente
        quello che il Mac stava facendo quella sera, e sembrava che funzionasse."""
        d = C.chi_deve_registrare(self.fatti(chi_ora=C.NODO, nodo_registra=True, da_quando=1.0,
                                             prova_da=9_990.0, riavvii_nella_prova=1))
        self.assertEqual((d.chi, d.prova), (C.NODO, False))
        self.assertIn("non ha tenuto", d.perche)

    def test_la_prova_si_vince_solo_con_mezz_ora_intera(self):
        d = C.chi_deve_registrare(self.fatti(chi_ora=C.NODO, nodo_registra=True, da_quando=1.0,
                                             prova_da=10_000.0 - C.PROVA_DURA + 60))
        self.assertEqual((d.chi, d.prova, d.cambia), (C.NODO, True, False), "torna al Mac prima del tempo")
        d = C.chi_deve_registrare(self.fatti(chi_ora=C.NODO, nodo_registra=True, da_quando=1.0,
                                             prova_da=10_000.0 - C.PROVA_DURA))
        self.assertEqual(d.chi, C.MAC)
        self.assertIn("ha tenuto", d.perche)

    def test_accendere_costa_poco_e_spegnere_costa_caro(self):
        """L'asimmetria, detta in numeri: è questa l'isteresi, e non una soglia di millisecondi.

        Lo stesso collegamento, lo stesso giorno, ha misurato 2964 ms alle 16:12 e 2 ms alle 17:59.
        Un interruttore appeso a quel numero cambierebbe la fonte dell'archivio a ogni sbalzo.
        """
        self.assertLess(C.FINESTRA_RESE, C.PROVA_OGNI,
                        "si riprova dal vivo più spesso di quanto serva ad accorgersi che non va")
        self.assertGreaterEqual(C.PROVA_DURA, 10 * 60, "una prova troppo corta promuove un collegamento rotto")

    def test_in_parole_dice_chi_registra_adesso(self):
        f = self.fatti(chi_ora=C.NODO, nodo_registra=True, da_quando=9_000.0)
        self.assertEqual(C.in_parole(f, C.Decisione(C.NODO)), "Registra il nodo, questo computer copia")
        self.assertEqual(C.in_parole(f, C.Decisione(C.MAC)), "Registra questo computer")
        self.assertIn("prova dal vivo in corso", C.in_parole(f, C.Decisione(C.NODO, prova=True)))
        scelta = self.fatti(scelta="nodo", chi_ora=C.NODO)
        self.assertIn("scelta tua", C.in_parole(scelta, C.Decisione(C.NODO)))


@unittest.skipUnless(FF.ok and FF.encoder, "ffmpeg non disponibile")
class LaClipSiPortaDietroLAudioTest(unittest.TestCase):
    """Un evento «Sirena o allarme» senza il suono è un evento che non si può verificare.

    Il registratore prende l'audio quando il nodo lo pubblica (``-map 0:a:0?``) e lo scrive negli
    spezzoni. Fino al 13/12 il ritaglio della clip lo buttava via (``-map 0:v:0``): la traccia non
    arrivava **dentro il file**, e nessuna impostazione del lettore avrebbe potuto farla sentire.

    Qui gli spezzoni l'audio ce l'hanno davvero e la clip si legge col vero ffmpeg: è l'unico modo
    di distinguere «la clip ha l'audio» da «la clip è grande abbastanza».
    """

    DURATA = 4.0

    def spezzone(self, percorso: Path, con_audio: bool) -> None:
        cmd = [FF.path, "-v", "error", "-y",
               "-f", "lavfi", "-i", f"color=c=gray:s=320x240:r=10:d={self.DURATA:.0f}"]
        if con_audio:
            cmd += ["-f", "lavfi", "-i", f"sine=f=440:d={self.DURATA:.0f}", "-c:a", "aac", "-shortest"]
        cmd += ["-c:v", FF.encoder, "-pix_fmt", "yuv420p", "-g", "10",
                "-movflags", "+frag_keyframe+empty_moov+default_base_moof", str(percorso)]
        subprocess.run(cmd, check=True, capture_output=True)

    def spezzoni(self, cartella: Path, inizio: float, audio: list) -> list:
        from mirto.recording.store import Segment

        segs = []
        for i, con_audio in enumerate(audio):
            p = cartella / f"{int(inizio) + i * int(self.DURATA)}-s{i}.mp4"
            self.spezzone(p, con_audio)
            segs.append(Segment(path=p, start=inizio + i * self.DURATA,
                                end=inizio + (i + 1) * self.DURATA, size=p.stat().st_size))
        return segs

    def tracce(self, video: Path) -> str:
        """I flussi che il file contiene davvero, letti con ffmpeg (ffprobe può non esserci)."""
        res = subprocess.run([FF.path, "-hide_banner", "-i", str(video)], capture_output=True)
        return res.stderr.decode("utf-8", "replace")

    def test_the_clip_carries_the_audio_of_the_segments(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            inizio = 1_760_000_000.0
            segs = self.spezzoni(cartella, inizio, [True, True])
            out = cartella / "clip.mp4"
            err = M.ffmpeg_concat_clip(FF.path, segs, inizio + 1.0, inizio + 6.0, out, cartella / ".tmp")
            self.assertEqual(err, "")
            tracce = self.tracce(out)
            self.assertIn("Video:", tracce, "nemmeno il video: la clip non è una clip")
            self.assertIn("Audio:", tracce,
                          f"la clip non contiene l'audio che gli spezzoni avevano:\n{tracce}")

    def test_a_silent_recording_still_makes_a_clip(self):
        """La stragrande maggioranza degli spezzoni è muta: chiedere l'audio non deve rompere nulla."""
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            inizio = 1_760_000_000.0
            segs = self.spezzoni(cartella, inizio, [False, False])
            out = cartella / "clip.mp4"
            err = M.ffmpeg_concat_clip(FF.path, segs, inizio + 1.0, inizio + 6.0, out, cartella / ".tmp")
            self.assertEqual(err, "")
            self.assertGreater(out.stat().st_size, M.MIN_READABLE_BYTES)
            self.assertNotIn("Audio:", self.tracce(out), "audio uscito dal nulla")

    def test_if_asking_for_the_audio_breaks_the_cut_the_video_is_cut_anyway(self):
        """Il giorno in cui si accende un microfono, gli spezzoni di prima e di dopo non combaciano.

        Il concat pretende che tutti i file in fila abbiano gli stessi flussi: una clip a cavallo di
        quel momento può fallire. Prima usciva muta; senza il ripiego non uscirebbe affatto, e una
        clip muta vale più di una clip che non c'è. Qui il primo tentativo lo si fa fallire di
        proposito, perché «capiterà da sé» non è una prova.
        """
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            inizio = 1_760_000_000.0
            segs = self.spezzoni(cartella, inizio, [False, False])
            out = cartella / "clip.mp4"
            vera = M.subprocess.run
            chiamate = []

            def spia(cmd, *a, **k):
                chiamate.append(list(cmd))
                if "0:a:0?" in cmd:
                    return subprocess.CompletedProcess(cmd, 1, b"", b"Stream map 0:a:0 matches no streams\n")
                return vera(cmd, *a, **k)

            M.subprocess.run = spia
            try:
                err = M.ffmpeg_concat_clip(FF.path, segs, inizio + 1.0, inizio + 6.0, out, cartella / ".tmp")
            finally:
                M.subprocess.run = vera
            self.assertEqual(err, "", "il ripiego al solo video non è scattato: nessuna clip")
            self.assertTrue(out.exists())
            self.assertEqual(len(chiamate), 2, f"tentativi fatti: {len(chiamate)}")
            self.assertIn("0:a:0?", chiamate[0], "il primo tentativo deve chiedere l'audio")
            self.assertNotIn("0:a:0?", chiamate[1], "il secondo tentativo deve essere senza audio")

    def test_when_both_attempts_fail_the_error_is_the_one_about_the_video(self):
        """Se fallisce anche senza audio, l'audio non c'entrava: si riporta l'errore vero."""
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp)
            inizio = 1_760_000_000.0
            segs = self.spezzoni(cartella, inizio, [False, False])
            out = cartella / "clip.mp4"
            vera = M.subprocess.run

            def spia(cmd, *a, **k):
                motivo = b"non trovo l-audio\n" if "0:a:0?" in cmd else b"lo spezzone e- illeggibile\n"
                return subprocess.CompletedProcess(cmd, 1, b"", motivo)

            M.subprocess.run = spia
            try:
                err = M.ffmpeg_concat_clip(FF.path, segs, inizio + 1.0, inizio + 6.0, out, cartella / ".tmp")
            finally:
                M.subprocess.run = vera
            self.assertEqual(err, "lo spezzone e- illeggibile")
            self.assertFalse(out.exists())


class LAudioDelNodoArrivaFinoAChiGuardaTest(unittest.TestCase):
    """Il motivo per cui le registrazioni sono mute deve uscire dal nodo e arrivare in *Sistema*.

    Il 13/12/2026 è rimasto sette ore nel registro del nodo. Qui si prova il pezzo di mezzo: Mirto
    chiede l'elenco degli spezzoni, il nodo allega il proprio stato, e quello che ne esce finisce
    nella riga dell'archivio.
    """

    T = 1_760_000_000.0

    def banco(self, tmp, ora, stato):
        mgr, sources = make_manager(tmp, lambda: ora[0], mode="continuous")
        sources["cam"] = N(info=N(name="Porta"), status="online")
        nodo = NodoFinto([(self.T, self.T + 60, 1000)])
        nodo.stato = stato
        mgr.node_client_for = lambda cid: nodo if cid == "cam" else None
        mgr._archivio["cam"] = {"chi": C.NODO, "prova_da": None}
        return mgr

    def voce(self, mgr):
        righe = mgr._archivio_in_stato()
        self.assertEqual(len(righe), 1)
        return righe[0]

    def test_laudio_che_ce_arriva_fino_in_fondo(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr = self.banco(tmp, ora, {"registra": True, "audio_chiesto": True,
                                        "col_microfono": True, "audio_errore": ""})
            mgr.node_segments("cam", self.T, self.T + 600)
            self.assertEqual(self.voce(mgr)["audio"], {"c_e": True, "perche": ""})

    def test_il_motivo_arriva_tale_e_quale(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr = self.banco(tmp, ora, {"registra": True, "audio_chiesto": True,
                                        "col_microfono": False,
                                        "audio_errore": "password per pubblicare non leggibile"})
            mgr.node_segments("cam", self.T, self.T + 600)
            self.assertEqual(self.voce(mgr)["audio"],
                             {"c_e": False, "perche": "password per pubblicare non leggibile"})

    def test_un_nodo_che_laudio_non_lha_chiesto_non_dice_niente(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr = self.banco(tmp, ora, {"registra": True, "audio_chiesto": False})
            mgr.node_segments("cam", self.T, self.T + 600)
            self.assertIsNone(self.voce(mgr)["audio"])

    def test_un_nodo_di_versione_vecchia_non_diventa_un_allarme(self):
        """Nessuno dei due campi: non si sa, e non sapere non è un guasto da mostrare."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr = self.banco(tmp, ora, {"registra": True})
            mgr.node_segments("cam", self.T, self.T + 600)
            self.assertIsNone(self.voce(mgr)["audio"])

    def test_un_nodo_che_tace_cancella_quello_che_si_sapeva(self):
        """Lo stato di mezz'ora fa non è lo stato di adesso: meglio «non so» di una verità scaduta."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr = self.banco(tmp, ora, {"registra": True, "audio_chiesto": True,
                                        "col_microfono": True, "audio_errore": ""})
            mgr.node_segments("cam", self.T, self.T + 600)
            self.assertIsNotNone(self.voce(mgr)["audio"])
            mgr.node_client_for("cam").esplode = True
            mgr.node_segments("cam", self.T, self.T + 600)
            self.assertIsNone(self.voce(mgr)["audio"])


class UnaCameraCheLaClipLaSaDareTest(unittest.TestCase):
    """«Questa camera una clip degli ultimi trenta secondi la può dare adesso?»

    Marco, 15/12: *«se chiedo video mi dice che non è connessa, invece foto funziona, ma video
    qualche giorno fa funzionava»*. Aveva due camere: una che registrava da giorni e la camera del
    Mac, con la registrazione accesa ma ferma dal 12 dicembre. Serviva una domanda che le
    distinguesse, e «l'interruttore è acceso» non la distingue.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 1_800_000_000.0
        self.patch = mock.patch.object(M, "CameraRecorder", FakeRecorder)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def clock(self):
        return self.now

    def _mgr(self, **cfg):
        mgr, sources = make_manager(self.tmp.name, self.clock, mode="continuous", **cfg)
        sources["viva"] = N(info=N(id="viva", name="Porta", kind="net", url=None))
        sources["ferma"] = N(info=N(id="ferma", name="Mac", kind="local", url=None))
        # la camera viva ha appena scritto; quella ferma ha smesso tre giorni fa
        touch(mgr.store.cam_dir("viva", "Porta"), self.now - 60)
        touch(mgr.store.cam_dir("ferma", "Mac"), self.now - 3 * 86400)
        return mgr

    def test_chi_registra_adesso_dice_si_e_chi_ha_smesso_dice_no(self):
        mgr = self._mgr()
        self.assertTrue(mgr.puo_dare_una_clip("viva", 30))
        self.assertFalse(mgr.puo_dare_una_clip("ferma", 30),
                         "una camera ferma da tre giorni ha detto di saper dare una clip di adesso")

    def test_linterruttore_acceso_non_basta(self):
        """Il cuore della faccenda: tutte e due hanno la registrazione accesa."""
        mgr = self._mgr()
        self.assertEqual(mgr.mode_for("viva"), "continuous")
        self.assertEqual(mgr.mode_for("ferma"), "continuous")
        self.assertNotEqual(mgr.puo_dare_una_clip("viva", 30), mgr.puo_dare_una_clip("ferma", 30),
                            "con l'interruttore acceso su tutte e due, le camere sono diventate indistinguibili")

    def test_con_la_registrazione_spenta_dice_no(self):
        mgr = self._mgr(cameras={"viva": "off"})
        self.assertFalse(mgr.puo_dare_una_clip("viva", 30))

    def test_con_la_protezione_disinserita_una_camera_armed_only_dice_no(self):
        mgr = self._mgr(armed_only={"viva": True})
        mgr.config.d["actions.armed"] = False
        self.assertFalse(mgr.puo_dare_una_clip("viva", 30))
        mgr.config.d["actions.armed"] = True
        self.assertTrue(mgr.puo_dare_una_clip("viva", 30))

    def test_una_camera_ferma_da_giorni_non_viene_rifiutata_ma_datata(self):
        """Non si rifiuta più: si manda quello che c'è, dicendo di quando è.

        Marco, 18/12: la sua camera è registrata dal nodo e **copiata** sul Mac, e una copia arriva
        sempre con qualche minuto di ritardo. «/clip 30» chiedeva gli ultimi trenta secondi -- che
        in una copia non ci sono mai -- e rispondeva «non sta registrando in questo momento»: vero e
        inutile, perché la camera registrava benissimo un metro più in là. Chi chiede un video da
        fuori casa vuole vedere, non avere ragione.
        """
        mgr = self._mgr()
        _path, _err, ritardo = mgr.clip_adesso("ferma", 30)
        self.assertGreater(ritardo, 2 * 86400,
                           "non ha detto che quello che manda è di giorni fa")

    def test_gli_errori_non_dicono_piu_questa_camera(self):
        """Il nome lo mette chi chiama, che lo sa: «questa camera» non diceva quale."""
        mgr = self._mgr(cameras={"viva": "off"})
        _path, err, _r = mgr.clip_adesso("viva", 30)
        self.assertNotIn("Questa camera", err)
        self.assertIn("spenta", err)

class LoSpecchioGuardaIndietroQuantoIlNodoConservaTest(unittest.TestCase):
    """Il 14/12/2026 il portatile ha dormito la notte e al risveglio mancavano otto ore.

    Marco: *«ma non dovrebbe recuperare i filmati che gli mancano?»*. Doveva, e non poteva: lo
    specchio chiedeva al nodo solo le **ultime tre ore** — una costante tagliata sulla misura
    dell'anello della microSD, 2 GB, tre ore e mezza. Due giorni prima quella microSD era stata
    sostituita da una chiavetta da 32 GB e il nodo aveva cominciato a tenere **29 ore**: da lì i due
    numeri non erano più d'accordo, e nessuno dei due stava scritto accanto all'altro.

    Adesso la finestra la detta il nodo, con `dal`, che è lo stesso dato con cui il pannello scrive
    «29 h di video».
    """

    T = 1_760_000_000.0

    def banco(self, tmp, ora, spezzoni, dal=None, **cfg):
        mgr, sources = make_manager(tmp, lambda: ora[0], **{"mode": "continuous", **cfg})
        sources["cam"] = N(info=N(name="Porta"), status="online")
        nodo = NodoFinto(spezzoni)
        if dal is not None:
            nodo.stato = {"registra": True, "dal": dal}
        mgr.node_client_for = lambda cid: nodo if cid == "cam" else None
        return mgr, nodo

    def test_senza_notizie_dal_nodo_resta_la_finestra_di_prima(self):
        """Al primo giro non si sa: non sapere non è una scusa per chiedere tutto."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            mgr, nodo = self.banco(tmp, ora, [])
            mgr.specchia_una("cam")
            t0, _t1 = nodo.chiesti[-1]
            self.assertAlmostEqual(ora[0] - t0, M.SPECCHIO_FINESTRA, delta=1)

    def test_se_il_nodo_tiene_ventinove_ore_le_si_chiedono_tutte(self):
        """Il caso vero: la notte sta fuori dalle tre ore, e dentro le ventinove del nodo."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            dal = ora[0] - 29 * 3600
            mgr, nodo = self.banco(tmp, ora, [], dal=dal)
            mgr.specchia_una("cam")          # primo giro: impara `dal`
            mgr.specchia_una("cam")          # secondo giro: lo usa
            t0, _t1 = nodo.chiesti[-1]
            self.assertAlmostEqual(t0, dal, delta=1,
                                   msg="la notte resta fuori dalla finestra e non verrà mai chiesta")

    def test_non_si_scarica_piu_di_quanto_si_conserva(self):
        """Scaricare un video per cancellarlo al giro dopo è lavoro sprecato su un collegamento povero."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 10_000_000]
            mgr, nodo = self.banco(tmp, ora, [], dal=ora[0] - 30 * 86400, retention_days=2)
            mgr.specchia_una("cam")
            mgr.specchia_una("cam")
            t0, _t1 = nodo.chiesti[-1]
            self.assertAlmostEqual(ora[0] - t0, 2 * 86400, delta=1)

    def test_un_nodo_che_tace_non_rimpicciolisce_la_finestra(self):
        """Un nodo muto per un giro non ha buttato via la notte: `dal` resta quello che si sapeva."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            dal = ora[0] - 20 * 3600
            mgr, nodo = self.banco(tmp, ora, [], dal=dal)
            mgr.specchia_una("cam")
            nodo.esplode = True
            mgr.specchia_una("cam")
            nodo.esplode = False
            mgr.specchia_una("cam")
            t0, _t1 = nodo.chiesti[-1]
            self.assertAlmostEqual(t0, dal, delta=1)

    def test_la_notte_fuori_dalle_tre_ore_arriva_davvero(self):
        """Non basta chiederla: la prova guarda i file sul disco, non la finestra."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            notte = ora[0] - 8 * 3600
            spezzoni = [(notte + i * 60, notte + (i + 1) * 60, 4096) for i in range(3)]
            mgr, nodo = self.banco(tmp, ora, spezzoni, dal=ora[0] - 29 * 3600)
            mgr.specchia_una("cam")          # impara `dal` (e con la finestra vecchia non prende niente)
            mgr.specchia_una("cam")
            nomi = sorted(s.path.name for s in mgr.store.segments("cam"))
            self.assertEqual(len(nomi), 3, f"la notte non è arrivata: {nomi}")


class PrimaOPoiArrivaTuttoEIlRecentePerPrimoTest(unittest.TestCase):
    """Il requisito, con le parole di Marco (14/12/2026):

        *«deve funzionare in modo che prima o poi riesca a recuperare tutto dando priorità al
        recente, ma il passato va comunque portato sul Mac»*

    Sono due pretese, e si rompono in modi diversi: la priorità si rompe copiando in ordine
    sbagliato, il «prima o poi» si rompe se un giro ricomincia da capo invece di continuare da dove
    era arrivato. Qui il collegamento è lento di proposito — ogni spezzone consuma tempo del giro,
    quindi un giro ne porta a casa solo una manciata e ne servono parecchi.
    """

    T = 1_760_000_000.0
    QUANTI = 24                    # quattro ore di spezzoni da dieci minuti

    def banco(self, tmp, ora):
        mgr, sources = make_manager(tmp, lambda: ora[0], mode="continuous")
        sources["cam"] = N(info=N(name="Porta"), status="online")
        inizio = ora[0] - self.QUANTI * 600
        spezzoni = [(inizio + i * 600, inizio + (i + 1) * 600, 4096) for i in range(self.QUANTI)]
        nodo = NodoFinto(spezzoni)
        nodo.stato = {"registra": True, "dal": inizio}
        # Il collegamento lento: ogni file mangia un pezzo del tempo del giro, come dal vivo.
        nodo.dopo_il_download = lambda _n: ora.__setitem__(0, ora[0] + M.SPECCHIO_GIRO_MAX / 5 + 1)
        mgr.node_client_for = lambda cid: nodo if cid == "cam" else None
        return mgr, nodo

    @staticmethod
    def _dato_come_nato(mgr):
        """Ai file copiati si dà la data che avrebbero avuto nascendo.

        Senza, prendono l'ora vera di oggi mentre la linea del tempo della prova sta nel 2025: lo
        store calcola la fine di uno spezzone **senza mai superarne la data di modifica**, quindi
        l'ultimo file copiato risultava lungo mesi e copriva da solo tutto quello che veniva dopo.
        La prova diceva «uno non arriva mai» e il programma non c'entrava niente.
        """
        import os
        from mirto.recording import store as S

        for f in mgr.store.cam_dir("cam").glob("*.mp4"):
            quando = S.parse_start(f.name)
            if quando:
                os.utime(f, (quando + 600, quando + 600))

    def test_il_recente_arriva_per_primo(self):
        """Un giro solo, e si guarda **cosa ha lasciato indietro**: tutto più vecchio di quello che ha preso.

        La prima stesura di questa prova passava anche copiando dal più vecchio, e il motivo vale
        più della prova: al primo giro la finestra è ancora quella corta di tre ore, quindi gli
        spezzoni offerti erano già solo i recenti e l'ordine dentro quel mucchio non si vedeva.
        Confrontava due cose che si assomigliavano. Qui il nodo ha già detto da quando conserva,
        così il mucchio è intero e l'ordine conta davvero.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            mgr, nodo = self.banco(tmp, ora)
            mgr._nodo_dal["cam"] = nodo.spezzoni[0][0]     # il nodo ha già detto da quando conserva
            mgr.specchia_una("cam")
            presi = {s.path.name for s in mgr.store.segments("cam")}
            self.assertTrue(presi, "il primo giro non ha portato niente")
            tutti = sorted(a for a, _b, _n in nodo.spezzoni)
            presi_ord = [a for a in tutti if name_at(a) in presi]
            self.assertLess(len(presi_ord), len(tutti) - 1,
                            "li ha presi tutti: il banco non è abbastanza lento per provare l'ordine")
            # **Quello che ha preso è la coda dell'elenco**, meno l'ultimo che il nodo sta ancora
            # scrivendo. Dirlo così — invece di confrontare un minimo con un massimo — prende anche
            # il caso in cui ne salta uno in mezzo.
            self.assertEqual(presi_ord, tutti[-(len(presi_ord) + 1):-1],
                             "non ha preso la coda: la diretta e chi riguarda vogliono il recente")

    def test_prima_o_poi_arriva_anche_il_passato(self):
        """Il «prima o poi»: giri ripetuti devono **continuare**, non ricominciare."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            mgr, nodo = self.banco(tmp, ora)
            for _ in range(40):
                mgr._specchio_riposo.pop("cam", None)       # il riposo fra un giro e l'altro lo salta la prova
                mgr.specchia_una("cam")
                self._dato_come_nato(mgr)
                if len(mgr.store.segments("cam")) >= self.QUANTI:
                    break
            self.assertEqual(len(mgr.store.segments("cam")), self.QUANTI,
                             "il passato non è mai arrivato: lo specchio non avanza all'indietro")

    # **Qui mancava una prova, e non ho saputo scriverla.** Il controllo «il file c'è già sul disco
    # e pesa quanto deve, quindi niente rete» non sono riuscito a metterlo in una condizione in cui
    # sia **lui** a decidere: spegnendolo — da solo, e anche insieme a quello della copertura e alla
    # memoria dei nomi — il file non viene richiesto lo stesso. Una riga che nessuna mutazione
    # raggiunge è una riga che non si sa se serve (cap. 31). Non l'ho tolta dal programma: è una
    # rete su una strada che corre su un collegamento che cade, e toglierla a fine giornata su un
    # sospetto sarebbe peggio del dubbio. Sta scritta qui perché la prossima volta si parta da qui.

    def test_un_file_potato_qui_non_si_riscarica(self):
        """Seconda garanzia, e il mestiere vero della memoria dei nomi.

        `cleanup()` pota le registrazioni oltre la conservazione. Quel file **non è più sul disco**,
        quindi il controllo di prima non può nulla: senza la memoria dei nomi lo specchio lo
        riscaricherebbe a ogni giro, per sempre, e il giro dopo `cleanup()` lo ributterebbe via.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            mgr, nodo = self.banco(tmp, ora)
            mgr._nodo_dal["cam"] = nodo.spezzoni[0][0]
            mgr.specchia_una("cam")
            self._dato_come_nato(mgr)
            copiati = sorted(mgr.store.cam_dir("cam").glob("*.mp4"))
            self.assertTrue(copiati, "il primo giro non ha portato niente")
            potato = copiati[0]
            potato.unlink()                     # come fa `cleanup()`
            prima = len(nodo.scaricati)
            mgr._specchio_riposo.pop("cam", None)
            mgr.specchia_una("cam")
            self.assertNotIn(potato.name, nodo.scaricati[prima:],
                             "ha riscaricato un file che qui era stato potato: lo rifarà per sempre")

    def test_non_riscarica_quello_che_ha_gia(self):
        """Un file che è già sul disco, intero, non si richiede alla rete.

        La prima stesura diceva che a garantirlo fosse la memoria dei nomi: **non è vero**, e l'ha
        detto una mutazione: azzerando quella memoria a ogni giro, nessun file viene riscaricato lo
        stesso. A tenere il conto è il controllo sul disco — c'è e pesa quanto deve — e la memoria
        dei nomi serve ad altro: a non richiedere in eterno quello che `cleanup()` ha potato qui o
        che sul nodo non c'è più. Due garanzie diverse, e questa prova guarda quella giusta.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            mgr, nodo = self.banco(tmp, ora)
            for _ in range(40):
                mgr._specchio_riposo.pop("cam", None)
                mgr.specchia_una("cam")
                self._dato_come_nato(mgr)
                if len(mgr.store.segments("cam")) >= self.QUANTI:
                    break
            self.assertEqual(len(nodo.scaricati), self.QUANTI,
                             f"ha scaricato {len(nodo.scaricati)} file per {self.QUANTI} spezzoni")


class UnoSpezzoneScaricatoPortaLaDataDelMinutoCheContieneTest(unittest.TestCase):
    """Marco, 14/12/2026, guardando l'archivio dopo una notte di buchi:

        14:00  14:03  14:06  14:10  14:13  14:16  14:19  14:22  14:25  14:28 …

    **Uno spezzone ogni tre minuti, regolare come un metronomo**, e lì fermo. Non era il
    collegamento: era la data dei file.

    Lo store calcola la durata di uno spezzone dalla distanza dal successivo, e la tiene onesta non
    andando mai oltre la data di modifica del file. Su un file appena scaricato quella data è
    *adesso*, quindi la difesa non scattava: un minuto seguito dal prossimo tre minuti dopo
    risultava lungo tre minuti, e lo specchio saltava i due in mezzo **per sempre**, convinto di
    averli già.

    Lo stesso sbaglio si vedeva anche in *Rivedi*, dove i tratti scaricati erano disegnati più
    lunghi del vero — e nessuno dei due sintomi faceva pensare all'altro.

    Il 13/12 avevo messo un tetto nello specchio («uno spezzone non copre più di un minuto») e poi
    l'avevo tolto perché nessuna mutazione lo faceva vedere a una prova. Era indifendibile davvero:
    curava il sintomo in un posto solo, mentre la data sbagliata stava a monte e sporcava anche la
    barra del tempo.
    """

    T = 1_760_000_000.0

    def banco(self, tmp, ora, spezzoni):
        mgr, sources = make_manager(tmp, lambda: ora[0], mode="continuous")
        sources["cam"] = N(info=N(name="Porta"), status="online")
        nodo = NodoFinto(spezzoni)
        nodo.stato = {"registra": True, "dal": spezzoni[0][0]}
        mgr.node_client_for = lambda cid: nodo if cid == "cam" else None
        return mgr, nodo

    def test_il_file_scaricato_ha_la_data_della_sua_fine(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            quando = ora[0] - 3600
            mgr, _nodo = self.banco(tmp, ora, [(quando, quando + 60, 4096)])
            remoti = mgr.node_segments("cam", quando - 60, ora[0])
            f = mgr.fetch("cam", remoti[0])
            self.assertAlmostEqual(f.stat().st_mtime, quando + 60, delta=1,
                                   msg="il file porta l'ora in cui è stato copiato, non quella del video")

    def test_i_minuti_in_mezzo_non_si_perdono(self):
        """Il caso del 14/12, per intero: si copia uno spezzone ogni tre e poi si offrono quelli in mezzo.

        Gli spezzoni radi li porta a casa **lo specchio**, non la prova: è il loro essere scaricati
        che faceva il danno, e una prova che se li scrive da sé con la data giusta non vedrebbe
        niente — è il motivo per cui il 13/12 non riuscivo a costruire questo caso.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            base = ora[0] - 3600
            radi = [(base + i * 180, base + i * 180 + 60, 4096) for i in range(6)]
            mgr, nodo = self.banco(tmp, ora, radi)
            mgr.specchia_una("cam")
            self.assertEqual(len(mgr.store.segments("cam")), len(radi), "il primo giro non ha copiato tutto")
            # Adesso il nodo offre anche i minuti in mezzo, che prima non aveva.
            mezzo = [(a + 60, a + 120, 4096) for a, _b, _n in radi] + [(a + 120, a + 180, 4096) for a, _b, _n in radi]
            nodo.spezzoni = radi + mezzo
            mgr._specchio_fatti["cam"].clear()      # come dopo un riavvio di Mirto
            mgr._specchio_riposo.pop("cam", None)
            mgr.specchia_una("cam")
            self.assertEqual(len(mgr.store.segments("cam")), len(radi) + len(mezzo),
                             "i minuti in mezzo sono stati saltati: lo specchio crede di averli già")

    def test_quello_che_si_ha_davvero_non_si_riscarica(self):
        """Archivio fitto e già scaricato: il giro dopo non deve toccare la rete."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 100_000]
            base = ora[0] - 3600
            fitti = [(base + i * 60, base + (i + 1) * 60, 4096) for i in range(10)]
            mgr, nodo = self.banco(tmp, ora, fitti)
            mgr.specchia_una("cam")
            quanti = len(nodo.scaricati)
            mgr._specchio_fatti["cam"].clear()
            mgr._specchio_riposo.pop("cam", None)
            mgr.specchia_una("cam")
            self.assertEqual(len(nodo.scaricati), quanti,
                             f"ha riscaricato roba che aveva: {nodo.scaricati[quanti:]}")


class ILVideoDiAdessoSiChiedeAlNodoTest(unittest.TestCase):
    """Una copia è sempre indietro: per mandare «adesso» bisogna chiederlo a chi registra.

    Marco, 18/12: *«video ed audio quando ero fuori casa non hanno mai funzionato»*. Il video non
    c'entrava con l'essere fuori casa. La sua camera la registra il nodo e il Mac la **copia**, e
    la copia arriva con minuti di ritardo: la sera del 18 era indietro di dieci. `/clip 30` chiedeva
    gli ultimi trenta secondi, che in una copia non ci sono mai, e rispondeva «non sta registrando
    in questo momento» -- vero e inutile, mentre la camera registrava benissimo un metro più in là.
    """

    T = 1_760_000_000.0

    def _banco(self, tmp, ora, locali, sul_nodo):
        """Copia locale indietro di qualche minuto, nodo che ha anche i minuti recenti."""
        mgr, sources = make_manager(tmp, lambda: ora[0], mode="continuous")
        sources["cam"] = N(info=N(id="cam", name="Porta"), status="online")
        d = mgr.store.cam_dir("cam", "Porta")
        for inizio, durata in locali:
            seg = touch(d, inizio, 900_000)
            os.utime(seg, (inizio + durata, inizio + durata))
        # (inizio, durata) come per i locali: due liste vicine che si leggono in due modi
        # diverse sono un errore che aspetta solo di succedere -- ed e' successo subito
        nodo = NodoFinto([(a, a + d, 900_000) for a, d in sul_nodo])
        mgr.node_client_for = lambda cid: nodo if cid == "cam" else None
        mgr._archivio["cam"] = {"chi": C.NODO, "prova_da": None}
        return mgr, nodo

    def test_se_la_copia_e_indietro_si_chiede_al_nodo(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            # il Mac ha fino a T+300: cinque minuti indietro
            mgr, nodo = self._banco(tmp, ora, [(self.T + 240, 60)],
                                    [(self.T + 540, 60), (self.T + 480, 60)])
            mgr.clip_adesso("cam", 30)
            self.assertTrue(nodo.scaricati, "non ha chiesto al nodo i minuti che gli mancavano")

    def test_si_chiede_prima_il_minuto_piu_recente(self):
        """Chi aspetta un video vuole l'ultimo minuto, non il primo di una fila.

        La finestra chiesta è di cinque minuti apposta: **tutti e due** gli spezzoni del nodo ci
        cadono dentro. Con una finestra di trenta secondi solo uno sarebbe stato nell'elenco, e
        l'ordine non avrebbe avuto niente da decidere: la prova sarebbe rimasta verde anche
        rovesciandolo, e l'ha dimostrato `provoca.py`.
        """
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self._banco(tmp, ora, [(self.T + 240, 60)],
                                    [(self.T + 360, 60), (self.T + 540, 60)])
            mgr.clip_adesso("cam", 300)
            self.assertEqual(len(nodo.scaricati), 2, "non ha preso tutti e due i minuti che mancavano")
            self.assertEqual(nodo.scaricati[0], name_at(self.T + 540),
                             "ha cominciato dal minuto più vecchio")

    def test_se_la_copia_e_gia_aggiornata_il_nodo_non_si_disturba(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self._banco(tmp, ora, [(self.T + 540, 60)], [(self.T + 540, 60)])
            mgr.clip_adesso("cam", 30)
            # si guarda `chiesti` e non `scaricati`: `fetch` non riscarica un file che c'è già, quindi
            # `scaricati` resta vuoto anche se il nodo viene interrogato -- e una prova che guarda
            # `scaricati` resta verde pure togliendo il controllo sul ritardo. Lo ha fatto.
            self.assertEqual(nodo.chiesti, [],
                             "ha interrogato il nodo pur avendo già tutto: una chiamata di rete per niente")

    def test_un_nodo_che_non_risponde_non_fa_fallire_la_clip(self):
        """Il nodo è un di più: se tace, si manda quello che c'è."""
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self._banco(tmp, ora, [(self.T + 240, 60)], [(self.T + 540, 60)])
            nodo.esplode = True
            _path, err, ritardo = mgr.clip_adesso("cam", 30)
            self.assertNotIn("non sta registrando", err,
                             "ha rifiutato invece di mandare quello che aveva")
            self.assertGreater(ritardo, 200, "non ha detto che quello che manda è vecchio")

    def test_dice_di_quando_e_quello_che_manda(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self._banco(tmp, ora, [(self.T + 240, 60)], [])
            _path, _err, ritardo = mgr.clip_adesso("cam", 30)
            # la copia finisce a T+300, adesso è T+600: cinque minuti
            self.assertAlmostEqual(ritardo, 300, delta=5)

    def test_quando_tutto_e_aggiornato_il_ritardo_e_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            ora = [self.T + 600]
            mgr, nodo = self._banco(tmp, ora, [(self.T + 540, 60)], [])
            _path, _err, ritardo = mgr.clip_adesso("cam", 30)
            self.assertLess(ritardo, 1.0, "ha detto che è vecchio un video che finisce adesso")


class ChiRegistraAncheAMirtoChiusoTest(unittest.TestCase):
    """Chiudendo Mirto, quali camere continuano a registrare?

    Marco, 19/12: *«alla chiusura di Mirto viene riportato il messaggio "le camere restano spente
    finché non riapri" che è sbagliato, in quanto è solo relativo alle notifiche: i video saranno
    salvati sul nodo se è stato attivato, come nel mio caso»*. La bugia era proprio verso chi ha
    fatto la cosa più importante -- mettere un nodo che registra per conto suo.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch = mock.patch.object(M, "CameraRecorder", FakeRecorder)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.mgr, self.sources = make_manager(self.tmp.name, lambda: 1_800_000_000.0, mode="continuous")
        self.sources["porta"] = N(info=N(id="porta", name="Porta"))
        self.sources["cucina"] = N(info=N(id="cucina", name="Cucina"))

    def _nodi(self, **registra):
        """Cosa ha sentito dire lo specchio: per ogni camera, se il NODO sta registrando."""
        self.mgr._nodo_registra = dict(registra)      # noqa: SLF001

    def test_la_camera_del_nodo_continua(self):
        self._nodi(porta=True)
        self.assertEqual(self.mgr.registrano_anche_senza_mirto(), ["Porta"])

    def test_quella_che_registra_solo_il_mac_no(self):
        self._nodi()
        self.assertEqual(self.mgr.registrano_anche_senza_mirto(), [],
                         "ha promesso che continua a registrare una camera che registra il Mac")

    def test_il_nodo_registra_anche_mentre_l_archivio_lo_tiene_il_mac(self):
        """Marco, 19/12 pomeriggio, guardando il suo schermo: *«se sta registrando il nodo è
        sbagliato»*. La prima versione chiedeva `chi_tiene_l_archivio`, che in quel momento diceva
        «il Mac» -- mentre il registratore del Mac era fermo da giorni e il nodo scriveva uno
        spezzone al minuto. Un nodo acceso registra SEMPRE, anche quando l'archivio non è suo:
        chiudere Mirto non lo ferma, e il messaggio non deve dire il contrario."""
        self._nodi(porta=True)
        self.mgr.chi_tiene_l_archivio = lambda cam_id, adesso=None: N(chi=C.MAC)
        self.assertEqual(self.mgr.registrano_anche_senza_mirto(), ["Porta"],
                         "l'archivio è del Mac, ma il nodo sta registrando: la Porta continua")

    def test_un_nodo_che_non_lo_ha_detto_non_promette_niente(self):
        """`None` è «non si sa», e non vale come sì: è una promessa su cui qualcuno conta andando
        via di casa."""
        self._nodi(porta=None)
        self.assertEqual(self.mgr.registrano_anche_senza_mirto(), [],
                         "ha promesso su un silenzio del nodo")

    def test_si_dicono_per_nome_non_per_identificativo(self):
        """Il messaggio lo legge una persona: «Porta», non «net:ingresso-2»."""
        self._nodi(porta=True, cucina=True)
        self.assertEqual(sorted(self.mgr.registrano_anche_senza_mirto()), ["Cucina", "Porta"])

    def test_una_camera_spenta_non_si_conta(self):
        self.mgr.config.d["recording.cameras"] = {"porta": "off"}
        self._nodi(porta=True)
        self.assertEqual(self.mgr.registrano_anche_senza_mirto(), [],
                         "ha contato una camera con la registrazione spenta")

    def test_se_la_domanda_esplode_non_esplode_la_chiusura(self):
        """Questo serve a chiudere una finestra: se si rompe, si chiude lo stesso."""
        class Esplode(dict):
            def get(self, *_a, **_k):
                raise RuntimeError("il nodo non risponde")

        self.mgr._nodo_registra = Esplode()           # noqa: SLF001
        self.assertEqual(self.mgr.registrano_anche_senza_mirto(), [])
