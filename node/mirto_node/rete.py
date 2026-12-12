# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Com'è attaccato alla rete il nodo: cavo o Wi-Fi, e quanto arriva.

Serve a Mirto per una domanda sola, ma è la prima che si fa quando un nodo smette di rispondere: **da
dove arrivava?** Un nodo sul cavo che non risponde è un nodo spento o un cavo staccato. Un nodo in Wi-Fi
che non risponde, nove volte su dieci, è un nodo messo troppo lontano — e il segnale lo dice *prima* che
succeda, che è l'unico momento in cui l'informazione serve ancora a qualcosa.

Si legge dai file di sistema invece di chiederlo a un programma: ``/sys/class/net`` dice quali schede ci
sono, quali sono wireless e quali sono su, ``/proc/net/wireless`` dice la qualità del collegamento.
Nessun processo da avviare, quindi lo stato del nodo non può restare appeso per colpa della rete — e lo
stato lo chiede Mirto a ogni battito. Il nome della rete Wi-Fi è l'unica cosa che i file non hanno:
per quello c'è ``iwgetid``, chiamato **solo** se una scheda wireless è davvero su.

Quando ci sono sia il cavo che il Wi-Fi, il traffico passa dal cavo: si dice «cavo», e il Wi-Fi si
segna come riserva. È la situazione di chi sta impostando il Wi-Fi dal pannello col cavo ancora
attaccato, ed è giusto che si veda che la riserva c'è.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

SCHEDE = Path("/sys/class/net")
WIRELESS = Path("/proc/net/wireless")

# Il ritardo verso il router, misurato dalla guardia (`rete.sh`) una volta al minuto e lasciato qui.
#
# **Si legge, non si misura.** Questo modulo esiste per rispondere a Mirto a ogni battito senza poter
# restare appeso per colpa della rete, e un ping dentro lo stato sarebbe proprio quello: cinque secondi
# di stato fermo ogni volta che il collegamento è in difficoltà, cioè l'unico momento in cui lo stato
# serve. La guardia il ping lo fa già per decidere se salire la scala — rifarlo qui vorrebbe dire due
# posti che misurano la stessa cosa, e due posti che dicono la stessa cosa non vanno mai d'accordo.
#
# L'età del file conta quanto il numero che c'è dentro. Se la guardia è spenta o morta, qui resta
# l'ultimo numero che ha scritto, e un «3 ms» di tre ore fa è peggio di nessun numero: si risponde
# «non lo so», che è la verità.
RITARDO = Path("/run/mirto-rete-ritardo")
RITARDO_SCADE = 300    # secondi: cinque battiti mancati e il numero non vale più

# Gli altri fatti della radio, scritti dalla stessa guardia e letti allo stesso modo.
#
# **Perché servono fuori dal nodo.** Il 12/12 la banda è stata il legame più forte di tutta la
# giornata — tutti i 184 buchi sui 2,4 GHz, **zero** sui 5 — e l'8/12 il Mac era finito da sé sulla
# radio di un ripetitore: stesso nome di rete, un'altra antenna, e un salto fra le due spiegherebbe
# venti minuti di buco restando invisibile. Chi guardava Mirto vedeva «Wi-Fi · 47 %», cioè né l'una
# né l'altra cosa. Il BSSID dice *quale* antenna, la frequenza dice *quale banda*.
RADIO = Path("/run/mirto-rete-radio")

# Da MHz a banda, in un posto solo: 2437 → «2,4 GHz», 5560 → «5 GHz», 6215 → «6 GHz».
BANDE = ((2400, 2500, "2,4 GHz"), (5000, 5900, "5 GHz"), (5925, 7125, "6 GHz"))

# Schede che non sono «la rete di casa»: il loopback e i ponti che si tirano su da sé (Docker, VPN,
# reti virtuali). Dire «sei su wg0» a chi cerca il nodo non aiuta nessuno.
FINTE = ("lo", "docker", "veth", "br-", "virbr", "tailscale", "wg", "zt", "tun", "tap", "ap0")

PIENO = 70.0           # il massimo della colonna «link» di /proc/net/wireless, da cui la percentuale


def _vera(nome: str) -> bool:
    return bool(nome) and not nome.startswith(FINTE)


def schede_da_sistema(radice: Path | None = None) -> list[dict]:
    """Le schede di rete vere: ``[{"nome", "su", "wireless"}]``, in ordine di nome.

    «su» è ``operstate`` a *up*: una scheda con il cavo staccato resta lì, scritta *down*, e non deve
    far dire che il nodo è sul cavo.
    """
    radice = radice or SCHEDE
    trovate = []
    try:
        voci = sorted(p for p in radice.iterdir() if _vera(p.name))
    except OSError:
        return []
    for scheda in voci:
        try:
            su = (scheda / "operstate").read_text().strip() == "up"
        except OSError:
            su = False
        trovate.append({"nome": scheda.name, "su": su,
                        "wireless": (scheda / "wireless").exists() or (scheda / "phy80211").exists()})
    return trovate


