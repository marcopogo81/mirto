# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Azioni dei nodi per l'interfaccia: nomi in italiano, proposte prudenti, descrizioni leggibili.

Separato dalla finestra Impostazioni così si può provare senza interfaccia grafica.
"""

from __future__ import annotations
from ..i18n import N_, _
from .blocchi import AVVISA, PREFISSO_SUONO, QUESTO_COMPUTER

ACTION_KINDS = {"siren": N_("Sirena"), "light": N_("Luci"), "audio": N_("Audio"),
                # «Uscita generica (relè, presa, servizio HTTP)» fino al 26/10. Con la libreria per
                # scopi un campanello è un'azione «generica» — un dissuasore con «persona» fra gli
                # obiettivi non è un dissuasore — e chiamarla «relè, presa, servizio HTTP» diceva la
                # cosa sbagliata a chi aveva appena importato un campanello che suona un jingle.
                "generic": N_("Uscita o suono del nodo"),
                # «Dissuasore (uccelli e animali)» fino al 22/12, e il commento qui sopra
                # racconta che lo stesso difetto era stato corretto sulla riga accanto il 26/10
                # senza guardare questa. Un prank fa uno scherzo **a una persona** usando
                # l'uscita del dissuasore, e in libreria si leggeva «Azioni attivate da persone →
                # Prank · Dissuasore (uccelli e animali) · per: Persona»: Marco l'ha letto come
                # una categoria sbagliata, ed e' una lettura giusta di una riga che si contraddice.
                #
                # Il nome del tipo dice **cos'e' l'uscita**; per chi sia lo dice gia' «per: …»
                # accanto, che e' l'unico posto dove e' vero caso per caso.
                "deterrent": N_("Dissuasore")}
MANUAL_KINDS = {"audio"}  # mai in automatico


def kind_from_node(tipo: str) -> str:
    """Tipo dichiarato dal nodo → tipo di Mirto; quelli che Mirto non conosce diventano uscite generiche."""
    tipo = str(tipo or "").strip().lower()
    return tipo if tipo in ACTION_KINDS else "generic"


def unique_name(name: str, taken: set) -> str:
    out, k = name, 2
    while out in taken:
        out, k = f"{name} ({k})", k + 1
    return out


def load_actions(items: list, node_ids: set) -> tuple[list[dict], list[str]]:
    """Azioni salvate pronte per il modulo: tipo e modalità in minuscolo; scarta quelle di nodi rimossi
    o non valide (restituite per avvisare l'utente).

    **«Di che nodo è questa azione?» non ha più una risposta sola**, e qui era rimasta l'ultima riga
    che credeva il contrario: `str(a["node"]) in node_ids` butta via un'azione che di nodi non ne ha.
    Per due anni non si è visto, perché un'azione senza nodo non si poteva scrivere; dal 6/12 si può
    — un'azione che **avvisa** e basta la esegue questo computer — e senza questa correzione sarebbe
    finita fra le «azioni scartate» con la ragione sbagliata scritta accanto.

    La regola nuova: ogni nodo che l'azione nomina deve esistere. Un'azione che non ne nomina nessuno
    va bene; una che ne nomina uno rimosso no, come prima.
    """
    from .blocchi import NODO, dispositivo_di  # noqa: PLC0415
    from .engine import ActionSpec  # noqa: PLC0415

    def i_suoi_nodi_ci_sono(spec) -> bool:
        nodi = {quale for tipo, quale in (dispositivo_di(d) for d in spec.dispositivi())
                if tipo == NODO and quale}
        if str(spec.node or "").strip():
            nodi.add(str(spec.node).strip())
        return all(n in node_ids for n in nodi)

    keep, dropped = [], []
    for raw in items:
        a = dict(raw)
        for k in ("kind", "mode", "on_timeout"):
            if isinstance(a.get(k), str):
                a[k] = a[k].strip().lower()
        from .engine import LEGACY_KINDS  # noqa: PLC0415

        if a.get("kind") in LEGACY_KINDS:  # tipi delle versioni precedenti: uscite generiche con conferma
            a.update(kind=LEGACY_KINDS[a["kind"]], mode="confirm")
            a.pop("close_action", None)
        try:
            ok = i_suoi_nodi_ci_sono(ActionSpec.from_dict(a))
        except Exception:  # noqa: BLE001
            ok = False
        (keep.append(a) if ok else dropped.append(str(a.get("name") or _('senza nome'))))
    return keep, dropped


def default_action(node: str, cmd: str, kind: str, label: str) -> dict:
    """Azione proposta per un comando del nodo, con impostazioni prudenti."""
    a = {"name": label, "node": node, "action": cmd, "kind": kind, "enabled": True}
    if kind == "light":
        a.update(mode="auto", duration=120)
    elif kind == "siren":
        a.update(mode="confirm", duration=60, delay=10, confirm_timeout=60, on_timeout="skip")
    elif kind == "generic":
        # un'uscita generica può comandare qualunque cosa: di serie chiede conferma su Telegram
        a.update(mode="confirm", duration=30, confirm_timeout=60, on_timeout="skip")
    elif kind == "deterrent":
        # proposta: piccioni e corvidi, suoni a rotazione, al massimo 40 volte al giorno
        a.update(mode="auto", duration=8, targets=["bird:pigeon", "bird:corvid"], sounds=[], cooldown=300,
                 max_per_day=40, notify=True)
    return a


# --- la libreria per SCOPI, non per comandi (26/10) ----------------------------------------------
#
# Marco: *«possiamo preimpostare nella libreria queste azioni e spiegarlo nella pagina azioni in
# cima»*, subito dopo aver chiesto *«come faccio a creare un'azione campanello sempre attiva se non
# posso scegliere la tipologia di azione? in base al suono che uso?»*
#
# La libreria proponeva **un'azione per ogni comando del nodo** — «Sirena – Ingresso», «Luci – Garage»
# — cioè era una libreria di *dispositivi*. Chi la apriva sapeva cosa fa il nodo, non a cosa gli serve,
# e per fare un campanello doveva capire da sé che il tipo non si sceglie, che lo porta il pezzo in
# «Cosa fa», e che la differenza fra campanello e antifurto sta nel campo «Quando è attiva». Tre cose
# da sapere per un'azione che il programma sa fare già.
#
# Qui la libreria gira di novanta gradi: le voci sono gli **scopi**, e il comando con cui si fanno lo
# scegliamo noi fra quelli che quel nodo dichiara. Chi importa sceglie «campanello», non «audio
# generato».
# Il nome è corto perché è un **nome**: lo si leggerà su Telegram e in elenco. A cosa serve lo dice
# la riga sotto, in libreria, e quella riga non è un'etichetta salvata — la scrive `describe_action`
# leggendo i campi, così dopo una modifica non può restare a dire una cosa che non è più vera.
# --- le categorie: non «cosa fa», ma COSA LA FA PARTIRE (19/12) -----------------------------------
#
# Marco, guardando la libreria: *«Avvisi dei suoni: non si capisce cosa contenga»*. La libreria era
# già girata una volta, il 26/10, da comandi del nodo a scopi; questo giro la gira sullo stesso asse,
# da *cosa fa* a **cosa la fa partire**. È la domanda di chi la apre — «voglio che succeda qualcosa
# quando sento un vetro rotto» — mentre prima doveva dedurre dal nome cosa ci fosse dentro una voce.
SUONI, PERSONE, ANIMALI = "suoni", "persone", "animali"
CATEGORIE = (
    (SUONI, N_("Azioni attivate dai suoni")),
    (PERSONE, N_("Azioni attivate dal riconoscimento di persone")),
    (ANIMALI, N_("Azioni attivate dal riconoscimento di animali")),
)

SCOPI = (
    # (chiave, nome, comandi che vanno bene in ordine di preferenza, categoria)
    ("antifurto", N_("Antifurto"), ("sirena",), PERSONE),
    ("campanello", N_("Campanello"), ("audio_generato", "dissuasore"), PERSONE),
    ("campanello_mobile", N_("Campanello portatile"), ("audio_generato",), PERSONE),
    ("natale", N_("🎄 Christmas is coming"), ("audio_generato",), PERSONE),
    ("smarthome", N_("💡 Accendi qualcosa di casa"), ("", ), PERSONE),
    ("prank", N_("Prank (scherzo)"), ("audio_generato", "dissuasore"), PERSONE),
    # **Tre dissuasori e non uno** (19/12). Ce n'era uno solo, «Dissuasore uccelli e animali», che
    # nasceva puntato su piccioni e corvidi: chi lo voleva per il gatto del vicino doveva importarlo,
    # aprirlo, togliere gli uccelli e spuntare il gatto — cioè fare a mano la cosa per cui era
    # venuto in libreria. Qui la scelta la si fa prendendolo, che è dove ha senso farla.
    ("dissuasore_gatti", N_("🐈 Dissuasore gatti"), ("dissuasore",), ANIMALI),
    ("dissuasore_cani", N_("🐕 Dissuasore cani"), ("dissuasore",), ANIMALI),
    ("dissuasore_uccelli", N_("🐦 Dissuasore uccelli"), ("dissuasore",), ANIMALI),
)

# Cosa punta ogni dissuasore. Gli uccelli restano le due specie di prima — piccioni e corvidi, che
# sono quelli che si posano dove danno fastidio — e non «bird» generico: un dissuasore che parte per
# ogni passero è un dissuasore che si spegne il secondo giorno.
BERSAGLI_DISSUASORE = {
    "dissuasore_gatti": ["cat"],
    "dissuasore_cani": ["dog"],
    "dissuasore_uccelli": ["bird:pigeon", "bird:corvid"],
}

# Lo scopo che non chiede niente al nodo: comanda un dispositivo di casa, e il dispositivo lo
# aggancia chi importa. Sta fuori da `_comando_per` perché quella funzione cerca un comando fra
# quelli che il nodo dichiara, e qui non ce n'è nessuno da cercare.
SENZA_COMANDO = {"smarthome"}
# Il comando che accende un dispositivo di casa: nel motore «accendi» è tutto quello che non è
# «spegni» (`_esegui_smart`), ma scriverlo per nome lo rende leggibile in elenco e nel wizard.
ACCENDI_SMART = "accendi"
# «smart:» senza identificativo: il tipo di dispositivo c'è, quale no. Vedi `azione_smarthome`.
SMART_DA_SCEGLIERE = "smart:"

# Qualche scopo non vuole «la cassa del nodo», ne vuole **una in particolare**. Marco, 9/12: *«voglio
# nella libreria un'azione campanello che però suoni dalla cassa Bluetooth perché è mobile»* — e il
# perché è tutto lì: una cassa col filo sta dove è attaccata, una Bluetooth la si porta in cucina o in
# giardino, e un campanello che segue chi è in casa è una cosa diversa da un campanello che suona
# sempre nello stesso punto. Non è una preferenza di configurazione: è lo scopo.
#
# Come per il suono, se il nodo non ha quella cassa la voce **non compare**. Una voce che, importata,
# darebbe «quella cassa non c'è» è peggio di una libreria più corta — e qui sarebbe peggio del solito,
# perché un'uscita *chiesta* non ripiega (regola dell'API 1.10): il campanello non suonerebbe affatto,
# che per un campanello è il guasto peggiore possibile.
USCITA_RICHIESTA = {"campanello_mobile": "bluetooth"}

# Qualche scopo non vuole «un suono qualunque di quel comando», ne vuole **uno preciso**: senza
# quello non è quello scopo. Un Natale fatto con lo sparo del dissuasore non è un Natale, quindi se
# il nodo non ha il suono la voce non compare — come non compare un antifurto su un nodo senza
# sirena. Meglio una libreria più corta di una voce che, importata, dà «suono non presente sul nodo».
SUONO_RICHIESTO = {"natale": "natale", "campanello_mobile": "dindon"}
# Quante volte al giorno può avvisare un avviso. Non è un budget pensato per frenare: il freno vero è
# a monte, nel riconoscitore (un suono per sorgente ogni due minuti). È il tetto oltre il quale
# qualcosa non sta più funzionando — un microfono che sente un allarme ogni due minuti per un giorno
# intero — e serve a non riempire il telefono di qualcuno mentre dorme.
MAX_AVVISI_AL_GIORNO = 500


def _comando_per(scopo: str, comandi: list[dict]) -> dict | None:
    """Il primo comando del nodo che serve a quello scopo, o ``None`` se quel nodo non può farlo.

    L'ordine dentro ``SCOPI`` è una preferenza, non un vincolo: un campanello si fa meglio con l'audio
    generato (un jingle) che con lo sparo del dissuasore, ma su un nodo senza audio generato lo sparo
    è meglio di niente — e chi importa lo cambia, perché il suono si scegle nel modulo.
    """
    voluti = next((c for k, _n, c, _cat in SCOPI if k == scopo), ())
    richiesto = SUONO_RICHIESTO.get(scopo)
    per_nome = {str(c.get("nome")): c for c in (comandi or []) if c.get("nome")}
    for n in voluti:
        c = per_nome.get(n)
        if c is None:
            continue
        if richiesto and richiesto not in (c.get("suoni") or []):
            continue        # il nodo ha il comando ma non quel suono: niente da proporre
        return c
    return None


def _uscita_per(scopo: str, uscite: list[dict] | None) -> str | None:
    """La chiave della cassa che quello scopo pretende, o ``None`` se quel nodo non ce l'ha.

    ``uscite`` è l'elenco che il nodo dichiara (``uscite_per_le_azioni``): la chiave la prendiamo da
    lì e non la componiamo noi, perché un indirizzo di cassa scritto in due posti diventa due
    indirizzi il giorno che se ne abbina una nuova. Uno scopo che non chiede nessuna cassa torna
    stringa vuota, che è quello che tutte le azioni hanno sempre scritto: «quella configurata».
    """
    voluta = USCITA_RICHIESTA.get(scopo)
    if not voluta:
        return ""
    for u in (uscite or []):
        if str(u.get("uscita")) == voluta and str(u.get("chiave") or ""):
            return str(u["chiave"])
    return None


def proposte_per_scopo(node: str, nome_nodo: str, comandi: list[dict], taken: set,
                       uscite: list[dict] | None = None, domotica: bool = False) -> list[dict]:
    """Le azioni pronte di un nodo, una per scopo che quel nodo sa fare.

    ``taken``: i nomi già usati, perché due nodi non devono proporre due «Campanello» uguali.
    ``uscite``: le casse che quel nodo dichiara, per gli scopi che ne pretendono una (vedi
    ``USCITA_RICHIESTA``). Chi non le passa ottiene la libreria di prima: gli scopi che chiedono una
    cassa restano fuori invece di proporre un'azione che non suonerebbe.

    ``domotica``: c'è una casa smart configurata? Senza, «Accendi qualcosa di casa» **non compare** —
    è la stessa regola del Natale senza il suo suono e del campanello portatile senza la cassa
    Bluetooth: una voce che, importata, non potrebbe fare niente è peggio di una libreria più corta.
    L'ha fatta notare una prova che c'era già, `test_a_node_that_cannot_do_something_is_not_offered_it`,
    bocciando la prima stesura che la offriva sempre.
    """
    fuori = []
    presi = set(taken)
    for chiave, etichetta, _c, categoria in SCOPI:
        if chiave in SENZA_COMANDO:
            if not domotica:
                continue
            # Non chiede niente al nodo: comanda un dispositivo di casa. Il nodo serve solo a dire
            # **quale camera** guarda, ed e' per questo che sta qui dentro e non fra le proposte del
            # computer.
            nome = unique_name(f"{_(etichetta)} – {nome_nodo}", presi)
            presi.add(nome)
            a = azione_per_scopo(chiave, node, "", nome)
            if a is not None:
                fuori.append({**a, "categoria": categoria})
            continue
        c = _comando_per(chiave, comandi)
        if c is None:
            continue
        cassa = _uscita_per(chiave, uscite)
        if cassa is None:
            continue        # lo scopo vuole una cassa che questo nodo non ha
        nome = unique_name(f"{_(etichetta)} – {nome_nodo}", presi)
        presi.add(nome)
        a = azione_per_scopo(chiave, node, str(c.get("nome")), nome, uscita=cassa)
        if a is not None:
            # La categoria viaggia **con la proposta**, non in una tabella a parte: una tabella
            # resta indietro il giorno che qualcuno aggiunge uno scopo, e la voce finirebbe in una
            # categoria che non c'entra o in nessuna.
            fuori.append({**a, "categoria": categoria})
    return fuori


def azione_smarthome(node: str, label: str) -> dict:
    """Una persona davanti alla camera accende qualcosa di casa. Il **dispositivo lo aggancia chi la
    prende**, e per questo l'azione nasce spenta.

    È la base del trigger, chiesta da Marco il 19/12: *«azione smarthome — fornisci la base del
    trigger e l'utente aggancia i controlli»*. Tutto quello che si può decidere senza sapere che
    casa è, è deciso: una persona, a casa aperta, un passo che comanda. Quello che non si può
    sapere — **quale** lampadina — resta vuoto.

    **Spenta non è prudenza generica.** Un'azione a cui manca il dispositivo non può fare niente, e
    un'azione accesa che non fa niente è peggio di una spenta: è il difetto del LED del 18/10, dove
    l'interfaccia diceva «riuscita» e l'hardware restava fermo. Qui lo stato dice la verità da
    subito, e si accende nel momento in cui ha un dispositivo da accendere.

    Il passo dice ``smart:`` **senza identificativo**: il tipo c'è, il quale no. Vuoto sarebbe
    peggio — in tutto il resto del programma «dispositivo vuoto» vuol dire «il nodo dell'azione»,
    quindi un'azione accesa per sbaglio manderebbe al Raspberry un comando che non ha. Con
    ``smart:`` il motore non trova dove mandarla e lo scrive («dispositivo non disponibile»), che è
    la cosa vera.

    E ``action`` non è vuoto: il motore rifiuta un'azione senza (`ActionSpec.from_dict`: «servono
    name e action»), e una proposta che il motore rifiuta è peggio di nessuna proposta — la importi
    e sparisce. L'ha trovato una prova che esisteva già, non io.
    """
    return {"name": label, "node": node, "action": ACCENDI_SMART, "kind": "generic", "enabled": False,
            "quando": "sempre", "mode": "auto", "targets": ["person"],
            "passi": [{"comando": ACCENDI_SMART, "dispositivo": SMART_DA_SCEGLIERE}],
            "cooldown": 60, "max_per_day": 200, "notify": False}


def azione_di_avviso(suono: str, label: str, anche_in_pausa: bool = False) -> dict:
    """L'azione che avvisa quando si sente un suono. Non ha nodo: la esegue questo computer.

    È la stessa cosa che facevano le dieci spunte di *AI → Microfoni*, scritta come un'azione:
    `avvisa` su `computer:questo`, con il suono fra gli obiettivi. Da qui si può accendere, spegnere,
    modificare, limitare a una fascia oraria e leggere in elenco — cose che una spunta non sa fare.

    ``quando="sempre"``: un vetro rotto avvisa **anche a casa aperta**, come ha sempre fatto. Non è
    una scelta nuova, è quella di prima scritta dove si vede: `audio.watch` non guardava la
    protezione, e cambiarla di nascosto dentro un riordino sarebbe stato il modo peggiore di
    spostare le spunte.

    ``cooldown=0``: il freno è **a monte**, nel riconoscitore — un suono per sorgente ogni due
    minuti (`audio.cooldown_seconds`). Aggiungerne un secondo qui vorrebbe dire due freni per la
    stessa cosa, e il giorno che uno dei due va cambiato se ne troverebbe soltanto uno.
    """
    return {"name": label, "action": AVVISA, "kind": "generic", "enabled": True,
            "quando": "sempre", "mode": "auto", "notify": False,
            "targets": [PREFISSO_SUONO + str(suono)],
            "passi": [{"comando": AVVISA, "dispositivo": QUESTO_COMPUTER, "durata": 1,
                       **({"anche_in_pausa": True} if anche_in_pausa else {})}],
            "cooldown": 0, "max_per_day": MAX_AVVISI_AL_GIORNO}


def porta_le_spunte_nelle_azioni(config) -> list[str]:
    """Le spunte dei suoni diventano azioni, **una volta sola**. Restituisce i nomi creati.

    Fino al 6/12 i suoni che mandano un avviso erano dieci caselle in *AI → Microfoni*, e l'avviso
    partiva da una strada sua dentro `handle_sound_event`, parallela alle azioni. Due modi di far
    succedere una cosa, e uno dei due non si poteva né leggere in elenco, né spegnere per un'ora, né
    limitare a una fascia oraria.

    Marco, 6/12: *«per ora lo uso solo io Mirto, quindi possiamo spostare le spunte»*, e **da sé al
    primo avvio** invece che con un pulsante. Quindi questa è una conversione vera, non una lettura:
    scrive due azioni e **cancella le chiavi vecchie**. Senza cancellarle resterebbero due posti che
    dicono la stessa cosa, e quelli non si accordano mai (è la terza volta in due mesi).

    **Due azioni e non dieci** — scelta di Marco: una con i suoni normali, una per l'allarme fumo,
    che è l'unico a scavalcare il silenzio degli avvisi. Due righe che si leggono come si leggevano
    le spunte, e che da qui si possono spegnere, modificare e limitare.

    **Solo per chi ha quelle chiavi scritte nel proprio file.** Fino al 7/12 stavano anche in
    `DEFAULTS`, come «seme» degli avvisi di serie: una strada sola per tutti invece di un caso a parte
    per chi installa oggi. Non poteva funzionare, e il 7/12 la configurazione di casa aveva **otto**
    avvisi dei suoni invece di due — «(2)», «(3)», «(4)». `Config.get` non distingue «non c'è» da
    «c'è il valore di serie»: i predefiniti si rifondono col file a ogni lettura, quindi `dimentica`
    le toglieva dal file e la lettura dopo le ritrovava, e il guardiano qui sotto — *se le due chiavi
    non ci sono più, non si converte* — non poteva scattare mai.

    Un valore di serie non può essere il seme di una conversione: non c'è modo di finirla. Le chiavi
    sono uscite dai predefiniti, questa è tornata a essere quello che è — una migrazione, che gira una
    volta per chi ha qualcosa da migrare — e **un'installazione nuova non ha avvisi accesi**: trova
    tutti e dieci i suoni nella libreria, a un clic. Marco, 7/12, vedendo gli otto: *«non capisco
    perché siano tutte abilitate … vorrei che le togliessi e le lasciassi in libreria»*.
    """
    from ..audio.classes import SOUNDS  # noqa: PLC0415

    spunte = config.get("audio.watch")
    sempre = config.get("audio.always_notify")
    if spunte is None and sempre is None:
        return []        # già fatto: le chiavi non esistono più
    sentiti = [k for k in (spunte or []) if k in SOUNDS]
    scavalcano = [k for k in (sempre or []) if k in SOUNDS]
    azioni = list(config.get("actions.items") or [])
    presi = {str(a.get("name") or "") for a in azioni}
    nati = []
    # L'ordine conta per chi legge l'elenco: prima quella con dentro tutto, poi l'eccezione.
    normali = [k for k in sentiti if k not in scavalcano]
    if normali:
        nome = unique_name(_("Avvisi dei suoni"), presi)
        presi.add(nome)
        a = azione_di_avviso(normali[0], nome)
        a["targets"] = [PREFISSO_SUONO + k for k in normali]
        azioni.append(a)
        nati.append(nome)
    for k in scavalcano:
        nome_suono, emoji = SOUNDS[k][0], SOUNDS[k][1]
        nome = unique_name(f"{emoji} {_(nome_suono)}", presi)
        presi.add(nome)
        azioni.append(azione_di_avviso(k, nome, anche_in_pausa=True))
        nati.append(nome)
    config.set("actions.items", azioni)
    config.dimentica("audio.watch")
    config.dimentica("audio.always_notify")
    config.save()
    return nati


def proposte_del_computer(taken: set, gia_sentiti: set | None = None) -> list[dict]:
    """Le azioni pronte che **non hanno bisogno di nessun nodo**: gli avvisi dei suoni.

    Marco, 6/12: *«voglio vederle nella libreria azioni»*. La libreria sapeva proporre solo cose che
    un nodo dichiara di saper fare, perché fino a oggi non c'era altro: un avviso lo manda questo
    computer, e ascoltare lo sa fare anche lui.

    **Una voce per suono (19/12), e capovolge il 7/12.** Quel giorno Marco aveva chiesto l'opposto:
    *«vorrei che gli avvisi legati all'audio comparissero tutti in una riga, inutile avere 12 righe
    per 12 eventi simili»*, e si era fatta una riga sola con dentro vetro, sirena e urla. Quella
    richiesta parlava di una libreria **piatta**, dove dodici righe in fila sono dodici righe da
    leggere. Da oggi le voci stanno dentro una categoria che si espande, quindi il motivo non c'è
    più — mentre si è visto il costo: *«Avvisi dei suoni: non si capisce cosa contenga»*. Una riga
    che dentro ne ha tre e non lo dice si scopre solo aprendola.

    Il guadagno vero è che **si spengono una per una**: un'azione sola con tre suoni dentro, il
    giorno che il pianto dà un falso allarme, va aperta e modificata; tre azioni separate si
    spengono con un clic.

    > Chi legge questo docstring fra un mese e pensa di «ottimizzare» rimettendo tutto in una riga:
    > è la decisione del 7/12, già presa e già tolta. Il contesto che la rendeva giusta — l'elenco
    > piatto — non c'è più.

    L'**allarme fumo** resta comunque diverso dagli altri: è l'unico che scavalca il silenzio degli
    avvisi (`anche_in_pausa`), e quello è un campo del passo, non dell'obiettivo.

    ``gia_sentiti``: i suoni per cui un avviso esiste già. Dal 22/12 **non spariscono**: escono con
    ``gia_presente`` e la libreria li mostra spenti, come fa per le proposte dei nodi. Toglierli
    sarebbe stato più breve, e lascerebbe due categorie della stessa finestra a comportarsi in due
    modi — una libreria dove sparire vuol dire «ce l'hai» in metà delle righe e «non esiste»
    nell'altra metà non si impara, si indovina.
    """
    from ..audio.classes import SEMPRE, SOUNDS  # noqa: PLC0415

    gia = set(gia_sentiti or ())
    presi, fuori = set(taken), []
    for chiave, (nome, emoji, *_r) in SOUNDS.items():
        label = unique_name(f"{emoji} {_(nome)}", presi)
        presi.add(label)
        fuori.append({**azione_di_avviso(chiave, label, anche_in_pausa=chiave in SEMPRE),
                      "categoria": SUONI, "gia_presente": chiave in gia})
    return fuori


def azione_per_scopo(scopo: str, node: str, cmd: str, label: str, uscita: str = "") -> dict | None:
    """L'azione pronta di uno scopo: è qui che vive la differenza fra campanello e antifurto.

    Quello che cambia non è il comando — un campanello e uno scherzo possono suonare lo stesso jingle
    — ma **quando è attiva** e **cosa la fa scattare**. Era la cosa che si doveva capire da soli.
    """
    if scopo == "antifurto":
        a = default_action(node, cmd, "siren", label)
        a.update(quando="protetta", targets=["person"])
        return a
    if scopo in BERSAGLI_DISSUASORE:
        a = default_action(node, cmd, "deterrent", label)
        a.update(quando="sempre", targets=list(BERSAGLI_DISSUASORE[scopo]))
        return a
    if scopo == "smarthome":
        return azione_smarthome(node, label)
    if scopo == "campanello":
        # Un suono per una persona a casa aperta. Il tipo lo decide il motore e diventa «generica»:
        # un dissuasore con «persona» fra gli obiettivi non è un dissuasore, ed è giusto così.
        return {"name": label, "node": node, "action": cmd, "kind": "generic", "enabled": True,
                "quando": "sempre", "mode": "auto", "targets": ["person"], "duration": 4,
                "cooldown": 60, "max_per_day": 200, "notify": False}
    if scopo == "campanello_mobile":
        # Lo stesso mestiere del campanello — una persona, a casa aperta, un suono — con una cosa in
        # più: **da quale cassa**. E per dirlo deve essere un'azione a catena, perché «da quale
        # cassa» sta su un passo (`Passo.uscita`) e un'azione semplice non ha passi: manda al nodo
        # un comando e dei secondi, e il nodo suona da dove è configurato.
        #
        # Avendo un passo, dice **quante volte** e non quanti secondi: è la lezione del Natale del
        # 6/12, che con `duration: 1` veniva tagliato dopo un secondo. Un campanello suona una volta
        # — la durata del din-don la sa il nodo, che è l'unico ad avere il suono in mano.
        #
        # E il suono è scelto (`dindon`), non lasciato al nodo: senza nome il nodo ne pesca uno a
        # caso fra quelli che ha, e un campanello che fa l'UFO una volta e la slitta di Natale la
        # volta dopo non è un campanello. È il din-don che il nodo si compone — chiesto da Marco il
        # 9/12 — e non un file scaricato: un suono che spediamo su ogni nodo deve essere nostro.
        # Per il campanello fisso resta come prima, perché cambiarlo cambierebbe un'azione che
        # qualcuno ha già importato.
        return {"name": label, "node": node, "action": cmd, "kind": "generic", "enabled": True,
                "quando": "sempre", "mode": "auto", "targets": ["person"], "sounds": ["dindon"],
                "passi": [{"comando": cmd, "suono": "dindon", "volte": 1, "uscita": uscita}],
                "cooldown": 60, "max_per_day": 200, "notify": False}
    if scopo == "natale":
        # Un campanello travestito da Natale: stesso mestiere — una persona, a casa aperta, un
        # suono — e la tipologia che ne esce è «campanello», perché è quello che è. Quello che
        # cambia è il **suono scelto**, ed è l'unica voce della libreria che ne sceglie uno: tutte
        # le altre lasciano decidere al nodo, qui senza i sonagli non c'è Natale.
        #
        # E va **in catena con «volte»**, non con una durata in secondi. Un'azione semplice manda
        # al nodo dei secondi, e il nodo gli obbedisce: con `duration: 1` — che io avevo scritto
        # intendendo «una volta sola» — la melodia veniva tagliata dopo un secondo. Marco, 6/12:
        # *«ha fatto solo un suono strozzato e basta»*. La durata di un suono la sa il nodo, che è
        # l'unico ad averlo in mano; qui si dice **quante volte**, ed è esattamente la ragione per
        # cui `volte` esiste dal 23/10. Una volta sola per visita: sei secondi di slitta sono un
        # saluto, ripetuti diventano una presa in giro di chi sta aprendo il cancello.
        return {"name": label, "node": node, "action": cmd, "kind": "generic", "enabled": True,
                "quando": "sempre", "mode": "auto", "targets": ["person"], "sounds": ["natale"],
                "passi": [{"comando": cmd, "suono": "natale", "volte": 1}],
                "cooldown": 90, "max_per_day": 200, "notify": False}
    if scopo == "prank":
        # Arriva **spenta**, con «persona» spuntata: scelta di Marco il 26/10. Senza «persona» non
        # servirebbe a niente — è l'unica azione a cui è permessa — ma un'azione puntata su una
        # persona non si accende da sola a un clic di distanza: la si legge, e poi la si accende.
        # (Suonare le servono comunque due cose: la modalità Prank accesa sul nodo e la casa aperta.)
        return {"name": label, "node": node, "action": cmd, "kind": "deterrent", "enabled": False,
                "quando": "prank", "mode": "auto", "targets": ["person"], "sounds": [],
                "duration": 6, "notify": True}
    return None


QUANDO_IN_PAROLE = {
    "protetta": N_("solo a casa protetta"),
    "sempre": N_("anche a casa aperta"),
    "prank": N_("🎭 solo a modalità Prank accesa"),
}


def tipologia_di(a: dict) -> str:
    """Di che tipologia è un'azione **già fatta**: una delle quattro chiavi di ``SCOPI``.

    Non si legge da un campo salvato, si **deduce** — come il tipo. Un'etichetta scritta dentro
    l'azione resterebbe a dire «campanello» il giorno che qualcuno la trasforma in un antifurto, e la
    riga in elenco direbbe il contrario di quello che l'azione fa. Qui le due cose non possono
    scollarsi, perché l'una è calcolata dall'altra.

    Serve in tre posti che prima dicevano tre cose diverse: la fascia in cima, la riga nell'elenco, e
    l'ultima schermata del wizard — Marco, 27/10: *«nella lista non c'è evidenza della tipologia
    assegnata e quindi non si riesce a percepire come funzionerà»*.
    """
    from .blocchi import avvisa_e_basta  # noqa: PLC0415

    quando = str(a.get("quando") or "").strip().lower()
    # **Prima di tutto il resto**, perché un'azione che avvisa e basta è «sempre» e senza questa riga
    # risulterebbe un campanello: un campanello suona in casa, un avviso arriva sul telefono. Due
    # cose che si leggono uguale in elenco sono due cose che qualcuno confonderà.
    if avvisa_e_basta(a):
        return "avviso"
    if quando == "prank":
        return "prank"
    if str(a.get("kind") or "") == "deterrent":
        return "dissuasore"
    if quando == "sempre":
        return "campanello"
    return "antifurto"


def _descrivi_avviso(a: dict, quando: str, con_quando: bool = True) -> str:
    """La riga di un'azione che avvisa e basta: cosa sente, e cosa scavalca.

    Tre cose e non più di tre, perché la riga si legge di sfuggita in un elenco: **cosa fa partire
    l'avviso**, se vale anche a casa aperta, e — solo quando c'è — che scavalca il silenzio. Quella
    terza è l'unica regola di sicurezza che questa azione porta, ed era nascosta in una chiave di
    configurazione: qui si legge.
    """
    from ..detection.labels import display_name  # noqa: PLC0415
    from .passi import passi_di  # noqa: PLC0415

    parts = [a.get("name", "?"), _("Avviso")]
    if con_quando and quando in QUANDO_IN_PAROLE:
        parts.append(_(QUANDO_IN_PAROLE[quando]))
    obiettivi = [t for t in (a.get("targets") or []) if str(t).strip()]
    if obiettivi:
        parts.append(_("per: {targets}", targets=", ".join(display_name(t) for t in obiettivi)))
    if any(p.anche_in_pausa for p in passi_di(a)):
        parts.append(_("anche se gli avvisi sono in pausa"))
    if a.get("cameras"):
        parts.append(_("solo {cameras}", cameras=", ".join(a["cameras"])))
    text = "  ·  ".join(parts)
    return text if a.get("enabled", True) else _("(spenta) {text}", text=text)


def describe_action(a: dict, con_quando: bool = True) -> str:
    """Riga leggibile: "Sirena · sirena · solo a casa protetta · chiede conferma · 60 s dopo 10 s".

    «Quando è attiva» è entrato qui il 26/10, con la libreria per scopi: due voci con lo stesso
    comando — un campanello e uno scherzo sullo stesso jingle — si distinguono **solo** per quello, e
    senza scriverlo la libreria mostrerebbe due righe identiche. Ma serve anche nell'elenco di tutti i
    giorni: fino a oggi, guardando le azioni, non si leggeva da nessuna parte quali aspettano
    l'antifurto e quali no.
    """
    from .blocchi import avvisa_e_basta  # noqa: PLC0415

    kind = a.get("kind", "generic")
    quando = str(a.get("quando") or "").strip().lower()
    # **Un avviso si racconta da sé**, e il ramo generico diceva tre cose false su di lui: «Uscita o
    # suono del nodo» (nessun nodo), «60 s» (un messaggio non dura), e «anche per: …» davanti
    # all'elenco dei suoni, che non è un «anche» — è l'unica cosa per cui esiste.
    if avvisa_e_basta(a):
        return _descrivi_avviso(a, quando, con_quando)
    parts = [a.get("name", "?"), _(ACTION_KINDS.get(kind, kind))]
    # ``con_quando=False`` dove accanto c'è già il riquadro della tipologia, che quella cosa la dice
    # da sé: nell'elenco delle azioni leggere «🎭 Prank» e due parole dopo «🎭 solo a modalità Prank
    # accesa» è la stessa frase due volte su una riga che deve stare corta (27/10).
    if con_quando and quando in QUANDO_IN_PAROLE and kind not in MANUAL_KINDS:
        parts.append(_(QUANDO_IN_PAROLE[quando]))
    if kind in MANUAL_KINDS:
        parts.append(_("solo a comando (Telegram)"))
    elif kind == "deterrent":
        from ..detection.labels import display_name  # noqa: PLC0415

        parts.append(_("per: {targets}", targets=", ".join(display_name(t) for t in a.get("targets") or [])))
        # Un prank non ha pausa né tetto giornaliero: scriverglieli accanto sarebbe la riga che dice
        # il contrario di quello che fa. Il suo freno è la finestra sul nodo, e quella è già scritta
        # qui sopra («solo a modalità Prank accesa»).
        if quando != "prank":
            parts.append(_("ogni {min} min al massimo, {max} volte al giorno",
                           min=max(1, int(float(a.get("cooldown", 300)) // 60)), max=int(a.get("max_per_day", 40))))
        if a.get("hours"):
            parts.append(_("solo {hours}", hours=a["hours"]))
    else:
        parts.append(_('chiede conferma su Telegram') if a.get("mode") == "confirm" else _("automatica"))
        # **Secondi o volte.** Un'azione semplice manda al nodo dei secondi, e scriverli è la verità.
        # Un passo che dice «volte» no: i secondi li calcola il nodo, che è l'unico a sapere quanto
        # dura quel suono. Fino a oggi questa riga scriveva «60 s» anche per il Natale, che suona una
        # volta sola — il valore di serie di una chiave che quell'azione non ha nemmeno. È la stessa
        # confusione fra durata e ripetizioni che il 6/12 aveva strozzato la melodia dopo un secondo,
        # qui travestita da etichetta: la riga diceva un numero che nessuno avrebbe mai eseguito.
        timing = _quante_volte(a) or f"{int(float(a.get('duration', 60)))} s"
        if float(a.get("delay", 0) or 0):
            timing = _("{timing} dopo {delay} s", timing=timing, delay=int(float(a['delay'])))
        parts.append(timing)
        extra = [t for t in (a.get("targets") or []) if t != "person"]
        if extra:
            from ..detection.labels import display_name  # noqa: PLC0415

            parts.append(_("anche per: {targets}", targets=", ".join(display_name(t) for t in extra)))
        # La pausa vale per **ogni** azione «sempre», non solo per i dissuasori: un campanello che non
        # risuona entro un minuto lo fa per questo, e finché non era scritto da nessuna parte sembrava
        # un difetto del campanello.
        if quando == "sempre":
            pausa = float(a.get("cooldown", 300) or 0)
            if pausa >= 120:
                parts.append(_("non più di una volta ogni {min} min", min=int(pausa // 60)))
            elif pausa >= 60:
                parts.append(_("non più di una volta al minuto"))
            elif pausa > 0:
                parts.append(_("non più di una volta ogni {sec} s", sec=int(pausa)))
    if a.get("cameras"):
        parts.append(_("solo {cameras}", cameras=", ".join(a["cameras"])))
    dove = _dove_suona(a)
    if dove:
        parts.append(dove)
    text = "  ·  ".join(parts)
    return text if a.get("enabled", True) else _("(spenta) {text}", text=text)


# Come si chiama, in parole, la famiglia di una cassa. Il nome preciso — «JBL Go 3» — lo sa solo il
# nodo, e questa riga si scrive anche quando il nodo non risponde: dire la famiglia è una cosa che si
# può dire sempre, ed è quella che conta («col filo» o «che si porta in giro»).
CASSE_IN_PAROLE = {
    "bluetooth": N_("dalla cassa Bluetooth"),
    "usb": N_("dalla cassa USB"),
    "jack": N_("dal jack"),
    "hdmi": N_("dall'HDMI"),
}


def _quante_volte(a: dict) -> str:
    """«una volta», «3 volte», quando l'azione è un passo solo che chiede ripetizioni. Altrimenti vuoto.

    Un passo solo, perché su una catena di tre pezzi non esiste **un** numero da scrivere qui: la
    riga resta sui secondi, che è quello che la catena dichiara come tetto. Un passo che dice anche
    una durata sua torna a essere una durata, e si scrive quella.
    """
    passi = list(a.get("passi") or [])
    if len(passi) != 1:
        return ""
    p = dict(passi[0] or {})
    if float(p.get("durata") or 0):
        return ""
    volte = int(p.get("volte") or 0)
    if volte <= 0:
        return ""
    return _("una volta") if volte == 1 else _("{volte} volte", volte=volte)


def _dove_suona(a: dict) -> str:
    """«dalla cassa Bluetooth», quando l'azione lo dice; stringa vuota quando lascia decidere al nodo.

    Serve perché questa riga non è un'etichetta salvata: la si rigenera dai campi, così dopo una
    modifica non può restare a dire una cosa che non è più vera. Finché non c'era, due voci della
    libreria che si distinguono **solo** per la cassa mostravano due righe identiche — ed è lo stesso
    motivo per cui il 26/10 qui dentro è entrato «quando è attiva».
    """
    for p in (a.get("passi") or []):
        chiave = str((p or {}).get("uscita") or "")
        famiglia = chiave.split(":", 1)[0].strip().lower()
        if famiglia in CASSE_IN_PAROLE:
            return _(CASSE_IN_PAROLE[famiglia])
    return ""


def _mdns_host(service: str) -> str:
    """"Mirto Cam mirto-ingresso #2._rtsp._tcp.local." → "mirto-ingresso"."""
    import re  # noqa: PLC0415

    name = service.split("._rtsp._tcp")[0]
    name = re.sub(r"\s*(#\d+|\(\d+\))$", "", name).strip()
    return name.split()[-1].lower() if name else ""


def match_node_cameras(nets: list[dict], nodes: list[dict]) -> tuple[dict, dict]:
    """Collega le camere di rete di Mirto ai nodi che le trasmettono.

    ``nets``: ``cameras.network`` della configurazione; ``nodes``: ``ActionEngine.node_overview()``.
    Restituisce ``(cam_to_node, node_cams)``:

    * ``cam_to_node``: {"net:<id>": node_id}
    * ``node_cams``: {node_id: [{percorso, porta, in_linea, cam_id}]} con ``cam_id`` None se la camera
      del nodo non è (ancora) in Mirto.
    """
    from urllib.parse import urlsplit  # noqa: PLC0415

    cam_to_node: dict[str, str] = {}
    node_cams: dict[str, list[dict]] = {}
    parsed = []
    for net in nets:
        try:
            u = urlsplit(net.get("url", ""))
            parsed.append((f"net:{net['id']}", (u.hostname or "").lower(), u.port or 554, u.path or "/",
                           _mdns_host(net.get("mdns", ""))))
        except (ValueError, KeyError):
            continue
    for nd in nodes:
        info = nd.get("info") or {}
        cams = info.get("camere") or []
        if not cams:
            continue
        host = str(info.get("host") or "").lower()
        hosts = {host, host.split(".")[0]} | {str(a).lower() for a in info.get("indirizzi") or []}
        try:
            hosts.add((urlsplit(nd.get("url", "")).hostname or "").lower())
        except ValueError:
            pass
        hosts.discard("")
        rows = []
        owned = {str(n.get("node_cam") or ""): f"net:{n['id']}" for n in nets
                 if str(n.get("node") or "") == str(nd["id"]) and n.get("id")}
        owned_paths = {}
        for n in nets:
            if str(n.get("node") or "") == str(nd["id"]):
                try:
                    owned_paths[(urlsplit(n.get("url", "")).path or "/").rstrip("/")] = f"net:{n['id']}"
                except ValueError:
                    pass
        for c in cams:
            cam_id = owned.get(str(c.get("id") or "")) or owned_paths.get(str(c.get("percorso", "/")).rstrip("/"))
            if cam_id:  # camera già "del nodo" (refactor camere/nodi)
                cam_to_node[cam_id] = nd["id"]
                rows.append({"percorso": c.get("percorso", "/"), "porta": c.get("porta"),
                             "in_linea": bool(c.get("in_linea")), "cam_id": cam_id})
                continue
            for cid, h, port, path, mdns_host in parsed:
                if (h in hosts or (mdns_host and mdns_host in hosts)) and port == int(c.get("porta", 554)) \
                        and path.rstrip("/") == str(c.get("percorso", "/")).rstrip("/"):
                    cam_id = cid
                    cam_to_node[cid] = nd["id"]
                    break
            rows.append({"percorso": c.get("percorso", "/"), "porta": c.get("porta"),
                         "in_linea": bool(c.get("in_linea")), "cam_id": cam_id})
        node_cams[nd["id"]] = rows
    return cam_to_node, node_cams
