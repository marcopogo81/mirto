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
from .presets import CATEGORIE, describe_action, tipologia_di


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


def albero_azioni(azioni: list[dict], nodi: list[dict], salvate=()) -> list[dict]:
    """Le azioni raccolte **per dispositivo, e dentro per tipologia**: la forma dell'elenco (19/12).

    Marco: *«le raggruppo per nodo di appartenenza usando un albero che si espande sui device per
    mostrare le categorie e sotto le azioni»*. In fila erano una lista piatta, e con quattro azioni
    si legge; con tre nodi e venti azioni non si legge più — e la domanda che uno si fa davanti a
    quella schermata è quasi sempre *cosa fa questo nodo*, non *quante azioni ho*.

    Torna i rami, ognuno con dentro i suoi rami e le righe: ``{"chiave", "titolo", "rami": [...],
    "righe": [...]}``. Le righe sono quelle di `righe_azioni` — stesso contenuto, stesso indice —
    perché l'albero cambia **come si guardano**, non cosa sono.

    **Un'azione sta sotto il dispositivo su cui agisce**, e se ne tocca due compare sotto tutti e
    due: `dispositivi_di` lo sa già, ed è la stessa scelta del conteggio sulla card del nodo
    (24/10). Chiedersi «a quale dei due appartiene» non ha una risposta, e metterla sotto il primo
    la farebbe sparire dalla pagina dell'altro.
    """
    nomi = nomi_dispositivi(nodi)
    righe = {r["i"]: r for r in righe_azioni(azioni, nodi, salvate)}
    rami: dict[str, dict] = {}
    for i, a in enumerate(azioni or []):
        dove = sorted(dispositivi_di(a)) or [QUESTO_COMPUTER]
        for chiave in dove:
            ramo = rami.setdefault(chiave, {"chiave": chiave, "titolo": nomi.get(chiave, chiave),
                                            "rami": {}, "righe": []})
            tipologia = righe[i]["tipologia"]
            sotto = ramo["rami"].setdefault(tipologia, {"chiave": f"{chiave}/{tipologia}",
                                                        "tipologia": tipologia, "righe": []})
            sotto["righe"].append(righe[i])
    fuori = []
    for chiave, ramo in sorted(rami.items(), key=lambda kv: kv[1]["titolo"].lower()):
        # Le tipologie in ordine alfabetico, e qui **non è una svista**: antifurto, campanello,
        # dissuasore, prank escono già nell'ordine in cui si racconterebbero. Avevo scritto una
        # costante per dichiararlo — come per le categorie della libreria, dove l'alfabeto ordina
        # per emoji e sbaglia — e una mutazione l'ha trovata indistinguibile: l'unica tipologia
        # che l'alfabeto metterebbe altrove è «avviso», e un avviso vive sul ramo di questo
        # computer, dove non incontra nessuna delle altre. Una costante che nessuna prova può
        # distinguere è peggio di non averla: dice che una decisione è stata presa, e non c'è.
        fuori.append({"chiave": chiave, "titolo": ramo["titolo"],
                      "rami": [ramo["rami"][t] for t in sorted(ramo["rami"])]})
    return fuori