def segnale_da_proc(testo: str) -> dict[str, int]:
    """``/proc/net/wireless`` → ``{scheda: percentuale}``.

    La colonna che conta è *link*, da 0 a 70: è quella che i programmi mostrano come «qualità». Le due
    righe di intestazione non hanno i due punti dopo il nome della scheda, e così si saltano.
    """
    fuori: dict[str, int] = {}
    for riga in (testo or "").splitlines():
        if ":" not in riga:
            continue
        nome, _, resto = riga.partition(":")
        nome = nome.strip()
        pezzi = resto.split()
        if not _vera(nome) or len(pezzi) < 2:
            continue
        try:
            link = float(pezzi[1].rstrip("."))
        except ValueError:
            continue
        fuori[nome] = max(0, min(100, round(link * 100 / PIENO)))
    return fuori


def come_e_attaccato(schede: list[dict], segnali: dict[str, int] | None = None,
                     nome_rete: str = "") -> dict:
    """Cavo o Wi-Fi, e quale delle due regge il traffico quando ci sono entrambe.

    ``{"tipo": "cavo"|"wifi"|"", "scheda", "rete", "segnale", "riserva"}``. ``tipo`` vuoto vuol dire che
    nessuna scheda è su: succede davvero, per mezzo secondo, mentre il Wi-Fi sale dopo un riavvio.
    """
    segnali = segnali or {}
    su = [s for s in (schede or []) if s.get("su")]
    cavo = next((s for s in su if not s.get("wireless")), None)
    wifi = next((s for s in su if s.get("wireless")), None)
    if cavo is not None:
        return {"tipo": "cavo", "scheda": cavo["nome"], "rete": "", "segnale": None,
                "riserva": "wifi" if wifi is not None else ""}
    if wifi is not None:
        return {"tipo": "wifi", "scheda": wifi["nome"], "rete": nome_rete,
                "segnale": segnali.get(wifi["nome"]), "riserva": ""}
    return {"tipo": "", "scheda": "", "rete": "", "segnale": None, "riserva": ""}


# Da qui in su il collegamento c'è ma non regge un video: Mirto apre il flusso, aspetta qualche secondo,
# non arriva un fotogramma e chiude. È una soglia per *colorare una frase* a chi legge `stato`, non per
# decidere un rimedio: a una latenza così non c'è riavvio che serva, si sposta il nodo o si mette il cavo.
LENTO = 800


def _quanto_ritarda(rete: dict) -> str:
    """«· router a 2964 ms (troppo lento per il video)», o niente se il numero non c'è."""
    ms = rete.get("ritardo")
    if ms is None:
        return ""
    return f" · router a {int(ms)} ms" + (" (troppo lento per il video)" if int(ms) >= LENTO else "")


def in_parole(rete: dict) -> str:
    """«cavo (eth0)», «Wi-Fi «CasaMia» · 68 % (wlan0)»: per il comando ``stato``, letto da una persona."""
    rete = dict(rete or {})
    tipo, scheda = str(rete.get("tipo") or ""), str(rete.get("scheda") or "")
    dove = f" ({scheda})" if scheda else ""
    if tipo == "cavo":
        riserva = " · Wi-Fi di riserva" if rete.get("riserva") == "wifi" else ""
        return f"cavo{dove}{riserva}{_quanto_ritarda(rete)}"
    if tipo != "wifi":
        return "nessuna scheda di rete è su"
    pezzi = [f"Wi-Fi «{rete['rete']}»" if rete.get("rete") else "Wi-Fi"]
    if rete.get("banda"):
        pezzi.append(str(rete["banda"]))
    if rete.get("segnale") is not None:
        pezzi.append(f"{int(rete['segnale'])} %" + ("  (debole: spostalo)" if int(rete["segnale"]) < 40 else ""))
    if rete.get("snr") is not None:
        pezzi.append(f"SNR {int(rete['snr'])} dB")
    return " · ".join(pezzi) + dove + _quanto_ritarda(rete)


def ritardo_al_router(percorso: Path | None = None, adesso: float | None = None) -> int | None:
    """Quanti millisecondi ci mette il router a rispondere, o ``None`` se non si sa.

    Il 12/12/2026 un router che rispondeva in **tre secondi** ha tenuto una camera offline per una
    giornata, e nessuno dei due lati lo sapeva: il nodo scriveva «il router non risponde» (la sua
    pazienza era di due secondi) e Mirto diceva «nessuna immagine». Due sintomi veri e una causa
    invisibile, perché il numero non usciva da nessuna parte. Questo è il numero.

    Non solleva mai, e in caso di dubbio dice ``None``: un ritardo inventato manderebbe un avviso
    sbagliato a chi sta in casa, che è peggio di nessun avviso.
    """
    percorso = percorso or RITARDO
    try:
        testo = percorso.read_text(encoding="utf-8").strip()
        eta = (adesso if adesso is not None else time.time()) - percorso.stat().st_mtime
    except (OSError, ValueError):
        return None
    if eta > RITARDO_SCADE or eta < -RITARDO_SCADE:
        return None
    try:
        return max(0, int(testo))
    except ValueError:
        return None


