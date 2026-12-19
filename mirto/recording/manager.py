# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Registrazione di tutte le camere: avvio e arresto dei registratori, clip degli eventi, spazio su disco.

Modalità per camera (``recording.cameras[<id>]``, oppure ``recording.mode`` di serie):

* ``off``        — nessuna registrazione (solo la foto dell'evento, come prima);
* ``events``     — si registra di continuo in ``<camera>/buffer`` ma si tengono solo pochi minuti: a ogni
                   evento si ritaglia la clip (``pre_seconds`` prima, ``post_seconds`` dopo) accanto alla foto;
* ``continuous`` — si tiene tutto in ``<camera>/`` per ``retention_days`` giorni; le clip degli eventi si fanno
                   comunque, perché servono all'Archivio e a Telegram.

Lo spazio non finisce mai: oltre il limite (``max_gb``, oppure ``max_disk_fraction`` dello spazio disponibile) o
con meno di ``min_free_gb`` liberi si cancellano gli spezzoni più vecchi. Se non c'è più niente da cancellare la
registrazione si sospende e arriva un avviso.
"""

from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..i18n import _
from .ffmpeg import FFmpegInfo, detect, popen_flags
from .recorder import STATE_ERROR, STATE_RECORDING, CameraRecorder
from ..cameras.source import STATUS_ONLINE
from . import chi_registra as C
from .store import RecordingStore, Segment

log = logging.getLogger(__name__)

MODES = ("off", "events", "continuous")
BUFFER_DIR = "buffer"
MIN_READABLE_BYTES = 2048      # uno spezzone appena aperto non ha ancora frammenti leggibili
CLIP_MARGIN_SECONDS = 4        # dopo la fine della clip si aspetta il fotogramma chiave successivo
CLIP_GIVE_UP_SECONDS = 180     # se dopo 3 minuti non c'è niente da ritagliare, si rinuncia
ALERT_AFTER_SECONDS = 120      # registrazione ferma da 2 minuti: avviso
CLIP_MAX_WAIT_SECONDS = 20     # al massimo tanto dopo la fine della clip per avere il frammento che la copre
KEEP_RECENT_SECONDS = 86400    # con il disco pieno per colpa d'altro non si cancellano mai le ultime 24 ore


@dataclass
class RemoteSegment(Segment):
    """Spezzone registrato sul nodo. ``path`` è dove si trova (o si troverà) la copia scaricata sul Mac."""

    name: str = ""
    node: str = ""


NODE_CACHE_BYTES = 2_000_000_000   # copie locali degli spezzoni dei nodi: al massimo 2 GB…
NODE_CACHE_SECONDS = 2 * 86400     # …e non più vecchie di 2 giorni

# --- lo specchio: la copia degli spezzoni del nodo, in sottofondo ------------------------------------
#
# **Una copia di file non è un flusso in diretta, ed è tutta la differenza.** Il 12/12/2026 la
# registrazione del Mac dalla camera di un nodo si rompeva ogni due minuti: a −75 dBm il Mac non stava
# al passo, MediaMTX scollegava il lettore lento, ffmpeg usciva pulito e Mirto ripartiva. La cura
# tentata la mattina — un secondo flusso piccolo dal sensore — ha mandato in ginocchio il codificatore
# hardware del Raspberry (600 errori al minuto) e tolto la camera a tutti.
#
# Marco, quella sera: *«però esiste la sincronizzazione in parallelo che manda gli spezzoni, no?»*.
# Esiste, ed è migliore, perché cercavamo di rendere il video **più piccolo** quando il problema era
# farlo **in tempo reale**:
#
#   latenza di 3 s        un flusso si spezza e riparte da zero · una copia rallenta e riprende
#   un buco di 2 minuti   un flusso perde quel pezzo           · una copia lo recupera dopo
#   il codificatore       un secondo flusso glielo chiede      · una copia non gli chiede niente
#   qualità sul Mac       640×360                              · piena
#
# *Un collegamento non deve essere veloce: deve essere veloce **in media**.*
#
# E la copia non ha bisogno di nessun concetto nuovo: il nodo nomina i suoi spezzoni `%Y%m%d-%H%M%S`
# e `store.NAME_RE` è esattamente quel nome, e `segments_in` li scopre **dai nomi dei file in una
# cartella**. Scritto nella cartella della camera, uno spezzone del nodo *è* uno spezzone locale: lo
# conta `usage()`, lo pota `cleanup()`, lo vede Rivedi, lo usa `export()`.
SPECCHIO_OGNI = 60.0              # un giro al minuto: gli spezzoni del nodo durano 60 s
# Non si chiede più indietro di così: l'anello del nodo tiene ~3 ore sulla microSD (2 GB), e oltre
# quello il nodo non ce li ha più — chiedere sarebbe solo traffico su un collegamento stretto.
SPECCHIO_FINESTRA = 3 * 3600
# Lo spezzone che il nodo sta ancora scrivendo si lascia stare: si copia al giro dopo, chiuso. Un
# file troncato nell'archivio resterebbe troncato per sempre, perché nessuno lo riscarica.
SPECCHIO_CHIUSO_DA = 90.0
# Sotto questo spazio libero lo specchio si ferma: altrimenti riempie il disco e `cleanup()` cancella
# le registrazioni locali per fargli posto, cioè la copia nuova mangia quella che c'era.
SPECCHIO_MIN_LIBERO = 3_000_000_000
# Quanto può durare un giro. Su un collegamento lento la copia di tutta la finestra sono ore: l'elenco
# chiesto al nodo invecchierebbe in mano (e si chiederebbero file cancellati nel frattempo) e le altre
# camere starebbero in fila. Scaduto il tempo si torna con un elenco fresco.
SPECCHIO_GIRO_MAX = 600.0
# Quando lo specchio cede il passo alla diretta, tanto sta fermo prima di riprovare. Senza questo
# riposo ritenterebbe a ogni giro: trenta tentativi al minuto su un collegamento che non ce la fa,
# cioe' il litigio che stiamo cercando di evitare, piu' una riga nel registro ogni due secondi.
# Quanto deve pesare uno spezzone registrato qui, rispetto a quello del nodo, per dire «questo minuto
# ce l'abbiamo gia'» e non riportarlo. Non e' un dettaglio estetico: un minuto che qui pesa un
# quarantesimo non e' lo stesso minuto, e' un buco con sopra un file.
SPECCHIO_ABBASTANZA = 0.7
SPECCHIO_RIPOSO = 120.0
# **Sotto questa velocita' la copia non serve a niente**, e insistere fa solo danno: il nodo produce
# 90 KB/s di video, e un filo che ne porta meno di 30 non recuperera' mai il ritardo — tiene solo
# occupato il collegamento che serve alla diretta. Da qui esce la scadenza di ogni spezzone: quanto
# pesa, diviso questa, con un minuto di grazia per i file piccoli.
SPECCHIO_MIN_KBS = 30.0
SPECCHIO_SCADENZA_MINIMA = 60.0
# L'attesa di una singola lettura, per chi copia in sottofondo. Il valore di serie e' mezzo minuto:
# per lo specchio e' troppo, perche' mezzo minuto di silenzio e' gia' una risposta e nel frattempo
# la diretta sta a secco.
SPECCHIO_ATTESA = 10.0
# Quante volte di fila si puo' tornare a mani vuote prima di ammettere che non e' una giornata
# storta ma un collegamento che non regge. Dopo, si sta fermi a lungo e **lo si dice**: la notte fra
# il 12 e il 13/12 lo specchio ha bussato per otto ore copiando zero, e intanto buttava giu' la
# camera. Arrendersi dichiarandolo vale piu' che riprovare in silenzio.
SPECCHIO_RESE_PRIMA_DI_FERMARSI = 3
SPECCHIO_RIPOSO_LUNGO = 1800.0


def spezzone_troppo_lento(exc: Exception) -> bool:
    """Lo scaricamento e' stato lasciato perche' non arrivava: il collegamento non ce la fa.

    Terzo tipo di guasto, e va distinto dagli altri due per lo stesso motivo per cui il 404 andava
    distinto dal timeout: dice una cosa diversa. Un file svanito dice «quel minuto non c'e'»; un
    collegamento caduto dice «riprova fra poco»; questo dice **«non e' un episodio, e' la banda»** —
    e la risposta giusta non e' riprovare, e' smettere per un pezzo e dirlo.
    """
    return bool((getattr(exc, "dati", None) or {}).get("troppo_lento"))


def spezzone_svanito(exc: Exception) -> bool:
    """Il nodo ha risposto «questo file non ce l'ho» (404/410)?

    **Non è un collegamento che annaspa, ed è tutta la differenza.** Un timeout dice «insistere
    peggiora le cose», un 404 dice «quel minuto l'anello del nodo l'ha cancellato, gli altri ci sono».
    Finché i due arrivavano qui come una eccezione e basta, un solo file svanito fermava la copia di
    tutti gli altri: il 12/12/2026 il nodo aveva 172 spezzoni e il Mac ne ha copiati 2.
    """
    return int((getattr(exc, "dati", None) or {}).get("stato_http") or 0) in (404, 410)


class FinoACheLaCameraVive:
    """Lo ``stop`` da passare a uno scaricamento: si accende anche quando la camera va offline.

    ``download_recording`` lo consulta ogni 256 KB, quindi uno spezzone da 5 MB si molla **a metà** e
    il collegamento torna libero in un attimo invece che fra un minuto. Il pezzo scaricato resta nel
    file temporaneo, che viene buttato: nell'archivio non entra niente di troncato.
    """

    def __init__(self, mgr, cam_id: str):
        self.mgr, self.cam_id = mgr, cam_id
        self.ceduto = False      # ha ceduto il passo alla diretta, non è un guasto del nodo

    def is_set(self) -> bool:
        if self.mgr._stop.is_set():
            return True
        if not self.mgr.camera_in_linea(self.cam_id):
            self.ceduto = True
            return True
        return False


@dataclass
class ClipJob:
    event_id: str
    cam_id: str
    t0: float
    t1: float
    out: Path
    due: float
    give_up: float


def _taglia(ffmpeg: str, lst: Path, offset: float, durata: float, tmp: Path, con_audio: bool) -> str:
    """Un tentativo di ritaglio. "" se il file è venuto fuori, altrimenti l'errore di ffmpeg."""
    mappe = ["-map", "0:v:0"] + (["-map", "0:a:0?"] if con_audio else [])
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{offset:.2f}", "-f", "concat", "-safe", "0",
           "-i", str(lst), "-t", f"{durata:.2f}", *mappe, "-c", "copy",
           "-movflags", "+faststart", str(tmp)]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=120, **popen_flags())
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    if not tmp.exists() or tmp.stat().st_size < MIN_READABLE_BYTES:
        tmp.unlink(missing_ok=True)
        err = res.stderr.decode("utf-8", "replace").strip().splitlines()
        return (err[-1] if err else "clip vuota")[:200]
    return ""


