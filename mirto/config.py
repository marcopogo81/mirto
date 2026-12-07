# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Configurazione di Mirto.

La configurazione è un file YAML leggibile nella cartella di configurazione
dell'utente. Le credenziali NON stanno qui: sono nel portachiavi del sistema
(vedi ``mirto.secrets``).
"""

from __future__ import annotations

import copy
import logging
import os
import threading
from pathlib import Path
from typing import Any

import yaml
from platformdirs import user_config_dir, user_data_dir

from . import APP_NAME, NOME_DI_PRIMA

log = logging.getLogger(__name__)

DEFAULTS: dict[str, Any] = {
    "general": {
        "retention_days": 30,          # giorni di conservazione di foto ed eventi
        "prevent_sleep": True,         # impedisce la sospensione del computer
        "language": "auto",            # lingua di interfaccia e messaggi: auto (del sistema), it, en
        "legal_notice": 0,             # versione delle condizioni d'uso accettate (vedi gui/legal_ui.py)
        "legal_accepted_at": "",       # quando sono state accettate
    },
    "telemetry": {
        "stats": None,                 # statistiche anonime: None = non ancora chiesto, True, False (vedi telemetry.py)
        "install_id": "",              # ID casuale dell'installazione (solo con il sì; azzerabile)
        "update_check": True,          # chiede una volta al giorno qual è l'ultima versione (non invia dati)
        "endpoint": "",                # server delle statistiche (vuoto = quello di Mirto)
        "last_sent": 0,
        "declined_pending": False,     # il "no" anonimo deve ancora partire
        "notified_version": "",        # ultima versione nuova già segnalata
        "forget_ids": [],              # ID da cancellare dal server (consenso ritirato o ID rinnovato)
    },
    "cameras": {
        "auto_discover": True,         # aggiunge da sola le camere locali trovate
        "rescan_seconds": 3,           # ogni quanto controllare collegamenti/scollegamenti
        "overrides": {},               # per ID stabile: name, enabled, ignore_zones, motion_sensitivity
        "network": [],                 # [{id, name, url, mdns?}] camere RTSP/HTTP (mdns = annuncio Bonjour)
        "network_discover": True,      # cerca le camere che si annunciano in rete (mDNS _rtsp._tcp)
        "hidden_found": [],            # camere trovate in rete che l'utente ha nascosto (nome del servizio)
        "dark_told": [],               # camere a cui si è già detto «immagine scura»: non si ripete ogni notte
    },
    "detection": {
        "analysis_fps": 5,             # frame analizzati al secondo per camera
        "motion_min_area": 0.01,       # frazione minima dell'immagine che deve cambiare
        "model": "yolox_nano",         # yolox_nano (veloce) o yolox_s (più preciso)
        "person_threshold": 0.40,      # "c'è il dubbio che sia una persona"
        "watch": ["person"],           # categorie sorvegliate (chiavi COCO: person, car, dog, cat…)
        "object_threshold": 0.50,      # confidenza minima per animali, veicoli e oggetti
        "confirm_frames": 2,           # persona in almeno N frame...
        "window_frames": 5,            # ...su questi ultimi M frame
        "dark_threshold": 25,          # luminosità media sotto cui avvisare "immagine troppo scura"
        "bird_species": True,          # per gli uccelli, riconosce anche il gruppo (piccioni, corvidi…)
        "species_threshold": 0.35,     # probabilità minima del gruppo di uccelli
    },
    "audio": {
        "mac_mic": False,              # microfono del computer: si accende nella home, «Camere e microfoni»
        "node_mics": True,             # ascolta i microfoni dei nodi che ne hanno uno
        "mac_camera": "",              # camera da fotografare quando il Mac sente qualcosa (vuoto = la prima)
        # **Qui non ci sono più `watch` e `always_notify`,** e il motivo va scritto perché la
        # tentazione di rimetterle è forte. Erano le dieci spunte dei suoni, e il 6/12 sono diventate
        # azioni; le chiavi erano rimaste qui come «seme» degli avvisi di serie, da convertire al
        # primo avvio e poi cancellare. Ma `get` non distingue «non c'è» da «c'è il valore di serie»:
        # i predefiniti si rifondono col file a ogni lettura, quindi `dimentica` le toglieva dal file
        # e la lettura dopo le ritrovava. La conversione ripartiva a **ogni** avvio: il 7/12 la
        # configurazione di casa aveva otto avvisi dei suoni invece di due, «(2)», «(3)», «(4)».
        # Un valore di serie non può essere il seme di una conversione: non c'è modo di finirla.
        # Chi ha ancora quelle chiavi nel proprio file le converte una volta e non le rivede;
        # un'installazione nuova non ha avvisi dei suoni accesi, e li trova tutti e dieci nella
        # libreria delle azioni, a un clic.
        "thresholds": {},              # soglie per tipo di suono, es. {"dog": 0.5}
        "cooldown_seconds": 120,       # pausa tra due avvisi dello stesso suono dalla stessa sorgente
    },
    "recording": {
        "enabled": True,               # registrazione video (NVR)
        "mode": "events",              # di serie per ogni camera: off, events (clip degli eventi), continuous
        "cameras": {},                 # modalità per camera: {ID: "off" | "events" | "continuous"}
        "armed_only": {},              # per camera: {ID: true} = registra solo con la protezione attiva
        "folder": "",                  # cartella delle registrazioni (vuoto = <dati di Mirto>/recordings)
        "retention_days": 7,           # giorni di registrazione continua conservati
        "max_gb": 0,                   # spazio massimo in GB (0 = max_disk_fraction dello spazio disponibile)
        "max_disk_fraction": 0.5,      # al massimo metà dello spazio disponibile
        "min_free_gb": 2,              # spazio libero sotto cui si cancella o si sospende
        "pre_seconds": 10,             # secondi prima dell'evento nella clip
        "post_seconds": 20,            # secondi dopo l'evento nella clip
        "segment_seconds": 60,         # lunghezza degli spezzoni
        "local_fps": 10,               # fotogrammi al secondo registrati per le camere locali
        "local_max_width": 1280,       # larghezza massima registrata per le camere locali
        "ffmpeg": "",                  # percorso di ffmpeg (vuoto = quello incluso o del sistema)
        "encoder": "",                 # codificatore preferito (vuoto = il migliore disponibile)
        "telegram_clip": True,         # manda la clip dell'evento su Telegram dopo la foto
    },
    "presence": {
        "enabled": False,              # presenza dai telefoni sul Wi-Fi di casa
        "devices": [],                 # [{name, mac}] telefoni delle persone di casa
        "away_minutes": 15,            # "fuori" se il telefono non risponde da tanti minuti
        "arm_when_all_away": True,     # attiva la protezione quando escono tutti
        "disarm_on_arrival": True,     # la disattiva quando rientra qualcuno
        "interval_seconds": 60,        # ogni quanto controllare
    },
    "smarthome": {
        "enabled": False,              # la domotica di casa, vista attraverso un broker MQTT
        "host": "",                    # indirizzo del broker (cercato in rete o scritto a mano)
        "port": 1883,
        "username": "",                # la password sta nel portachiavi, mai qui
        "tls": False,
        # I dispositivi presi a orecchio: quelli che non si annunciano e non parlano nessuna lingua
        # nota. Gli altri non si ricordano, perché si rifanno vedere da soli a ogni avvio.
        "adopted": [],                 # [{topic, name, command_topic}]
        # Mirto che **si racconta** sul broker: eventi, protezione, stato per camera (passo 5).
        # Spento, e non per prudenza generica: `PRIVACY.md` il 17/11 ha scritto, in due lingue, che
        # se una versione futura avesse pubblicato qualcosa di suo sarebbe stato spento finché non lo
        # accendi tu. Questa riga è quella promessa.
        "publish": False,
        # Le istantanee sono un **secondo** interruttore, anche lui spento: un JPEG su
        # `mirto/<camera>/snapshot` è un fotogramma di casa su una bacheca condivisa, e lo vede
        # qualunque cosa sia attaccata al broker. Chi accende «raccontami» non ha chiesto questo.
        "publish_snapshots": False,
        "prefix": "mirto",             # su un broker di casa può esserci già qualcosa che si chiama così
        # Per quanto una camera resta «sta vedendo qualcosa» dopo un evento. Uno stato ritenuto non
        # si spegne da sé: a zero resta accesa finché non arriva altro, ed è una scelta, non un
        # difetto — ma non è quella di serie, perché mentirebbe tutta la notte.
        "camera_state_seconds": 30,
    },
    # Cosa abbiamo già detto a Home Assistant. **Non sono preferenze: sono memoria**, e servono a
    # sapere cosa andare a cancellare il giorno che si spegne il racconto — senza, resterebbero
    # sensori orfani in Home Assistant, grigi e non cancellabili dalla sua interfaccia.
    #
    # Sta in un blocco **suo** e non dentro `smarthome`, e non è un vezzo: la finestra delle
    # impostazioni salva scrivendo `smarthome` **tutto intero** da quello che si vede sullo schermo
    # (tre punti lo fanno), e quello che non si vede sullo schermo non ci sopravvive. Tenendo la
    # memoria là dentro, salvare le impostazioni la cancellava: al primo salvataggio Mirto si
    # dimenticava cosa aveva pubblicato, e spegnendo il racconto lasciava indietro i sensori di tutte
    # le camere. Trovato il 17/11 da una prova sul broker vero, non dalla lettura del codice.
    "homeassistant": {
        "published": False,
        "cameras": [],                 # [[id, nome], …] come erano quando le abbiamo pubblicate
    },
    "notifications": {
        "cooldown_seconds": 120,       # pausa minima tra due avvisi della stessa camera
        "telegram": {
            "enabled": False,
            "chat_id": "",             # ID del gruppo "Mirto Admin" (supergruppo, es. -100123...)
            "allowed_user_ids": [],    # utenti autorizzati ai comandi e ai pulsanti
        },
        "email": {
            "enabled": False,
            "provider": "gmail",
            "host": "",
            "port": 0,
            "security": "",            # "ssl" o "starttls"; vuoto = dal preset
            "username": "",
            "sender": "",
            "recipients": [],          # indirizzi Mirto Admin
        },
        "sms": {
            "enabled": False,
            "provider": "http",        # http | twilio | email2sms
            "mode": "always",          # always | fallback (solo se Telegram fallisce)
            "daily_limit": 20,
            "recipients": [],          # numeri in formato internazionale (+39...)
            "http": {
                "url": "",
                "method": "POST",
                "headers": {},
                "body": "",
                "content_type": "application/json",
                "success_status": [200, 201, 202],
                "success_contains": "",
            },
            "twilio": {"account_sid": "", "from_number": ""},
            "email2sms": {"address_template": "{numero}@provider.example"},
        },
    },
    "schedule": {
        "enabled": True,               # programmazione automatica attiva?
        "rules": [],                   # [{nome, azione: inserisci|disinserisci, ora: "HH:MM", giorni: [lun..dom], dal, al, attiva}]
    },
    "actions": {
        "armed": False,                # sistema inserito?
        "person_threshold": 0.60,      # soglia più alta delle notifiche
        "confirm_frames": 3,
        "window_frames": 5,
        "heartbeat_seconds": 60,
        "nodes": [],                   # [{id, name, url}] — certificato in nodes/<id>.pem, chiave nel portachiavi
        "items": [],                   # azioni configurate (vedi actions.engine.ActionSpec)
    },
}


# NOME_DI_PRIMA sta in mirto/__init__.py: lo guardano anche le credenziali.


def ambiente(nome: str) -> str | None:
    """Legge ``MIRTO_<nome>``, e se non c'e' accetta ancora il vecchio ``MYHOUSE_<nome>``.

    Chi usava il programma prima del cambio di nome ha quelle variabili scritte nei propri
    appunti e nei propri script. Farle smettere di funzionare in silenzio vuol dire farlo
    girare su una cartella vuota senza capire perche': meglio accettarle ancora e dirlo nel
    registro, cosi' si aggiornano quando si vogliono aggiornare.
    """
    if (v := os.environ.get(f"MIRTO_{nome}")):
        return v
    if (v := os.environ.get(f"MYHOUSE_{nome}")):
        log.warning("MYHOUSE_%s e' il nome di prima: ora si chiama MIRTO_%s (per ora vale ancora)",
                    nome, nome)
        return v
    return None


def _eredita(nuova: Path, vecchia: Path) -> Path:
    """Porta nella cartella nuova quel che c'era in quella del nome vecchio.

    Il programma si chiamava MyHouse, e la sua configurazione sta in una cartella con quel
    nome. Senza questo, al primo avvio dopo il cambio di nome uno ritrova il programma come
    appena installato — niente camere, niente nodi, nessun amministratore — con i suoi dati
    ancora sul disco, ma in un posto dove nessuno li cerca piu'.

    Si **sposta**, non si copia: due cartelle vive con la stessa configurazione sono una
    trappola, ne modifichi una e il programma legge l'altra. E si sposta una volta sola: se
    la cartella nuova esiste ed e' abitata, quella e' quella buona e la vecchia non si tocca.

    Se lo spostamento non riesce (permessi, cartella aperta da qualcun altro) non si muore:
    si scrive nel registro e si parte con la cartella nuova vuota. Un avvio che non parte e'
    peggio di una configurazione da rifare.
    """
    try:
        if nuova.is_dir() and any(nuova.iterdir()):
            return nuova
        if vecchia.is_dir() and any(vecchia.iterdir()):
            nuova.parent.mkdir(parents=True, exist_ok=True)
            if nuova.is_dir():
                nuova.rmdir()          # e' vuota: l'abbiamo appena guardata
            vecchia.rename(nuova)
            log.info("Cartella «%s» ereditata da «%s» (il programma si chiamava %s)",
                     nuova, vecchia, NOME_DI_PRIMA)
    except OSError as exc:
        log.warning("Non sono riuscito a ereditare «%s»: %s", vecchia, exc)
    return nuova


def config_dir() -> Path:
    override = ambiente("CONFIG_DIR")
    if override:
        p = Path(override)
    else:
        p = _eredita(Path(user_config_dir(APP_NAME, appauthor=False)),
                     Path(user_config_dir(NOME_DI_PRIMA, appauthor=False)))
    p.mkdir(parents=True, exist_ok=True)
    return p


def data_dir() -> Path:
    override = ambiente("DATA_DIR")
    if override:
        p = Path(override)
    else:
        p = _eredita(Path(user_data_dir(APP_NAME, appauthor=False)),
                     Path(user_data_dir(NOME_DI_PRIMA, appauthor=False)))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Config:
    """Configurazione con valori di default, salvataggio atomico e accesso per percorso."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else config_dir() / "config.yaml"
        self._lock = threading.RLock()
        self.data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load_warning = ""   # perché si è ripartiti dai predefiniti: l'interfaccia lo mostra
        self.load()

    def load(self) -> None:
        """Legge la configurazione; se è rovinata riparte dai predefiniti **dicendolo**.

        Prima un file YAML non valido alzava l'eccezione fin dentro l'avvio: per chi usa il
        programma era «Mirto non si apre», senza una parola sul perché. Succede a chi apre il
        file a mano, e succede se il disco si riempie durante un salvataggio. Il file rovinato non
        si cancella — dentro ci sono le camere e gli orari di una casa — si mette da parte con
        «.rotto», così si può recuperare a mano. Illeggibile per i permessi è un caso diverso: lì
        il file è valido e spostarlo sarebbe un danno, quindi si avvisa e non si tocca (Q-06).
        """
        with self._lock:
            self.load_warning = ""
            if not self.path.exists():
                self.data = copy.deepcopy(DEFAULTS)
                return
            try:
                testo = self.path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                self.data = copy.deepcopy(DEFAULTS)
                self.load_warning = f"configurazione illeggibile ({exc}): avvio con le impostazioni predefinite"
                log.error("Configurazione %s illeggibile: %s", self.path, exc)
                return
            try:
                raw = yaml.safe_load(testo) or {}
                if not isinstance(raw, dict):
                    raise yaml.YAMLError("il file non contiene impostazioni")
            except yaml.YAMLError as exc:
                self.data = copy.deepcopy(DEFAULTS)
                da_parte = self._metti_da_parte()
                self.load_warning = (f"configurazione rovinata ({exc}): avvio con le impostazioni "
                                     f"predefinite" + (f"; il file di prima è in {da_parte.name}" if da_parte else ""))
                log.error("Configurazione %s rovinata: %s", self.path, exc)
                return
            self.data = _deep_merge(DEFAULTS, raw)

    def _metti_da_parte(self) -> Path | None:
        """Sposta la configurazione rovinata in «config.yaml.rotto». None se non si riesce."""
        destinazione = self.path.with_suffix(self.path.suffix + ".rotto")
        try:
            self.path.replace(destinazione)
        except OSError as exc:
            log.error("Configurazione rovinata non spostabile in %s: %s", destinazione, exc)
            return None
        return destinazione

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(yaml.safe_dump(self.data, allow_unicode=True, sort_keys=False), encoding="utf-8")
            try:  # solo per l'utente: la configurazione dice dove sono le camere e com'è fatta la casa
                os.chmod(tmp, 0o600)
            except OSError as exc:  # pragma: no cover - Windows e filesystem senza permessi
                log.debug("Permessi della configurazione non impostati: %s", exc)
            os.replace(tmp, self.path)

    def get(self, dotted: str, default: Any = None) -> Any:
        with self._lock:
            node: Any = self.data
            for part in dotted.split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return copy.deepcopy(node)

    def set(self, dotted: str, value: Any) -> None:
        with self._lock:
            parts = dotted.split(".")
            node = self.data
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = copy.deepcopy(value)

    def dimentica(self, dotted: str) -> bool:
        """Toglie una chiave, se c'è. ``True`` se c'era davvero.

        Serve alle conversioni, ed è l'unico modo onesto di finirne una: una chiave che non si legge
        più ma resta scritta nel file è una seconda verità che aspetta qualcuno che la rilegga —
        e nel frattempo chi apre il file non sa quale delle due vale. Scriverci ``None`` o una lista
        vuota non è la stessa cosa: quello è un valore, e un valore si può leggere.

        **Attenzione alle chiavi che stanno anche in ``DEFAULTS``: tornano al prossimo avvio**, perché
        i valori di serie si fondono col file a ogni lettura. Quindi una conversione che usa questa
        funzione deve **anche togliere la chiave da ``DEFAULTS``**, e non c'è una seconda strada: fino
        al 7/12 qui c'era scritto che si poteva lasciarla là «di proposito, come un seme», ed è
        esattamente così che la conversione delle spunte dei suoni è ripartita a ogni avvio per
        quattro avvii di fila, lasciando otto azioni dove dovevano essere due.
        """
        with self._lock:
            parts = dotted.split(".")
            node: Any = self.data
            for part in parts[:-1]:
                if not isinstance(node, dict) or part not in node:
                    return False
                node = node[part]
            if not isinstance(node, dict) or parts[-1] not in node:
                return False
            del node[parts[-1]]
            return True