def banda_di(mhz) -> str:
    """«2,4 GHz» / «5 GHz» / «6 GHz» da una frequenza in MHz, o "" se non si sa."""
    try:
        f = int(float(mhz))
    except (TypeError, ValueError):
        return ""
    return next((nome for da, a, nome in BANDE if da <= f <= a), "")


def radio_dal_battito(percorso: Path | None = None, adesso: float | None = None) -> dict:
    """I fatti della radio che la guardia ha appena misurato: ``{bssid, freq, banda, rumore, snr}``.

    **Si leggono, non si misurano**, per la stessa ragione del ritardo: questo modulo risponde a
    Mirto a ogni battito e non può restare appeso dietro un comando. La guardia quei numeri li ha
    già in mano — li usa per decidere se salire la scala dei rimedi — e li lascia lì.

    Un file vecchio vale meno di nessun file: scaduto, si risponde ``{}``. E «-» vuol dire «non lo
    so», che non è zero: la radio Broadcom del Raspberry, per esempio, non riporta il rumore.
    """
    percorso = percorso or RADIO
    fuori: dict = {}
    try:
        testo = percorso.read_text(encoding="utf-8")
        eta = (adesso if adesso is not None else time.time()) - percorso.stat().st_mtime
    except (OSError, ValueError):
        return {}
    if eta > RITARDO_SCADE or eta < -RITARDO_SCADE:
        return {}
    for riga in testo.splitlines():
        chiave, _, valore = riga.partition("=")
        chiave, valore = chiave.strip(), valore.strip()
        if not chiave or valore in ("", "-"):
            continue
        # **`segnale` no: lo stesso nome per due unità diverse.** Il 12/12 alle 21:09, sul nodo di
        # Marco, la riga diceva «Wi-Fi «Vodafone» · 2,4 GHz · **-73 %** (debole: spostalo)»: la
        # percentuale di `/proc/net/wireless` (0-100) sovrascritta dai dBm della guardia. Perfino
        # l'avviso «debole» era scattato per il motivo sbagliato, perché -73 è minore di 40. Due
        # posti che dicono la stessa cosa non vanno mai d'accordo: qui erano due **misure** diverse
        # con un nome solo, che è peggio. I dBm viaggiano col loro nome.
        if chiave == "segnale":
            chiave = "segnale_dbm"
        if chiave in ("freq", "rumore", "snr", "segnale_dbm"):
            try:
                fuori[chiave] = int(float(valore))
            except ValueError:
                continue
        elif chiave == "bssid":
            fuori[chiave] = valore
    banda = banda_di(fuori.get("freq"))
    if banda:
        fuori["banda"] = banda
    return fuori


def _nome_rete(scheda: str) -> str:
    """Il nome della rete Wi-Fi. Un processo piccolo, chiamato solo quando c'è un Wi-Fi su."""
    try:
        res = subprocess.run(["iwgetid", "-r", scheda], capture_output=True, text=True, timeout=3)
        return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def stato_rete(radice: Path | None = None, wireless: Path | None = None, nome_rete=None,
               ritardo: Path | None = None, radio: Path | None = None) -> dict:
    """Com'è attaccato il nodo, pronto da mettere nello stato. Non solleva mai: al peggio dice "" .

    Il ritardo verso il router viaggia qui dentro perché è la stessa domanda — «da dove arrivava?» —
    vista dall'altro lato: il tipo e il segnale dicono *com'è attaccato*, il ritardo dice *se regge*.
    Il 12/12 un segnale ottimo e tre secondi di ritardo stavano nello stesso minuto, e chi guardava
    solo il segnale non poteva capirlo.
    """
    try:
        schede = schede_da_sistema(radice)
        try:
            segnali = segnale_da_proc((wireless or WIRELESS).read_text())
        except OSError:
            segnali = {}
        prima = come_e_attaccato(schede, segnali)
        if prima["tipo"] == "wifi":
            cerca = nome_rete or _nome_rete
            prima = come_e_attaccato(schede, segnali, cerca(prima["scheda"]))
        prima["ritardo"] = ritardo_al_router(ritardo)
        # I fatti della radio solo per un nodo in Wi-Fi: su un nodo sul cavo la guardia potrebbe
        # averli lasciati da prima, e dire «5 GHz» di un collegamento che passa dal cavo sarebbe una
        # bugia precisa — il tipo di bugia che manda a cercare nel posto sbagliato.
        if prima.get("tipo") == "wifi":
            prima.update(radio_dal_battito(radio))
        return prima
    except Exception:  # noqa: BLE001
        return {"tipo": "", "scheda": "", "rete": "", "segnale": None, "riserva": "", "ritardo": None}