def chiave_azione(a: dict) -> str:
    """**Cosa fa** un'azione, in una stringa: due azioni con la stessa chiave sono la stessa cosa.

    Serve in due posti che devono per forza dire lo stesso: quali voci la libreria tiene distinte, e
    quali di quelle il nodo ha già. Stavano in due, con due chiavi diverse, e il 22/12 Marco ha
    trovato il risultato: con «Christmas is coming» installata il **campanello spariva** dalla
    libreria. L'altra chiave era `(action, quando)` — e `audio_generato|sempre` ce l'hanno uguale il
    campanello, il Natale e il campanello portatile, mentre i tre dissuasori condividono tutti
    `dissuasore|sempre` e si distinguono solo per il bersaglio: importato uno, **gli altri due
    sparivano**.

    Non erano due difetti: era una tabella sola scritta due volte, e due posti che dicono la stessa
    cosa non vanno mai d'accordo (12/12, il flusso piccolo). Chi aggiunge un campo che distingue due
    azioni lo aggiunge qui, e tutt'e due i posti lo imparano insieme.

    Il nome **non** c'entra: una proposta si chiama «Campanello – Porta» e la stessa cosa su un
    altro nodo si chiama diversamente, e l'utente puo' rinominarle entrambe.
    """
    suoni = ",".join(str(s) for s in (a.get("sounds") or []))
    cosa = ",".join(str(t) for t in (a.get("targets") or []))
    return f"{a.get('action')}|{a.get('kind')}|{a.get('quando') or ''}|{suoni}|{cosa}"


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
            chiave = chiave_azione(a)
            voce = voci.setdefault(chiave, {"chiave": chiave, "titolo": "", "nodi": [],
                                                "per_nodo": {}, "categoria": "",
                                                "gia_presente": False})
            # Qui **non** c'e' una protezione contro il nodo contato due volte, ed e' voluto: se un
            # giorno due proposte si pestassero di nuovo sulla stessa chiave, una sparirebbe
            # comunque dall'elenco, e il conto sbagliato e' l'unico segnale che resta. Filtrarlo
            # nasconderebbe il sintomo lasciando il difetto. Lo guarda una prova.
            voce["nodi"].append(str(nid))
            voce["per_nodo"][str(nid)] = a
            # La categoria viene **dalla proposta**, che la porta con sé: qui non si deduce niente.
            # Dedurla vorrebbe dire una seconda tabella che dice la stessa cosa, e due tabelle che
            # dicono la stessa cosa non vanno mai d'accordo (è la lezione del 12/12 sul flusso
            # piccolo, due programmi e due decisioni separate).
            if not voce.get("categoria"):
                voce["categoria"] = str(a.get("categoria") or "")
                voce["ordine"] = len(voci)      # l'ordine in cui le proposte sono arrivate
            # «Ce l'ho gia'» viaggia con la voce: la libreria la mostra lo stesso, spenta. Una
            # voce che sparisce non si distingue da una che non esiste — Marco, 22/12:
            # *«devi prevedere che esista christmas e che dica che e' gia' installata»*.
            if a.get("gia_presente"):
                voce["gia_presente"] = True
            if not voce["titolo"]:
                # Il titolo senza il nome del nodo attaccato: qui l'azione non è ancora di nessuno.
                voce["titolo"] = str(a.get("name") or "").rsplit(" – ", 1)[0]
    # Ordinate **per categoria**, e dentro ognuna nell'ordine in cui le proposte sono arrivate.
    #
    # Alfabetico, come prima, qui non va: i titoli cominciano quasi tutti con un'emoji, quindi
    # l'alfabeto ordina per **punto di codice Unicode** — cioè a caso, per chi guarda. Con i dieci
    # suoni veniva fuori «Cane, Uccelli, Spari, Fumo, Voci, Pianto, Urla, Sirena, Colpi, Vetro», e
    # il vetro rotto, che è il primo per cui si accende un avviso, finiva ultimo.
    #
    # L'ordine di arrivo invece è una **scelta già fatta** due volte: `SCOPI` elenca gli scopi come
    # si raccontano (prima l'antifurto, poi il campanello…) e `SOUNDS` i suoni per quanto contano.
    # Riordinarli qui vorrebbe dire scavalcare quelle due decisioni con un alfabeto che non ne sa
    # niente.
    ordine = {chiave: i for i, (chiave, _n) in enumerate(CATEGORIE)}
    return sorted(voci.values(),
                  key=lambda v: (ordine.get(v.get("categoria"), len(ordine)), v.get("ordine", 0)))


def quante_volte_presente(voce: dict, nomi: dict) -> str:
    """«presente su 2 nodi» oppure il nome del nodo, quando è uno solo."""
    nodi = voce.get("nodi") or []
    if len(nodi) == 1:
        return nome_dispositivo(nodi[0], nomi)
    return _('presente su {n} nodi', n=len(nodi))
