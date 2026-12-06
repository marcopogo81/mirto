# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""La scheda delle azioni: l'elenco di tutte, e la libreria aggregata.

Fino al 24/10 le azioni vivevano dentro la pagina di **un** nodo, ultimo residuo di quando un'azione
era «una cosa che fa un nodo». Dopo il passaggio dall'azione al blocco quella parentela non esiste
più: un'azione può accendere una luce all'ingresso e far suonare il garage, e chiederle a quale dei
due appartiene non ha una risposta.

Qui dentro non c'è niente di Qt: si decide **cosa** mostrare — quali righe, con quali parole, e quali
voci della libreria sono la stessa cosa vista da due nodi — e la finestra si limita a disegnarlo.
"""

from __future__ import annotations

from ..i18n import _, questo_computer
from .blocchi import QUESTO_COMPUTER, dispositivi_di, dispositivo_di
from .presets import describe_action, tipologia_di


def nomi_dispositivi(nodi: list[dict]) -> dict[str, str]:
    """``{"nodo:ingresso": "Ingresso"}``: come si chiamano i dispositivi per chi guarda.

    Dentro c'è anche **questo computer**, da quando un'azione può farsi qui invece che su un nodo:
    senza, la colonna «Dove» di un avviso scriveva `computer:questo`, cioè un identificativo in
    faccia a chi stava leggendo un elenco.
    """
    fuori = {"nodo:" + str(n.get("id")): str(n.get("name") or n.get("id")) for n in (nodi or [])}
    fuori[QUESTO_COMPUTER] = _("Questo {computer}", computer=questo_computer())
    return fuori


def nome_dispositivo(d: str, nomi: dict) -> str:
    """Come si chiama, per chi guarda, il dispositivo scritto ``d``.

    Un identificativo **senza** prefisso è un nodo, come dice `dispositivo_di` dal 23/10: le voci
    della libreria portano gli id dei nodi nudi, e chiedere a chi chiama di saperlo vorrebbe dire
    che una volta su tre se lo dimentica.
    """
    if ":" in str(d or ""):
        return nomi.get(d, dispositivo_di(d)[1] or d)
    return nomi.get("nodo:" + str(d), str(d))


def dove_si_fa(azione: dict, nomi: dict) -> str:
    """Dove agisce quest'azione, in parole: è la colonna che prima non poteva esistere."""
    dove = dispositivi_di(azione)
    if not dove:
        return ""
    return ", ".join(nome_dispositivo(d, nomi) for d in dove)


def righe_azioni(azioni: list[dict], nodi: list[dict], salvate=()) -> list[dict]:
    """Una riga per azione: titolo, cosa fa, dove si fa, e se è accesa.

    ``salvate``: i nomi già scritti in configurazione, per distinguere quelle ancora da salvare.
    """
    nomi = nomi_dispositivi(nodi)
    fuori = []
    for i, a in enumerate(azioni or []):
        titolo, _sep, resto = describe_action(a, con_quando=False).partition("  ·  ")
        fuori.append({
            "i": i,
            "nome": str(a.get("name") or ""),
            # Di che tipologia è, dedotta: l'elenco non la diceva, e Marco il 27/10 — *«nella lista non
            # c'è evidenza della tipologia assegnata e quindi non si riesce a percepire come
            # funzionerà»*. È la cosa che decide tutto il resto della riga, e non si vedeva.
            "tipologia": tipologia_di(a),
            "titolo": titolo.replace(_("(spenta) {text}", text=""), ""),
            "cosa": resto.replace("  ·  ", " · "),
            "dove": dove_si_fa(a, nomi),
            "accesa": bool(a.get("enabled", True)),
            "da_salvare": a.get("name") not in set(salvate),
        })
    return fuori


def libreria_aggregata(per_nodo: dict) -> list[dict]:
    """Le azioni pronte di **tutti** i nodi, senza ripetere due volte la stessa cosa.

    Chiesto da Marco il 24/10: la libreria è delle azioni, non di un nodo. Due nodi che propongono la
    stessa cosa — e lo fanno quasi sempre, perché propongono quello che sanno fare — la mostrano una
    volta sola, con scritto su quanti nodi c'è; **quale** nodo lo si sceglie importandola, che è il
    momento in cui la domanda ha senso.

    ``per_nodo``: ``{id nodo: [azioni pronte]}``. Ogni voce che esce porta ``nodi`` (gli id) e
    ``per_nodo`` (l'azione già pronta per ciascuno), perché importarla su un nodo o sull'altro vuol
    dire prendere due azioni diverse con lo stesso significato.
    """
    voci: dict[str, dict] = {}
    for nid, pronte in (per_nodo or {}).items():
        for a in pronte or []:
            # La chiave è **cosa fa**, non come si chiama: il nome di una proposta porta già dentro il
            # nome del nodo («Sirena – Garage»), quindi due nodi non avrebbero mai un nome uguale.
            #
            # Dal 26/10 c'è dentro anche «quando»: con la libreria per scopi due voci possono avere lo
            # stesso comando e lo stesso tipo — un campanello e uno scherzo sullo stesso jingle — e
            # distinguersi solo per quando sono attive. Senza, la seconda si mangiava la prima, e in
            # libreria compariva una voce sola scelta dall'ordine di lettura.
            # E dal 6/12 c'e' dentro anche il **suono scelto**, per la stessa ragione un giro dopo:
            # «Christmas is coming» e il campanello hanno comando, tipo e «quando» identici
            # (`audio_generato|generic|sempre`) e si distinguono solo perche' il Natale sceglie il
            # suo suono. Senza, il Natale spariva dentro il campanello — e il nodo veniva contato
            # due volte, cosi' che con un nodo solo la libreria scriveva «presente su 2 nodi».
            # E dal 6/12 (sera) anche gli **obiettivi**, per la stessa ragione un giro dopo: i dieci
            # avvisi dei suoni hanno comando, tipo, «quando» e suono identici
            # (`avvisa|generic|sempre|`) e si distinguono solo per *cosa sentono*. Senza, nove
            # sarebbero sparite dentro la prima e la libreria avrebbe scritto «presente su 10 nodi».
            suoni = ",".join(str(s) for s in (a.get("sounds") or []))
            cosa = ",".join(str(t) for t in (a.get("targets") or []))
            chiave = f"{a.get('action')}|{a.get('kind')}|{a.get('quando') or ''}|{suoni}|{cosa}"
            voce = voci.setdefault(chiave, {"chiave": chiave, "titolo": "", "nodi": [], "per_nodo": {}})
            # Qui **non** c'e' una protezione contro il nodo contato due volte, ed e' voluto: se un
            # giorno due proposte si pestassero di nuovo sulla stessa chiave, una sparirebbe
            # comunque dall'elenco, e il conto sbagliato e' l'unico segnale che resta. Filtrarlo
            # nasconderebbe il sintomo lasciando il difetto. Lo guarda una prova.
            voce["nodi"].append(str(nid))
            voce["per_nodo"][str(nid)] = a
            if not voce["titolo"]:
                # Il titolo senza il nome del nodo attaccato: qui l'azione non è ancora di nessuno.
                voce["titolo"] = str(a.get("name") or "").rsplit(" – ", 1)[0]
    return sorted(voci.values(), key=lambda v: v["titolo"].lower())


def quante_volte_presente(voce: dict, nomi: dict) -> str:
    """«presente su 2 nodi» oppure il nome del nodo, quando è uno solo."""
    nodi = voce.get("nodi") or []
    if len(nodi) == 1:
        return nome_dispositivo(nodi[0], nomi)
    return _('presente su {n} nodi', n=len(nodi))
