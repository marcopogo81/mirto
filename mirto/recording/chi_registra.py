# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Chi tiene l'archivio di una camera di nodo: questo computer, oppure il nodo con il Mac che copia.

**Il fatto da cui nasce.** Il 12/12/2026, dalle 20:30 alle 21:30, la registrazione dal vivo della
camera «Porta» sul Mac di Marco si è arresa quattro volte:

    20:34:31  mi arrendo (ffmpeg terminato (codice 0) — 5 tentativi di fila non hanno tenuto)
    20:51:57  mi arrendo
    21:08:25  mi arrendo
    21:28:49  mi arrendo

e sul disco, dove dovevano esserci minuti interi, c'erano stracci da 137 KB, 809 KB, 1,5 MB. Nella
stessa ora quattro eventi sono rimasti senza video («Clip dell'evento … non creata: nessuna
registrazione per l'evento»). Nello stesso momento il nodo registrava bene da sé, e lo specchio ha
portato a casa i suoi minuti interi da 11,6 MB. Due archivi della stessa cosa: uno a pezzi, uno sano.

**Perché non decide il ritardo del router.** Mirto lo misura e lo mostra («router a 312 ms»), e la
tentazione era usarlo come soglia. Ma quel numero risponde a *«quanto è lontano il router dal nodo»*,
non alla domanda che conta, che è *«questo computer riesce a tenere aperto un flusso continuo da
questo nodo?»*. E lo stesso collegamento, lo stesso giorno, ha misurato 2964 ms alle 16:12, 4 ms alle
16:57, 2 ms alle 17:59 e 312 ms alle 21:09: due ordini di grandezza in quattro ore. Un interruttore
appeso a quel numero si accenderebbe e spegnerebbe a ogni sbalzo, e ogni cambio sposta la fonte
dell'archivio. Qui decide invece **chi la domanda se la pone di mestiere**: il registratore stesso,
quando si arrende. Il ritardo resta, come *spiegazione* da leggere, mai come giudice.

**Perché accendere costa poco e spegnere costa caro.** Passare al nodo non può lasciare un buco: il
nodo registra sempre, qualunque cosa decida questo computer, e lo specchio ripassa indietro fino a
tre ore. Tornare al Mac invece si paga: se il collegamento non è guarito si ricomincia a perdere
minuti, e per accorgersene servono altri dieci tentativi falliti. Per questo il ritorno non guarda
una soglia ma fa una **prova**: si riregistra dal vivo, e si torna solo se ha tenuto mezz'ora senza
un singolo riavvio.

Qui dentro non c'è nessuna misura e nessuna lettura: a chi decide i fatti vengono *detti*. Così la
decisione si prova per intero su un tavolo, senza un nodo, senza una rete e senza aspettare sei ore.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..i18n import _

# Le tre scelte dell'utente, per nodo. «auto» è quella di serie: le altre due esistono perché un
# automatismo che sbaglia non deve lasciare l'utente a mani vuote.
SCELTE = ("auto", "nodo", "mac")

RESE_PER_ACCENDERE = 2         # «mi arrendo» in un'ora: due (cioè dieci tentativi falliti), non uno
FINESTRA_RESE = 3600.0         # un'ora: una resa isolata capita anche a un collegamento sano
PROVA_OGNI = 6 * 3600.0        # quanto si sta col nodo prima di riprovare dal vivo
PROVA_DURA = 30 * 60.0         # e quanto deve tenere la prova, senza riavvii, per tornare al Mac

MAC = "mac"
NODO = "nodo"


@dataclass
class Fatti:
    """Quello che si sa adesso. Nessun campo è una misura presa qui: sono tutti riferiti."""

    scelta: str = "auto"                  # cosa ha chiesto l'utente per questo nodo
    adesso: float = 0.0
    rese: tuple[float, ...] = ()           # istanti in cui il registratore di questo computer si è arreso
    nodo_registra: bool | None = None      # None = il nodo non l'ha detto (spento, irraggiungibile)
    chi_ora: str = MAC                     # chi tiene l'archivio in questo momento
    da_quando: float = 0.0                 # da quando lo tiene
    prova_da: float | None = None          # se è in corso una prova dal vivo, da quando
    riavvii_nella_prova: int = 0           # quanti riavvii ha avuto il registratore durante la prova
    ritardo_ms: float | None = None        # solo per raccontarlo: non entra in nessuna decisione
    rese_recenti: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        self.rese_recenti = sum(1 for t in self.rese if self.adesso - t <= FINESTRA_RESE)


@dataclass(frozen=True)
class Decisione:
    """Chi tiene l'archivio, se va fatta una prova dal vivo, e il perché in parole."""

    chi: str
    prova: bool = False
    perche: str = ""

    @property
    def cambia(self) -> bool:  # comodo per chi decide se scriverlo nel registro
        return bool(self.perche)


def _col_ritardo(testo: str, f: Fatti) -> str:
    """Attacca il ritardo del router alla spiegazione, quando c'è. È un indizio, non una prova."""
    if f.ritardo_ms is None:
        return testo
    return testo + " " + _('(router a {ms} ms)', ms=int(f.ritardo_ms))


def chi_deve_registrare(f: Fatti) -> Decisione:
    """Decide chi tiene l'archivio di una camera di nodo, e perché.

    ``perche`` è vuoto quando non cambia niente: così chi chiama scrive nel registro solo i
    passaggi, e non una riga al minuto che poi nessuno legge.
    """
    if f.scelta == NODO:
        return Decisione(NODO, perche=_('registra il nodo: lo hai chiesto tu') if f.chi_ora != NODO else "")
    if f.scelta == MAC:
        return Decisione(MAC, perche=_('registra questo computer: lo hai chiesto tu') if f.chi_ora != MAC else "")

    if f.chi_ora != NODO:
        return _mentre_registra_il_mac(f)
    return _mentre_registra_il_nodo(f)


def _mentre_registra_il_mac(f: Fatti) -> Decisione:
    if f.rese_recenti < RESE_PER_ACCENDERE:
        return Decisione(MAC)
    if f.nodo_registra is not True:
        # **Non si consegna l'archivio a chi non ce l'ha.** Senza questa riga, un nodo che ha la
        # chiavetta piena o la registrazione spenta si prenderebbe il compito proprio quando il Mac
        # rinuncia: due archivi creduti, nessuno vero. Si continua a registrare male, che è pur
        # qualcosa, e il motivo si legge.
        return Decisione(MAC, perche=_('il registratore si arrende, ma il nodo non dice di registrare: '
                                       'continuo io, male'))
    return Decisione(NODO, perche=_col_ritardo(
        _('registra il nodo e io copio: il registratore si è arreso {quante} volte in un\'ora', quante=f.rese_recenti), f))


def _mentre_registra_il_nodo(f: Fatti) -> Decisione:
    if f.nodo_registra is False:
        # Il nodo ha smesso di registrare: qualcosa è meglio di niente, e non c'è da aspettare una
        # prova. Questo è il caso in cui tornare indietro *non* costa caro: non c'è nulla da perdere.
        return Decisione(MAC, perche=_('il nodo ha smesso di registrare: torno a registrare io'))

    if f.prova_da is not None:
        if f.riavvii_nella_prova > 0:
            return Decisione(NODO, perche=_('la prova dal vivo non ha tenuto: resta al nodo'))
        if f.adesso - f.prova_da >= PROVA_DURA:
            return Decisione(MAC, perche=_('la prova dal vivo ha tenuto mezz\'ora senza riavvii: torno io'))
        return Decisione(NODO, prova=True)

    if f.nodo_registra is None:
        # Il nodo non risponde. Non si cambia su quello che non si sa — e comunque un nodo
        # irraggiungibile non lo registrerebbe nemmeno questo computer: è la stessa rete.
        return Decisione(NODO)

    if f.adesso - f.da_quando >= PROVA_OGNI:
        return Decisione(NODO, prova=True, perche=_('riprovo a registrare dal vivo per mezz\'ora'))
    return Decisione(NODO)


def in_parole(f: Fatti, d: Decisione) -> str:
    """Una riga per la scheda del nodo in *Sistema*: chi registra adesso, e da quanto."""
    if d.chi == NODO:
        testo = _('Registra il nodo, questo computer copia')
    else:
        testo = _('Registra questo computer')
    if d.prova:
        testo += " · " + _('prova dal vivo in corso')
    if f.scelta != "auto":
        testo += " · " + _('scelta tua')
    return testo