def ffmpeg_concat_clip(ffmpeg: str, segments: list[Segment], t0: float, t1: float, out: Path,
                       workdir: Path) -> str:
    """Ritaglia [t0, t1] dagli spezzoni (senza ricodifica). Restituisce "" se va bene, altrimenti l'errore."""
    segs = [s for s in segments if s.size >= MIN_READABLE_BYTES]
    if not segs:
        return "nessuno spezzone"
    workdir.mkdir(parents=True, exist_ok=True)
    lst = workdir / f"{out.stem}.txt"
    righe = []
    for i, s in enumerate(segs):
        righe.append(f"file '{str(s.path).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n")
        # «duration» dice al concat quanto dura il pezzo invece di farglielo leggere dall'intestazione del
        # file: negli MP4 frammentati che scrive il registratore quella durata può essere 0, e allora il
        # salto a «dieci secondi prima dell'evento» finisce nello spezzone sbagliato. La durata la
        # conosciamo dai nomi dei file, che sono orari: per ogni spezzone è l'inizio del successivo.
        # L'ultimo non si dichiara — nessun inizio dipende da lui, ed è l'unico la cui durata non
        # conosciamo bene, perché può essere ancora in scrittura (Q-05).
        if i + 1 < len(segs) and s.duration > 0:
            righe.append(f"duration {s.duration:.3f}\n")
    lst.write_text("".join(righe), encoding="utf-8")
    offset = max(0.0, t0 - segs[0].start)
    tmp = out.with_suffix(".part.mp4")
    # **L'audio si porta dietro, se c'è.** Fino al 13/12 qui c'era solo `-map 0:v:0`: il registratore
    # prendeva l'audio del nodo (`-map 0:a:0?`), lo scriveva negli spezzoni, e poi il ritaglio della
    # clip lo buttava via. Chi apriva l'evento col doppio clic sentiva silenzio, e non c'era niente
    # da sentire: la traccia non era proprio dentro al file. Il «?» fa la stessa cosa che fa nel
    # registratore — chiedere l'audio senza pretenderlo — perché la maggior parte degli spezzoni non
    # ce l'ha.
    #
    # Il ripiego al solo video non è prudenza generica. Il concat vuole che tutti i file in fila
    # abbiano gli stessi flussi, e il giorno in cui si accende il microfono di un nodo gli spezzoni
    # di prima e quelli di dopo non ce li hanno: un evento a cavallo di quel momento farebbe fallire
    # il taglio. Prima quella clip usciva muta; senza ripiego non uscirebbe affatto, e una clip muta
    # vale più di una clip che non c'è.
    err = _taglia(ffmpeg, lst, offset, max(1.0, t1 - t0), tmp, con_audio=True)
    if err:
        err = _taglia(ffmpeg, lst, offset, max(1.0, t1 - t0), tmp, con_audio=False)
    lst.unlink(missing_ok=True)
    if err:
        return err
    tmp.replace(out)
    return ""


def kill_if_ffmpeg(pid: int) -> bool:
    """Chiude il processo ``pid`` se è (ancora) un ffmpeg. Il controllo del nome evita di colpire un altro
    programma che nel frattempo ha ricevuto lo stesso numero di processo."""
    import os  # noqa: PLC0415
    import signal  # noqa: PLC0415
    import sys  # noqa: PLC0415

    try:
        if sys.platform == "win32":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], capture_output=True,
                                 text=True, timeout=10, **popen_flags()).stdout
            if "ffmpeg" not in out.lower():
                return False
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=10, **popen_flags())
            return True
        out = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True,
                             timeout=10).stdout
        if "ffmpeg" not in out.lower():
            return False
        os.kill(pid, signal.SIGTERM)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


class RecordingManager:
    def __init__(self, config, cameras, data_root: Path, notify: Callable[[str], None] | None = None,
                 clock=time.time, ffmpeg_detect=detect):
        self.config = config
        self.cameras = cameras          # CameraManager (sources: id -> CameraSource)
        self.data_root = Path(data_root)
        self.notify = notify or (lambda text: None)
        self.clock = clock
        self._detect = ffmpeg_detect
        self.ffmpeg: FFmpegInfo | None = None
        self.recorders: dict[str, CameraRecorder] = {}
        self.jobs: list[ClipJob] = []
        self.on_clip: list[Callable[[str, Path], None]] = []
        self.paused_disk = False
        self.last_usage: dict = {}
        self.last_cleanup = 0.0
        self._down_since: dict[str, float] = {}
        self._alerted: set[str] = set()
        self._lock = threading.RLock()
        self._warned_folder = ""
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        # Gli spezzoni che lo specchio ha già sistemato, per camera: nome → fine. Non è una cache
        # della rete, è la memoria che gli impedisce di riprendere in eterno quello che la
        # conservazione ha appena potato, e di richiedere un minuto che sul nodo non c'è più
        # (vedi `specchia_una`). Si pota da sé alla finestra.
        self._specchio_fatti: dict[str, dict[str, float]] = {}
        # Fino a quando lo specchio di quella camera sta fermo, per aver ceduto il passo alla diretta.
        self._specchio_riposo: dict[str, float] = {}
        # Quanti giri di fila sono finiti a mani vuote per lentezza, per camera.
        self._specchio_a_vuoto: dict[str, int] = {}
        # Chi tiene l'archivio di ogni camera di nodo, da quando, e la prova dal vivo in corso.
        # Le rese del registratore si tengono qui e non nel registratore, perche' quando l'archivio
        # passa al nodo il registratore **non esiste piu'**: la memoria di come e' andata deve
        # sopravvivere a chi l'ha prodotta, se no la decisione si azzera proprio quando serve.
        self._archivio: dict[str, dict] = {}
        self._nodo_registra: dict[str, bool | None] = {}
        self._nodo_audio: dict[str, dict] = {}   # per camera: {"c_e": bool, "perche": str}; assente = non chiesto
        self._nodo_dal: dict[str, float] = {}    # da quando il nodo ha registrazioni: decide quanto indietro guardare
        self._filo_specchio: threading.Thread | None = None
        self.store = RecordingStore(self.root)
        self.node_client_for: Callable[[str], object | None] = lambda cam_id: None  # camera del nodo → client
        # Camera del nodo → indirizzo del flusso **con l'audio**, se quel nodo lo sta pubblicando.
        # La collega il motore delle azioni, che è l'unico che parla con i nodi.
        self.audio_resolver: Callable[[str], str] | None = None
        # Il flusso piccolo di una camera di nodo: lo collega chi conosce le camere (vedi `core.py`).
        self.basso_resolver: Callable[[str], str] | None = None

    # --- configurazione ---------------------------------------------------------
    def cfg(self, key: str, default=None):
        return self.config.get(f"recording.{key}", default)

    @property
    def root(self) -> Path:
        folder = (self.cfg("folder", "") or "").strip()
        if folder:
            p = Path(folder).expanduser()
            if p.is_absolute():
                return p
            if folder != self._warned_folder:
                self._warned_folder = folder
                log.warning("Cartella delle registrazioni non valida (serve un percorso completo): %s", folder)
        return self.data_root / "recordings"

    @property
    def enabled(self) -> bool:
        return bool(self.cfg("enabled", True))

    def mode_for(self, cam_id: str) -> str:
        mode = (self.cfg("cameras", {}) or {}).get(cam_id) or self.cfg("mode", "events")
        return mode if mode in MODES else "events"

    def armed_only(self, cam_id: str) -> bool:
        """La camera registra solo con la protezione attiva? (``recording.armed_only[<id>]``)"""
        return bool((self.cfg("armed_only", {}) or {}).get(cam_id, False))

    def armed(self) -> bool:
        return bool(self.config.get("actions.armed", False))

    def active_for(self, cam_id: str) -> bool:
        """La camera deve registrare adesso? (modalità non spenta e, se richiesto, protezione attiva)"""
        return self.mode_for(cam_id) != "off" and (self.armed() or not self.armed_only(cam_id))

    def folder_for(self, cam_id: str, name: str) -> Path:
        d = self.store.cam_dir(cam_id, name)
        return d / BUFFER_DIR if self.mode_for(cam_id) == "events" else d

    # --- ciclo di vita -------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="registrazione", daemon=True)
        self._thread.start()
        # Lo specchio ha un filo suo: uno scaricamento di minuti non deve poter tacere gli avvisi
        # di salute che vivono nel ciclo qui sopra.
        self._filo_specchio = threading.Thread(target=self._specchio, name="specchio-nodi", daemon=True)
        self._filo_specchio.start()

    def stop(self, timeout: float = 8.0) -> None:
        """Ferma tutti i registratori in parallelo, entro ``timeout`` secondi in totale."""
        self._stop.set()
        self._wake.set()
        with self._lock:
            recs = list(self.recorders.values())
            self.recorders.clear()
        self._stop_all(recs, timeout)
        if self._thread:
            self._thread.join(2)
        if self._filo_specchio:
            # `download_recording` guarda questo Event a ogni blocco di 256 KB, quindi si ferma in
            # mezzo a un file invece di tenere chiuso Mirto fino alla fine dello scaricamento.
            self._filo_specchio.join(3)

    @staticmethod
    def _stop_all(recs: list, timeout: float = 8.0) -> None:
        threads = [threading.Thread(target=r.stop, name=f"stop-{r.name}", daemon=True) for r in recs]
        for t in threads:
            t.start()
        end = time.monotonic() + timeout
        for t in threads:
            t.join(max(0.0, end - time.monotonic()))

    def reload(self) -> None:
        """Configurazione cambiata (cartella, modalità): i registratori si riallineano nel loro thread, così
        l'interfaccia non aspetta mai ffmpeg."""
        self._wake.set()

    def _apply_root(self) -> None:
        new_root = self.root
        if new_root == self.store.root:
            return
        with self._lock:
            recs = list(self.recorders.values())
            self.recorders.clear()
        self._stop_all(recs)
        self.store = RecordingStore(new_root)
        self._kill_stale()

    def _kill_stale(self) -> None:
        """ffmpeg rimasti accesi da un arresto improvviso di Mirto: si chiudono (solo se sono davvero ffmpeg)."""
        for pid in self.store.stale_pids():
            if kill_if_ffmpeg(pid):
                log.warning("Chiuso un ffmpeg rimasto acceso (processo %d)", pid)
            self.store.forget_pid(pid)

    def poke(self) -> None:
        """Camere aggiunte o tolte: riallinea i registratori subito invece che entro 10 s."""
        self._wake.set()

    def ensure_ffmpeg(self) -> FFmpegInfo:
        if self.ffmpeg is None:
            self.ffmpeg = self._detect(self.cfg("ffmpeg", "") or "", self.cfg("encoder", "") or "")
        return self.ffmpeg

    # --- registratori -----------------------------------------------------------------
    def sync(self) -> None:
        """Avvia o ferma i registratori secondo camere collegate, modalità, ffmpeg e spazio."""
        sources = dict(getattr(self.cameras, "sources", {}) or {})
        want: dict[str, object] = {}
        if self.enabled and not self.paused_disk:
            ff = self.ensure_ffmpeg()
            if ff.ok:
                try:
                    self.store.ensure()
                except OSError as exc:
                    log.error("Cartella delle registrazioni non disponibile (%s): %s", self.root, exc)
                    sources = {}
                want = {cid: src for cid, src in sources.items() if self.active_for(cid)}
            # **Chi tiene l'archivio decide chi tira il flusso.** Se per questa camera l'archivio
            # sta al nodo, qui non si registra dal vivo: su un collegamento che perde pacchetti il
            # registratore cadrebbe ogni due minuti, lasciando stracci da centocinquanta kilobyte al
            # posto dei minuti, e il video intero ce l'ha gia' il nodo. Lo specchio lo porta a casa.
            # Durante una prova dal vivo invece si registra: la prova e' proprio quella.
            for cid in list(want):
                d = self.chi_tiene_l_archivio(cid)
                if d.chi == C.NODO and not d.prova:
                    want.pop(cid)
        folders: dict[str, Path] = {}
        for cid, src in want.items():  # creazione delle cartelle fuori dal lucchetto (disco di rete lento)
            try:
                folders[cid] = self.folder_for(cid, src.info.name)
                folders[cid].mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                log.error("Cartella della camera %s non disponibile: %s", src.info.name, exc)
        stop = []
        with self._lock:
            for cid, rec in list(self.recorders.items()):
                src = want.get(cid)
                if src is None or rec.source is not src or rec.folder != folders.get(cid):
                    stop.append(self.recorders.pop(cid))
                else:
                    rec.name = src.info.name
        self._stop_all(stop)
        new = []
        with self._lock:
            if self._stop.is_set():  # Mirto si sta chiudendo: niente registratori nuovi
                return
            for cid, src in want.items():
                if cid in self.recorders or cid not in folders:
                    continue
                rec = CameraRecorder(cid, src.info.name, src, self.store, self.ffmpeg,
                                     segment_seconds=int(self.cfg("segment_seconds", 60)),
                                     local_fps=float(self.cfg("local_fps", 10)),
                                     local_max_width=int(self.cfg("local_max_width", 1280)))
                rec.folder = folders[cid]
                rec.audio_resolver = self.audio_resolver
                rec.basso_resolver = self.basso_resolver
                self.recorders[cid] = rec
                new.append(rec)
        for rec in new:
            rec.start()

    def _segment_dirs(self) -> dict[str, list[Path]]:
        out: dict[str, list[Path]] = {}
        for cid, d in self.store.cameras().items():
            out[cid] = [d, d / BUFFER_DIR]
        return out

    def _open_paths(self) -> set[Path]:
        with self._lock:
            recs = list(self.recorders.values())
        return {p for p in (r.open_path() for r in recs) if p is not None}

    def segments(self, cam_id: str, buffer: bool | None = None, t0: float | None = None,
                 t1: float | None = None) -> list[Segment]:
        """Spezzoni di una camera (``buffer``: None = tutti, True = solo buffer, False = solo continui), facoltativamente
        solo quelli tra ``t0`` e ``t1`` (scelti dal nome, senza leggere gli altri file)."""
        d = self.store.cam_dir(cam_id)
        opened = self._open_paths()
        now = self.clock()
        dirs = [d, d / BUFFER_DIR] if buffer is None else ([d / BUFFER_DIR] if buffer else [d])
        segs: list[Segment] = []
        for folder in dirs:
            for s in self.store.segments_in(folder, now=now, t0=t0, t1=t1):
                if s.path in opened:
                    s.end = now
                segs.append(s)
        return sorted(segs, key=lambda s: s.start)

    # --- clip degli eventi ------------------------------------------------------------
    def request_clip(self, ev) -> bool:
        """Prenota la clip di un evento salvato (``ev.image_path`` → stesso nome, .mp4)."""
        cam_id = getattr(ev, "camera_id", "")
        img = getattr(ev, "image_path", "")
        if not img or not self.enabled or not self.active_for(cam_id):
            return False
        with self._lock:
            known = cam_id in self.recorders
        if not known and not self.store.cam_dir(cam_id).exists():
            return False
        pre, post = float(self.cfg("pre_seconds", 10)), float(self.cfg("post_seconds", 20))
        job = ClipJob(ev.id, cam_id, ev.ts - pre, ev.ts + post, Path(img).with_suffix(".mp4"),
                      due=ev.ts + post + CLIP_MARGIN_SECONDS, give_up=ev.ts + post + CLIP_GIVE_UP_SECONDS)
        with self._lock:
            self.jobs.append(job)
        self._wake.set()
        return True

    @staticmethod
    def _covers(segs: list[Segment], t: float) -> bool:
        """Sul disco ci sono già le immagini fino all'istante ``t``? (uno spezzone successivo è iniziato, oppure
        l'ultimo è stato scritto dopo ``t``: ffmpeg scrive un frammento a ogni fotogramma chiave)"""
        if any(s.start > t for s in segs):
            return True
        if not segs:
            return False
        try:
            return segs[-1].path.stat().st_mtime >= t + 1
        except OSError:
            return False

    def _process_jobs(self) -> None:
        now = self.clock()
        with self._lock:
            due = [j for j in self.jobs if j.due <= now]
        for job in due:
            all_segs = self.segments(job.cam_id)
            if not self._covers(all_segs, job.t1) and self.clock() < job.t1 + CLIP_MAX_WAIT_SECONDS:
                job.due = self.clock() + 2  # il frammento con la fine della clip non è ancora su disco
                continue
            segs = self.store.between(all_segs, job.t0, job.t1)
            err = ffmpeg_concat_clip(self.ffmpeg.path, segs, job.t0, job.t1, job.out, self.root / ".tmp") \
                if (segs and self.ffmpeg and self.ffmpeg.ok) else "nessuna registrazione per l'evento"
            with self._lock:
                if err and self.clock() < job.give_up:
                    job.due = self.clock() + 15  # si riprova (es. ffmpeg appena ripartito)
                    continue
                if job in self.jobs:
                    self.jobs.remove(job)
            if err:
                log.info("Clip dell'evento %s non creata: %s", job.event_id, err)
                continue
            log.info("Clip dell'evento %s pronta (%s)", job.event_id, job.out.name)
            for cb in list(self.on_clip):
                try:
                    cb(job.event_id, job.out)
                except Exception:
                    log.exception("Errore nella gestione della clip")

    def spezzoni_per_clip(self, cam_id: str, seconds: float) -> list[Segment]:
        """Gli spezzoni da cui si taglierebbe una clip degli ultimi ``seconds`` secondi.

        Sta fuori da `live_clip` perché serve anche **prima** di scegliere la camera: chi chiede una
        clip senza dire quale camera deve poter prendere una che la clip la sa dare davvero, non la
        prima con l'interruttore acceso (Marco, 15/12: «/video mi dice che non è connessa, invece
        foto funziona»; aveva la registrazione accesa su una camera che non registrava dal 12).
        """
        now = self.clock()
        return self.store.between(self.segments(cam_id), now - seconds, now)

    def puo_dare_una_clip(self, cam_id: str, seconds: float) -> bool:
        """Questa camera una clip degli ultimi ``seconds`` secondi la può dare adesso?"""
        ff = self.ensure_ffmpeg()
        return bool(self.enabled and self.active_for(cam_id) and ff and ff.ok
                    and self.spezzoni_per_clip(cam_id, seconds))

    # Oltre questo, quello che la copia locale ha in mano non è più «adesso» e si chiede al nodo.
    RITARDO_TOLLERATO = 3.0
    # Quanto tempo si dà al nodo per mandare i minuti che mancano: chi chiede un video da Telegram
    # aspetta, ma non all'infinito. Scaduto, si manda quello che c'è dicendo di quando è.
    ATTESA_NODO = 25.0

    def _completa_dal_nodo(self, cam_id: str, t0: float, t1: float) -> int:
        """Si fa dare dal nodo i minuti che la copia non ha ancora. Torna quanti ne ha portati a casa.

        È la stessa strada che *Rivedi* usa da sempre per aprire un minuto che sta solo sul nodo, e
        `fetch` sa prendere **anche lo spezzone che il nodo sta ancora scrivendo**: per questo di lì
        si arriva fino ad adesso, mentre la copia per costruzione no.

        I file finiscono nella cartella della camera e non nella cache: quello che si è sceso per
        mandare un video resta come registrazione, invece di essere scaricato una seconda volta dallo
        specchio fra un minuto.
        """
        cartella = self.store.cam_dir(cam_id)
        try:
            remoti = self.node_segments(cam_id, t0, t1, cartella=cartella)
        except Exception as exc:  # noqa: BLE001
            log.info("Clip: il nodo di %s non ha risposto: %s", cam_id, exc)
            return 0
        if not remoti:
            return 0
        scade = self.clock() + self.ATTESA_NODO
        presi = 0
        for seg in sorted(remoti, key=lambda r: r.start, reverse=True):   # prima il più recente
            if self.clock() >= scade:
                break
            try:
                self.fetch(cam_id, seg, scade_dopo=scade - self.clock())
                presi += 1
            except Exception as exc:  # noqa: BLE001
                log.info("Clip: spezzone %s non scaricato: %s", getattr(seg, "name", "?"), exc)
                break
        return presi

    def clip_adesso(self, cam_id: str, seconds: float) -> tuple[Path | None, str, float]:
        """La clip degli ultimi ``seconds`` secondi. Torna ``(file, errore, ritardo)``.

        ``ritardo`` è **quanto è vecchia la fine di quello che si è tagliato**, e serve a chi scrive
        il messaggio: una clip di dieci minuti fa va mandata lo stesso, ma dicendolo.

        Marco, 18/12: *«video ed audio quando ero fuori casa non hanno mai funzionato»*. Il video non
        c'entrava con l'essere fuori casa. La sua camera è registrata dal nodo e **copiata** qui, e
        una copia arriva sempre con qualche minuto di ritardo: `/clip 30` chiedeva gli ultimi trenta
        secondi, che in una copia non ci sono mai, e si rispondeva «non sta registrando in questo
        momento». Era vero e inutile: la camera registrava benissimo, un metro più in là.

        Adesso, se quello che c'è non arriva fino ad adesso, i minuti che mancano si chiedono al
        nodo; e se nemmeno così si arriva, si manda **quello che c'è** dicendo di quando è. Rifiutare
        era la risposta peggiore: chi chiede un video da fuori casa vuole vedere, non avere ragione.
        """
        if self.mode_for(cam_id) == "off" or not self.enabled:
            return None, _("la registrazione è spenta (Impostazioni → Registrazione)."), 0.0
        if not self.active_for(cam_id):
            return None, _("registra solo con la protezione attiva."), 0.0
        ff = self.ensure_ffmpeg()
        if not (ff and ff.ok):
            return None, _("registrazione non disponibile."), 0.0

        now = self.clock()
        segs = self.spezzoni_per_clip(cam_id, seconds)
        fine = max((s.end for s in segs), default=0.0)
        if now - fine > self.RITARDO_TOLLERATO and self._completa_dal_nodo(cam_id, now - seconds, now):
            now = self.clock()
            segs = self.spezzoni_per_clip(cam_id, seconds)
            fine = max((s.end for s in segs), default=0.0)
        if not segs:
            # niente nemmeno nella finestra chiesta: si allarga a quello che c'è, invece di rifiutare
            tutti = self.segments(cam_id)
            leggibili = [s for s in tutti if s.size >= MIN_READABLE_BYTES]
            if not leggibili:
                return None, _("non ha ancora registrato niente."), 0.0
            fine = max(s.end for s in leggibili)
            segs = self.store.between(tutti, fine - seconds, fine)

        t1 = min(now, fine)
        # il ritardo si calcola **prima** del taglio e si restituisce anche se il taglio fallisce:
        # «non sono riuscito a tagliarlo, e comunque era di tre giorni fa» sono due notizie, e chi
        # legge il messaggio ha bisogno di tutte e due
        ritardo = max(0.0, now - t1)
        out = self.root / ".tmp" / f"clip-{int(now)}-{abs(hash(cam_id)) % 10000}.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        err = ffmpeg_concat_clip(ff.path, segs, t1 - seconds, t1, out, self.root / ".tmp")
        if err:
            out.unlink(missing_ok=True)
            return None, err, ritardo
        return out, "", ritardo

    def live_clip(self, cam_id: str, seconds: float) -> tuple[Path | None, str]:
        """Come `clip_adesso`, senza il ritardo: resta per chi la clip la vuole e basta."""
        path, err, _ritardo = self.clip_adesso(cam_id, seconds)
        return path, err

    # --- spazio e conservazione -----------------------------------------------------------
    def _protected(self) -> list[tuple[str, float, float]]:
        with self._lock:
            return [(j.cam_id, j.t0, j.t1) for j in self.jobs]

    def cleanup(self) -> dict:
        """Cancella il buffer superato, le registrazioni oltre i giorni di conservazione e quelle oltre il limite
        di spazio. Restituisce l'uso del disco."""
        now = self.clock()
        opened = self._open_paths()
        protected = self._protected()
        pre, post = float(self.cfg("pre_seconds", 10)), float(self.cfg("post_seconds", 20))
        seg_s = float(self.cfg("segment_seconds", 60))
        buffer_keep = max(180.0, pre + post + 2 * seg_s)
        keep_days = float(self.cfg("retention_days", 7))
        removed = 0
        everything: list[tuple[str, Segment]] = []

        def busy(cid: str, s: Segment) -> bool:
            return s.path in opened or any(c == cid and s.start <= t1 and s.end >= t0 for c, t0, t1 in protected)

        for cid, (main, buf) in self._segment_dirs().items():
            for s in self.store.segments_in(buf, now=now):
                if s.end < now - buffer_keep and not busy(cid, s):
                    removed += self.store.delete(s)
                else:
                    everything.append((cid, s))
            for s in self.store.segments_in(main, now=now):
                if s.end < now - keep_days * 86400 and not busy(cid, s):
                    removed += self.store.delete(s)
                else:
                    everything.append((cid, s))
        usage = self.store.usage()
        used, free = usage["used"], usage["free"]
        if not usage.get("total"):
            # spazio non misurabile (disco esterno staccato, cartella di rete bloccata): non si cancella niente
            log.warning("Spazio del disco delle registrazioni non misurabile: nessuna cancellazione per spazio")
            usage.update(limit=0)
            self.last_usage = usage
            self.last_cleanup = now
            return usage
        max_gb = float(self.cfg("max_gb", 0) or 0)
        limit = max_gb * 1e9 if max_gb > 0 else float(self.cfg("max_disk_fraction", 0.5)) * (used + free)
        min_free = float(self.cfg("min_free_gb", 2)) * 1e9
        everything.sort(key=lambda x: x[1].start)
        for cid, s in everything:
            over_quota = used > limit
            if not over_quota and free >= min_free:
                break
            if busy(cid, s):
                continue
            if not over_quota and s.end > now - KEEP_RECENT_SECONDS:
                break  # disco pieno per colpa d'altro: le ultime 24 ore non si toccano, si sospende
            if self.store.delete(s):
                used -= s.size
                free += s.size
                removed += 1
        if removed:
            log.info("Registrazioni: cancellati %d spezzoni (conservazione e spazio)", removed)
        usage.update(used=used, free=free, limit=limit)
        # niente spazio nemmeno dopo aver cancellato: si sospende tutto
        full = free < min_free
        if full and not self.paused_disk:
            self.paused_disk = True
            self.notify(_("⚠️ Registrazione sospesa: il disco delle registrazioni è pieno ({free} GB liberi).",
                          free=f"{free / 1e9:.1f}"))
        elif not full and self.paused_disk and free >= min_free * 1.5:
            self.paused_disk = False
            self.notify(_("✅ Registrazione ripresa: c'è di nuovo spazio sul disco."))
        self.last_usage = usage
        self.last_cleanup = now
        try:
            self._prune_node_cache()
        except OSError:
            pass
        return usage

    # --- avvisi ------------------------------------------------------------------------------
    def _check_alerts(self) -> None:
        now = self.clock()
        with self._lock:
            recs = list(self.recorders.values())
        for r in recs:
            if r.state == STATE_ERROR:
                since = self._down_since.setdefault(r.cam_id, now)
                if now - since >= ALERT_AFTER_SECONDS and r.cam_id not in self._alerted:
                    self._alerted.add(r.cam_id)
                    self.notify(_("⚠️ Registrazione di {camera} ferma: {error}", camera=r.name, error=r.error))
            elif r.state == STATE_RECORDING:
                self._down_since.pop(r.cam_id, None)
                if r.cam_id in self._alerted:
                    self._alerted.discard(r.cam_id)
                    self.notify(_("✅ Registrazione di {camera} ripresa", camera=r.name))

    def _watchdog(self) -> None:
        with self._lock:
            recs = list(self.recorders.values())
        for r in recs:
            if r.stalled():
                log.warning("Registrazione di %s bloccata: riavvio di ffmpeg", r.name)
                r.error = "registrazione bloccata, riavvio"
                r.restart()

    def _run(self) -> None:
        try:
            self._kill_stale()
            self.ensure_ffmpeg()
        except Exception:  # noqa: BLE001
            log.exception("Avvio della registrazione non riuscito")
        last_sync = 0.0
        last_armed = self.armed()
        while not self._stop.is_set():
            now = self.clock()
            if self.armed() != last_armed:  # protezione cambiata: le camere "solo a protezione attiva" seguono subito
                last_armed = self.armed()
                self._wake.set()
            try:
                if now - last_sync >= 10 or self._wake.is_set():
                    self._wake.clear()
                    last_sync = now
                    self._apply_root()
                    self.sync()
                    self._check_alerts()
                    self._watchdog()
                if now - self.last_cleanup >= 60:
                    self.cleanup()
                if self.jobs and self.ffmpeg is not None:
                    self._process_jobs()
            except Exception:
                log.exception("Errore nella gestione delle registrazioni")
            self._wake.wait(2.0)

    # --- stato per l'interfaccia ----------------------------------------------------------------
    def _spazio(self) -> dict:
        """Spazio del disco delle registrazioni, anche a registrazione spenta.

        Lo misurava solo il giro di pulizia, che gira quando si registra: spenta la registrazione, la
        riga «Spazio» spariva da «Sistema». Ma quanto spazio resta sul computer è un'informazione che
        serve sempre — anche, e soprattutto, per decidere se riaccendere la registrazione. Chiesto da
        Marco il 21/10, provando il pannello del disco.
        """
        uso = dict(self.last_usage)
        if uso.get("total"):
            return uso
        try:
            return self.store.usage()
        except Exception:  # noqa: BLE001
            return uso

    def status(self) -> dict:
        with self._lock:
            recs = [r.status() for r in self.recorders.values()]
        ff = self.ffmpeg
        return {"enabled": self.enabled, "root": str(self.root), "paused_disk": self.paused_disk,
                "ffmpeg": ff.path if ff else None, "ffmpeg_version": ff.version if ff else "",
                "encoder": ff.encoder if ff else "", "ffmpeg_error": ff.error if ff else "",
                "recorders": recs, "usage": self._spazio(), "pending_clips": len(self.jobs),
                "waiting_armed": [cid for cid in (getattr(self.cameras, "sources", {}) or {})
                                  if self.mode_for(cid) != "off" and not self.active_for(cid)],
                "archivio": self._archivio_in_stato()}

    def _archivio_in_stato(self) -> list[dict]:
        """Le camere il cui archivio sta sul nodo, per la riga «Registrazione» di *Sistema*.

        Senza questa voce quella riga guarda solo i **propri** registratori, e il 13/12/2026 per
        questo accendeva il rosso «problema con Porta» mentre il nodo registrava senza un errore e lo
        specchio portava a casa tre spezzoni al minuto. L'archivio c'era: a mancare era chi lo
        dicesse. Una riga di stato deve rispondere alla domanda di chi la legge — «la casa e'
        registrata?» — non a «quale dei miei pezzi sta lavorando».
        """
        fuori = []
        for cid, stato in self._archivio.items():
            if stato.get("chi") != C.NODO:
                continue
            src = (dict(getattr(self.cameras, "sources", {}) or {})).get(cid)
            ultimi = (self._specchio_fatti.get(cid) or {}).values()
            fuori.append({"id": cid, "name": getattr(getattr(src, "info", None), "name", "") or cid,
                          "prova": stato.get("prova_da") is not None,
                          "ultimo": max(ultimi) if ultimi else None,
                          "nodo_registra": self._nodo_registra.get(cid),
                          "audio": self._nodo_audio.get(cid)})
        return fuori

    def camera_state(self, cam: dict) -> tuple[str, str]:
        """Cosa sta facendo adesso la registrazione di una camera (per la scheda Impostazioni → Registrazione).

        ``cam`` è una voce di ``CameraManager.all_cameras()``. Restituisce (tipo, testo) con tipo
        "ok" (registra), "paused" (in pausa o in avvio), "off" (non registra), "error"."""
        cid = cam["id"]
        mode = self.mode_for(cid)
        if not cam.get("enabled", True):
            return "off", _("camera spenta (Camere e microfoni)")
        if not cam.get("connected", True):
            return "off", _("camera non collegata")
        if not self.enabled:
            return "off", _("registrazione spenta")
        if mode == "off":
            return "off", _("non registra (solo la foto degli eventi)")
        ff = self.ffmpeg
        if ff is not None and not ff.ok:
            return "error", ff.error or _("ffmpeg non disponibile")
        if self.paused_disk:
            return "error", _("sospesa: disco pieno")
        if not self.active_for(cid):
            return "paused", _("in pausa: la protezione è disattivata")
        with self._lock:
            rec = self.recorders.get(cid)
        if rec is None or rec.state in ("starting", "off"):
            return "paused", _("avvio…")
        if rec.state == "waiting":
            return "paused", _("in attesa di immagini dalla camera")
        if rec.state == "error":
            return "error", _("ferma: {error}", error=rec.error or "?")
        if mode == "continuous":
            return "ok", _("registra tutto")
        return "ok", _("registra le clip degli eventi")

    # --- vista Rivedi ---------------------------------------------------------------------------
    def recorded_cameras(self) -> list[tuple[str, str]]:
        """(ID, nome) delle camere che hanno registrazioni, anche se oggi non sono collegate."""
        out = []
        for cid in self.store.cameras():
            out.append((cid, self.store.camera_name(cid)))
        return sorted(out, key=lambda x: x[1].lower())

    def export(self, cam_id: str, t0: float, t1: float, out: Path, segments: list[Segment] | None = None) -> str:
        """Salva in ``out`` il video da ``t0`` a ``t1`` (senza ricodifica). "" se va bene, altrimenti l'errore.
        ``segments``: quelli da usare (la vista Rivedi passa anche le clip degli eventi)."""
        ff = self.ensure_ffmpeg()
        if not ff.ok:
            return ff.error or _("ffmpeg non disponibile")
        segs = self.store.between(segments if segments is not None else self.segments(cam_id, t0=t0, t1=t1), t0, t1)
        for s in segs:  # pezzi che stanno solo sul nodo: si scaricano prima
            if isinstance(s, RemoteSegment):
                try:
                    self.fetch(cam_id, s)
                except Exception as exc:  # noqa: BLE001
                    return _("Spezzone {name} non scaricabile dal nodo: {exc}", name=s.name, exc=exc)
        if not segs:
            return _("Nessuna registrazione in quell'intervallo.")
        return ffmpeg_concat_clip(ff.path, segs, t0, t1, Path(out), self.root / ".tmp")

    def frame_at(self, segment: Segment, offset: float, out: Path) -> str:
        """Salva in ``out`` (JPEG) il fotogramma a ``offset`` secondi dall'inizio dello spezzone."""
        ff = self.ensure_ffmpeg()
        if not ff.ok:
            return ff.error or _("ffmpeg non disponibile")
        cmd = [ff.path, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(0.0, offset):.2f}", "-i",
               str(segment.path), "-frames:v", "1", "-q:v", "2", str(out)]
        try:
            res = subprocess.run(cmd, capture_output=True, timeout=30, **popen_flags())
        except (OSError, subprocess.SubprocessError) as exc:
            return str(exc)
        if res.returncode != 0 or not Path(out).exists():
            err = res.stderr.decode("utf-8", "replace").strip().splitlines()
            return (err[-1] if err else _("foto non riuscita"))[:200]
        return ""

    # --- registrazioni sui nodi (API 1.4) -----------------------------------------------------------
    def node_cache_dir(self, cam_id: str) -> Path:
        return self.root / ".node-cache" / self.store.cam_dir(cam_id).name

    def node_segments(self, cam_id: str, t0: float, t1: float,
                      cartella: Path | None = None) -> list[RemoteSegment] | None:
        """Spezzoni che il nodo di questa camera ha registrato tra ``t0`` e ``t1`` (chiamata di rete: mai dal
        thread dell'interfaccia). Lista vuota se la camera non è di un nodo; None se il nodo non risponde (così chi
        chiama tiene quello che sapeva già).

        ``cartella`` è **dove finirà la copia**, e decide se quello spezzone è un comodo o un archivio:
        di serie la cache (`.node-cache/`, potata dopo due giorni o due gigabyte), che è quello che
        serve a chi scorre la linea del tempo in Rivedi. Lo specchio passa invece la cartella della
        camera, e da lì la copia **è** una registrazione come le altre. Prima del 12/12 la
        destinazione era inchiodata alla cache, e quindi la seconda copia promessa da R5 — «se rubano
        il Raspberry il video è sul Mac» — in realtà si cancellava da sola dopo due giorni.
        """
        client = self.node_client_for(cam_id)
        if client is None:
            return []
        try:
            res = client.recordings(t0, t1)
        except Exception as exc:  # noqa: BLE001  (nodo spento, versione vecchia senza registrazione…)
            log.info("Registrazioni del nodo per %s non disponibili: %s", cam_id, exc)
            self._nodo_registra[cam_id] = None   # non lo sappiamo: non si decide su quello che tace
            self._nodo_audio.pop(cam_id, None)
            # `dal` lo si **tiene**: dice da quando il nodo conserva, non se adesso risponde. Un
            # nodo che tace per un minuto non ha buttato via la notte, e dimenticarlo rimpicciolirebbe
            # la finestra proprio nel giro in cui serve larga.
            return None
        # Il nodo dice anche se sta registrando, e qui e' l'unico posto dove glielo si chiede gia'.
        # Serve a chi decide chi tiene l'archivio: non si consegna a chi non ce l'ha.
        stato = (res or {}).get("stato")
        self._nodo_registra[cam_id] = bool(stato.get("registra")) if isinstance(stato, dict) else None
        # L'audio di quel nodo: *chiesto* e *presente* sono due cose diverse, e il nodo le tiene
        # distinte. Si guarda solo quando l'audio è stato chiesto: su un nodo che non lo vuole non
        # c'è niente da segnalare, e un nodo di versione vecchia non manda nessuno dei due campi.
        if isinstance(stato, dict) and stato.get("dal"):
            self._nodo_dal[cam_id] = float(stato["dal"])
        if isinstance(stato, dict) and stato.get("audio_chiesto"):
            self._nodo_audio[cam_id] = {"c_e": bool(stato.get("col_microfono")),
                                        "perche": str(stato.get("audio_errore") or "")}
        else:
            self._nodo_audio.pop(cam_id, None)
        cache = cartella if cartella is not None else self.node_cache_dir(cam_id)
        node = getattr(getattr(client, "node", None), "name", "")
        out = []
        for s in (res or {}).get("spezzoni") or []:
            try:
                out.append(RemoteSegment(cache / s["nome"], float(s["inizio"]), float(s["fine"]), int(s["byte"]),
                                         name=s["nome"], node=node))
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def fetch(self, cam_id: str, seg: RemoteSegment, stop=None, attesa: float | None = None,
              scade_dopo: float | None = None) -> Path:
        """Copia locale di uno spezzone del nodo (scaricato solo se manca o è cambiato, es. quello in scrittura)."""
        client = self.node_client_for(cam_id)
        if client is None:
            raise RuntimeError(_("Il nodo di questa camera non è raggiungibile."))
        try:
            if seg.path.exists() and seg.path.stat().st_size == seg.size:
                return seg.path
        except OSError:
            pass
        # lo spezzone che il nodo sta ancora scrivendo cresce: la copia vale per quello che è stato scaricato
        seg.size = client.download_recording(seg.name, seg.path, stop=stop, timeout=attesa,
                                             scade_dopo=scade_dopo)
        # **La data del file dice quando quel minuto è finito, non quando l'abbiamo copiato.**
        #
        # Lo store calcola la durata di uno spezzone dalla distanza dal successivo, e la tiene
        # onesta non andando mai oltre la data di modifica del file. Su un file appena scaricato
        # quella data è *adesso*: la difesa non scatta, e uno spezzone da un minuto seguito dal
        # prossimo tre minuti dopo risulta lungo tre minuti.
        #
        # Si vedeva in due posti, e nessuno dei due sembrava avere a che fare con l'altro: la barra
        # del tempo di *Rivedi* disegnava i tratti scaricati più lunghi del vero, e lo specchio
        # saltava **per sempre** i minuti in mezzo, convinto di averli già. Il 14/12/2026
        # l'archivio di Marco si è fermato a **uno spezzone ogni tre minuti**, regolare come un
        # metronomo, ed è così che l'abbiamo trovato.
        try:
            os.utime(seg.path, (seg.end, seg.end))
        except OSError:
            pass
        return seg.path

    # --- lo specchio: in sottofondo, un giro al minuto -----------------------------------------
    #
    # **Un filo suo, non il battito.** Nel ciclo del gestore ci sono `sync`, `_check_alerts` e
    # `_watchdog`, cioè gli avvisi di salute sistemati il 12/12. Uno scaricamento su un collegamento
    # stretto può durare minuti: metterlo lì vorrebbe dire **tacere i guasti mentre si copia**, cioè
    # un rimedio che diventa il guasto. Qui lo `stop` è l'Event del gestore, che `download_recording`
    # consulta a ogni blocco di 256 KB: chiudere Mirto non aspetta la fine di un file.

    # --- chi tiene l'archivio di una camera di nodo ----------------------------------------------
    def scelta_archivio(self, cam_id: str) -> str:
        """Cosa ha chiesto l'utente per il nodo di questa camera: «auto», «nodo» o «mac»."""
        client = self.node_client_for(cam_id)
        nodo = str(getattr(getattr(client, "node", None), "id", "") or "")
        scelte = self.config.get("recording.archivio") or {}
        scelta = str((scelte or {}).get(nodo) or "auto")
        return scelta if scelta in C.SCELTE else "auto"

    def _ricorda_le_rese(self, cam_id: str, stato: dict) -> None:
        """Porta nella memoria del gestore le rese che il registratore ha segnato."""
        rec = self.recorders.get(cam_id)
        viste = stato.setdefault("rese", [])
        for quando in list(getattr(rec, "rese", ()) or ()):
            if quando not in viste:
                viste.append(quando)
        del viste[:-20]

    def registrano_anche_senza_mirto(self) -> list[str]:
        """I nomi delle camere che continuano a registrare **anche a Mirto chiuso**.

        Marco, 19/12: *«alla chiusura di Mirto viene riportato il messaggio "le camere restano
        spente finché non riapri" che è sbagliato, in quanto è solo relativo alle notifiche: i
        video saranno salvati sul nodo se è stato attivato, come nel mio caso»*.

        Ha ragione, e la bugia era proprio verso chi ha fatto la cosa più importante -- mettere un
        nodo che registra per conto suo. Quando l'archivio lo tiene il nodo, chiudere Mirto spegne
        gli avvisi e le azioni, **non la registrazione**: il nodo continua, e quello che ha
        registrato si ritrova riaprendo.

        **La domanda è «il nodo sta registrando?», non «di chi è l'archivio».** La prima versione di
        questa funzione, scritta la mattina del 19/12, chiedeva `chi_tiene_l_archivio`, e Marco l'ha
        bocciata lo stesso pomeriggio guardando il suo schermo: *«se sta registrando il nodo è
        sbagliato»*. Aveva ragione. Chi tiene l'archivio è una **decisione** su chi dovrebbe
        registrare per primo, e in quel momento diceva «il Mac» mentre il registratore del Mac era
        fermo da giorni — «5 tentativi di fila non hanno tenuto» — e il nodo scriveva uno spezzone
        al minuto. Due cose diverse che si somigliano abbastanza da far sbagliare.

        Un nodo con la registrazione accesa scrive i suoi spezzoni **sempre**, anche mentre
        l'archivio lo tiene il Mac: chiudere Mirto non lo ferma. Quindi la cosa da chiedere è quella,
        e sta in `_nodo_registra`, che lo specchio aggiorna sentendo il nodo.

        Il `None` — «il nodo non l'ha detto» — non vale come sì. Promettere che una camera continua
        a registrare è una promessa su cui qualcuno conta andando via di casa, e non si fa su un
        silenzio.
        """
        fuori = []
        for cam_id, src in dict(getattr(self.cameras, "sources", {}) or {}).items():
            if self.mode_for(cam_id) == "off":
                continue
            try:
                if self._nodo_registra.get(cam_id) is True:
                    fuori.append(getattr(getattr(src, "info", None), "name", "") or cam_id)
            except Exception:  # noqa: BLE001, S112
                continue
        return fuori

    def chi_tiene_l_archivio(self, cam_id: str, adesso: float | None = None) -> C.Decisione:
        """Decide, e **ricorda**: la decisione pura sta in `chi_registra`, qui ci sono i fatti.

        Si chiama a ogni `sync()`, cioe' ogni pochi secondi: deve essere a buon mercato e non deve
        parlare con nessuno. Il nodo lo interroga lo specchio, una volta al minuto, e lascia qui
        quello che ha sentito.
        """
        ora = adesso if adesso is not None else self.clock()
        stato = self._archivio.setdefault(cam_id, {"chi": C.MAC, "da": ora, "prova_da": None,
                                                   "riavvii_base": 0, "rese": []})
        self._ricorda_le_rese(cam_id, stato)
        rec = self.recorders.get(cam_id)
        riavvii = max(0, int(getattr(rec, "restarts", 0) or 0) - int(stato["riavvii_base"] or 0))
        d = C.chi_deve_registrare(C.Fatti(
            scelta=self.scelta_archivio(cam_id), adesso=ora, rese=tuple(stato["rese"]),
            nodo_registra=self._nodo_registra.get(cam_id), chi_ora=stato["chi"],
            da_quando=stato["da"], prova_da=stato["prova_da"],
            riavvii_nella_prova=riavvii if stato["prova_da"] is not None else 0))
        if d.perche:
            log.info("Archivio di %s: %s", cam_id, d.perche)
        if d.chi != stato["chi"]:
            stato.update(chi=d.chi, da=ora, prova_da=None)
        if d.prova and stato["prova_da"] is None:
            # La prova comincia adesso: da qui in poi i riavvii del registratore si contano da zero.
            stato.update(prova_da=ora, riavvii_base=int(getattr(rec, "restarts", 0) or 0))
        elif not d.prova:
            stato["prova_da"] = None
        return d

    def _camere_da_specchiare(self) -> list[tuple[str, str]]:
        """(id, nome) delle camere di cui vale la pena copiare gli spezzoni dal nodo.

        Due condizioni, entrambe con una ragione:

        * **è una camera di un nodo** — altrove non c'è niente da copiare, il flusso lo registra già
          questo computer;
        * **la modalità è «registra tutto»** — in «solo le clip degli eventi» l'utente ha chiesto di
          *non* tenere un archivio continuo sul Mac, e riempirglielo sarebbe una sorpresa, non una
          funzione. Lì il nodo registra comunque e Rivedi scarica a richiesta, come prima.

        E prima di tutto l'interruttore generale: a registrazione spenta non si copia niente. Se non
        ci fosse, spegnere la registrazione fermerebbe i registratori e lascerebbe lo specchio a
        riempire il disco — cioè un interruttore che non spegne.
        """
        if not self.enabled or self.paused_disk:
            return []
        fuori = []
        for cid, src in dict(getattr(self.cameras, "sources", {}) or {}).items():
            if self.mode_for(cid) != "continuous" or not self.active_for(cid):
                continue
            if self.node_client_for(cid) is None:
                continue
            fuori.append((cid, getattr(getattr(src, "info", None), "name", "") or cid))
        return fuori

    def _c_e_spazio(self) -> bool:
        usage = self.last_usage or self.store.usage()
        libero = float(usage.get("free") or 0)
        return libero <= 0 or libero >= SPECCHIO_MIN_LIBERO  # 0 = non misurabile: non si decide sul nulla

    def camera_in_linea(self, cam_id: str) -> bool:
        """La camera sta dando immagini adesso? Stato sconosciuto = sì: non si decide sul nulla."""
        src = (dict(getattr(self.cameras, "sources", {}) or {})).get(cam_id)
        stato = str(getattr(src, "status", "") or "")
        return stato in ("", STATUS_ONLINE)

    def _cedi_il_passo(self, cam_id: str, perche: str) -> None:
        """Lo specchio si tira indietro e si riposa, invece di litigare col flusso dal vivo."""
        self._specchio_riposo[cam_id] = self.clock() + SPECCHIO_RIPOSO
        log.info("Specchio di %s in pausa: %s", cam_id, perche)

    def _fin_dove_guardare(self, cam_id: str, ora: float) -> float:
        """Da quando chiedere al nodo i suoi spezzoni: **da quando il nodo dice di averne**.

        Era una costante, `SPECCHIO_FINESTRA`, tre ore — tagliata sulla misura dell'anello della
        microSD, che di ore ne teneva tre e mezza. Il 12/12/2026 Marco ha attaccato al nodo una
        chiavetta da 32 GB e il nodo ha cominciato a tenerne **29**: da quel momento la finestra
        diceva una cosa e il nodo ne aveva un'altra, e la differenza non la vedeva nessuno perché
        nessuno dei due numeri sta scritto accanto all'altro.

        Si è visto il 14/12: il portatile ha dormito la notte col coperchio chiuso, al risveglio gli
        mancavano otto ore, e lo specchio **non le ha mai chieste** — erano fuori dalle tre ore.
        Marco: *«ma non dovrebbe recuperare i filmati che gli mancano?»*. Doveva, e non poteva.

        Il numero giusto non si indovina e non si configura: lo **dichiara il nodo**, in `dal` (la
        data del suo spezzone più vecchio), ed è lo stesso dato con cui il pannello scrive «29 h di
        video». Più indietro di quanto si conserva qui non si va: scaricare un video per cancellarlo
        al giro dopo è lavoro sprecato su un collegamento che ne ha poco.

        Finché il nodo non ha ancora risposto una volta, resta la finestra di prima: al primo giro
        non si sa, e non sapere non è una scusa per chiedere tutto.
        """
        da = ora - SPECCHIO_FINESTRA
        dal = self._nodo_dal.get(cam_id)
        if dal:
            da = min(da, float(dal))
        return max(da, ora - float(self.cfg("retention_days", 7)) * 86400)

    def specchia_una(self, cam_id: str, nome: str = "") -> int:
        """Copia gli spezzoni del nodo che qui mancano. Restituisce quanti ne ha portati a casa.

        **Dal più recente al più vecchio**, e questo è il punto. La prima stesura partiva dal bordo
        vecchio della finestra e camminava in avanti, che sembra ordinato e invece è il verso
        sbagliato per due motivi che si sono visti sull'impianto di Marco la sera del 12/12/2026:

        * i minuti che valgono sono **quelli di adesso**. Il Raspberry lo rubano ora, non tre ore fa,
          e chi riguarda parte dall'ultima mezz'ora. Copiare prima il vecchio significa tenere sul
          Mac proprio la parte che non serve;
        * il bordo vecchio della finestra è **esattamente quello che il nodo sta cancellando**. Sulla
          microSD l'anello tiene 2 GB, cioè 3 ore e mezza, e MediaMTX cancella da sé i file più
          vecchi. Chiedendo quelli per primi si chiedono i soli che possono svanire a metà giro.

        Quella sera il registro diceva, per cinque giri di fila, «1 spezzoni copiati» e un 404 — il
        nodo ne aveva **172** e il Mac ne ha presi 2. Un errore fermava il giro intero, e l'errore era
        sempre lo stesso file appena cancellato.
        """
        ora = self.clock()
        # **La diretta ha la precedenza, e qui si decide chi tira.** Il 12/12 alle 22:55, sul
        # collegamento di Marco, questa copia ha fatto sparire la camera: appena riaperto Mirto la
        # memoria dei nomi era vuota, lo specchio si è trovato davanti 170 spezzoni da recuperare e
        # li ha tirati senza una pausa. Quel collegamento porta **un flusso solo** (116 KB/s
        # misurati, 90 ne costa uno), e il flusso se l'è preso la copia: «Camera Porta: impossibile
        # aprire la camera», ogni trenta secondi, per cinque minuti di fila.
        #
        # Il rimedio non è un acceleratore più piccolo: con un flusso solo disponibile, qualunque
        # limite lasci uno dei due a secco. È una precedenza, e ce l'ha **l'immagine che l'utente
        # sta guardando adesso** — non una copia di tre ore fa. Il fatto su cui si decide c'è già:
        # lo stato che la camera pubblica da sé.
        if self._specchio_riposo.get(cam_id, 0.0) > ora:
            return 0
        if not self.camera_in_linea(cam_id):
            self._cedi_il_passo(cam_id, "la camera non è in linea: prima la diretta")
            return 0
        # **Quello che è già stato preso si ricorda per nome.** Prima c'era un segno solo («ho tutto
        # fino a qui»), che funziona se si cammina in avanti e non funziona più andando a rovescio.
        # Il nome è esatto e non ha versi: serve a non riscaricare in eterno quello che `cleanup()`
        # ha appena potato, e a non richiedere mai più uno spezzone che sul nodo non c'è più.
        fatti = self._specchio_fatti.setdefault(cam_id, {})
        da = self._fin_dove_guardare(cam_id, ora)
        for n, fine in list(fatti.items()):
            if fine < da:
                del fatti[n]          # fuori dalla finestra: non lo chiederemo più comunque
        cartella = self.store.cam_dir(cam_id, nome or None)
        remoti = self.node_segments(cam_id, da, ora, cartella=cartella)
        if remoti is None:
            return 0  # nodo spento o irraggiungibile: si riprova al giro dopo, senza perdere niente
        # **Lo specchio riempie i buchi, non raddoppia il pieno.** I minuti che questo computer ha
        # gia' registrato per conto suo non si riscaricano: sarebbero due video della stessa ora, con
        # due nomi diversi, e in *Rivedi* si vedrebbero come due spezzoni sovrapposti. Cosi' invece
        # il mestiere dello specchio diventa esatto: **porta a casa i minuti che qui mancano** — e su
        # un collegamento che fa cadere la diretta ogni due minuti, quei minuti sono tanti.
        # La fine di uno spezzone locale la calcola lo store, e la tiene onesta da sé: non va mai
        # oltre la data di modifica del file. Perché quella difesa funzioni, i file che lo specchio
        # scarica devono portare la data del minuto che contengono — ci pensa `fetch`, e il perché
        # è scritto lì.
        locali = [(s.start, s.end, s.size) for s in self.store.segments(cam_id)]
        presi = 0
        fermati = FinoACheLaCameraVive(self, cam_id)
        for s in sorted(remoti, key=lambda x: x.start, reverse=True):
            if self._stop.is_set():
                break
            if not self.camera_in_linea(cam_id):
                self._cedi_il_passo(cam_id, "la camera è andata offline mentre copiavo")
                break
            # **Un giro non dura più di così.** Su un collegamento lento 172 file sono ore: l'elenco
            # invecchierebbe in mano, e si finirebbe a chiedere file cancellati nel frattempo mentre
            # le altre camere aspettano il loro turno. Si torna con un elenco fresco.
            if self.clock() - ora >= SPECCHIO_GIRO_MAX:
                break
            if s.name in fatti or s.end > ora - SPECCHIO_CHIUSO_DA:
                continue  # già nostro, oppure il nodo lo sta ancora scrivendo
            meta = (s.start + s.end) / 2
            # **«Ce l'abbiamo» vuol dire averlo intero.** Il 12/12, mentre il registratore del Mac
            # annaspava, al posto di minuti da 5,4 MB nascevano stracci da 137 KB: contarli come
            # «questo minuto c'è» lascerebbe un buco vero coperto da un file che non mostra niente.
            # Si guarda anche il peso, e si accetta solo chi ci somiglia.
            if any(a <= meta <= b and byte >= (s.size or 0) * SPECCHIO_ABBASTANZA
                   for a, b, byte in locali):
                fatti[s.name] = s.end      # quel minuto qui c'è già, registrato da noi, e per intero
                continue
            try:
                if s.path.exists() and s.path.stat().st_size == s.size:
                    fatti[s.name] = s.end   # c'era già sul disco: niente rete, e non lo si riguarda
                    continue
            except OSError:
                pass
            if not self._c_e_spazio():
                log.info("Specchio di %s in pausa: spazio quasi finito", cam_id)
                break
            try:
                cartella.mkdir(parents=True, exist_ok=True)
                scadenza = max(SPECCHIO_SCADENZA_MINIMA, (s.size or 0) / 1024 / SPECCHIO_MIN_KBS)
                self.fetch(cam_id, s, stop=fermati, attesa=SPECCHIO_ATTESA, scade_dopo=scadenza)
            except Exception as exc:  # noqa: BLE001  (nodo che cade a metà, collegamento che singhiozza)
                if fermati.ceduto:
                    # La camera è caduta mentre scaricavo, e il file è stato mollato a metà: il pezzo
                    # scaricato è rimasto nel temporaneo e l'archivio è pulito.
                    self._cedi_il_passo(cam_id, "la camera è andata offline a metà spezzone")
                    break
                if spezzone_troppo_lento(exc):
                    a_vuoto = self._specchio_a_vuoto.get(cam_id, 0) + 1 if not presi else 1
                    self._specchio_a_vuoto[cam_id] = a_vuoto
                    if a_vuoto >= SPECCHIO_RESE_PRIMA_DI_FERMARSI:
                        self._specchio_riposo[cam_id] = ora + SPECCHIO_RIPOSO_LUNGO
                        log.warning("Specchio di %s: questo collegamento non regge la seconda copia "
                                    "(%d giri di fila a mani vuote). Mi fermo per mezz'ora.", cam_id, a_vuoto)
                    else:
                        self._cedi_il_passo(cam_id, f"lo spezzone non arriva ({exc})")
                    break
                if spezzone_svanito(exc):
                    # Il nodo dice «questo file non ce l'ho»: non è un collegamento che annaspa, è un
                    # minuto che l'anello ha cancellato. Non tornerà: si segna come fatto e si va
                    # avanti con gli altri 171.
                    fatti[s.name] = s.end
                    log.info("Spezzone %s non è più sul nodo: lo salto", s.name)
                    continue
                log.info("Spezzone %s del nodo non copiato: %s", s.name, exc)
                break  # si molla il giro: su un collegamento che fatica insistere peggiora le cose
            fatti[s.name] = s.end
            presi += 1
            self._specchio_a_vuoto[cam_id] = 0   # ha portato a casa qualcosa: non e' un collegamento morto
        return presi

    def un_giro_di_specchio(self) -> int:
        quanti = 0
        for cid, nome in self._camere_da_specchiare():
            if self._stop.is_set():
                break
            try:
                quanti += self.specchia_una(cid, nome)
            except Exception:
                log.exception("Errore copiando gli spezzoni di %s", cid)
        return quanti

    def _specchio(self) -> None:
        while not self._stop.is_set():
            try:
                presi = self.un_giro_di_specchio()
                if presi:
                    log.info("Specchio: %d spezzoni copiati dai nodi", presi)
            except Exception:
                log.exception("Errore nella copia degli spezzoni dai nodi")
            self._stop.wait(SPECCHIO_OGNI)

    def _prune_node_cache(self) -> None:
        base = self.root / ".node-cache"
        if not base.is_dir():
            return
        files = sorted((p for p in base.rglob("*.mp4") if p.is_file()), key=lambda p: p.stat().st_mtime)
        total = sum(p.stat().st_size for p in files)
        now = time.time()
        for p in files:
            try:
                st = p.stat()
                if total > NODE_CACHE_BYTES or now - st.st_mtime > NODE_CACHE_SECONDS:
                    p.unlink()
                    total -= st.st_size
            except OSError:
                continue

