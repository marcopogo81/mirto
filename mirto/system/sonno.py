# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Marco Dalicco
"""Quanto ha dormito questo computer: **misurato, non chiesto al sistema**.

**Il fatto da cui nasce.** La notte fra il 12 e il 13/12/2026 il MacBook di Marco è rimasto col
coperchio chiuso e a batteria. Al mattino, sul Mac, c'erano 17 minuti di video su 540. Il registro
dell'alimentazione di macOS dice perché:

    02:30:37  Entering Sleep state due to 'Sleep Service Back to Sleep' … Using Batt (Charge:50%) 904 secs
    03:18:52  Entering Sleep state … 1035 secs
                                  … ventinove volte, almeno sei ore e mezza

Dormiva un quarto d'ora per volta e si svegliava **due secondi**. Mirto, in quelle ore, è vissuto due
secondi ogni quarto d'ora: non sorvegliava niente.

**E non è che non lo avesse chiesto.** Per tutta la notte ``caffeinate`` ha tenuto tre richieste —
``PreventUserIdleSystemSleep``, ``PreventSystemSleep``, ``PreventDiskIdle`` — con tanto di scritta
«THE CAFFEINATE TOOL IS PREVENTING SLEEP». Col coperchio chiuso e a batteria macOS le ignora. Mirto
però scriveva nel registro «Sospensione del Mac disattivata finché Mirto è attivo», e nelle
impostazioni la casella «Impedisci la sospensione del computer» era spuntata.

**Era una rassicurazione falsa, ed è il difetto peggiore che un programma di sorveglianza possa
avere**: non produce un guasto che si vede, produce una notte che nessuno ha guardato, e di cui non
ti accorgi mai.

Da qui la regola di questo pezzo: **non si chiede al sistema se dormirà, si guarda se ha dormito.**
Un giro che doveva durare quindici secondi e ne è durati novecento è un fatto che nessuna
dichiarazione può smentire, e si misura allo stesso modo su un Mac col coperchio chiuso, su un
Windows che va in ibernazione e su un fisso che qualcuno ha sospeso.
"""

from __future__ import annotations

from ..i18n import _

PASSO = 15.0
# Oltre questo scarto non è lentezza, è sonno. Il giro della manutenzione dura quindici secondi: una
# macchina carica può arrivare in ritardo di qualche secondo, non di un minuto e mezzo. E dall'altra
# parte il sonno più corto visto quella notte è stato di novecento secondi: in mezzo c'è un abisso,
# e la soglia sta comoda dentro l'abisso.
SOGLIA = 90.0
FINESTRA = 12 * 3600.0


class Sonno:
    """Tiene il conto dei sonni di questo computer dentro una finestra mobile.

    Non legge orologi di sua iniziativa e non parla col sistema operativo: gli si dice che ora è, e
    risponde. Così si prova per intero su un tavolo, senza addormentare niente.
    """

    def __init__(self, soglia: float = SOGLIA, finestra: float = FINESTRA, passo: float = PASSO):
        self.soglia = soglia
        self.finestra = finestra
        self.passo = passo
        self.dormite: list[tuple[float, float]] = []   # (quando si è svegliato, quanto ha dormito)
        self._ultimo: float | None = None

    def batti(self, adesso: float) -> float:
        """Un giro è passato di qui. Restituisce quanto si è dormito, 0 se il giro è stato normale."""
        prima, self._ultimo = self._ultimo, adesso
        if prima is None:
            return 0.0           # il primo giro non ha un prima: non si misura un salto sul nulla
        salto = adesso - prima
        if salto < self.soglia:
            return 0.0
        dormito = salto - self.passo
        self.dormite.append((adesso, dormito))
        self._pota(adesso)
        return dormito

    def _pota(self, adesso: float) -> None:
        limite = adesso - self.finestra
        self.dormite = [(q, d) for q, d in self.dormite if q >= limite]

    def secondi(self, adesso: float) -> float:
        """Secondi dormiti dentro la finestra."""
        self._pota(adesso)
        return sum(d for _q, d in self.dormite)

    def ore(self, adesso: float) -> float:
        return self.secondi(adesso) / 3600.0

    def quante(self, adesso: float) -> int:
        self._pota(adesso)
        return len(self.dormite)

    def in_parole(self, adesso: float) -> str:
        """Una riga per *Sistema*, vuota quando non c'è niente da dire.

        Si dice **quanto** e **quante volte**, non «questo computer si sospende»: la prima è una
        misura, la seconda è un'opinione sul futuro. E si dice cosa vuol dire, perché «ha dormito»
        da solo non allarma nessuno: quello che conta è che in quelle ore non sorvegliava.

        Il tempo è scritto in ore **e** minuti invece di affidarlo a `diagnosi.da_quanto`, che dice
        bene da quanto è acceso un nodo ma arrotonda a un'unica unità: «6 ore» per sei ore e
        trentadue minuti nasconderebbe mezz'ora di casa non guardata, e qui è proprio quello il
        numero di cui si parla.
        """
        secondi = int(self.secondi(adesso))
        if secondi < self.soglia:
            return ""
        ore, minuti = secondi // 3600, (secondi % 3600) // 60
        quanto = (_('{ore} ore e {minuti} minuti', ore=ore, minuti=minuti) if ore
                  else _('{minuti} minuti', minuti=minuti))
        finestra = int(self.finestra / 3600)
        if self.quante(adesso) == 1:
            return _('Questo computer ha dormito {quanto} nelle ultime {finestra} ore: '
                     'in quel tempo non sorvegliava.', quanto=quanto, finestra=finestra)
        return _('Questo computer ha dormito {quanto} in tutto nelle ultime {finestra} ore, in '
                 '{volte} riprese: in quel tempo non sorvegliava.',
                 quanto=quanto, finestra=finestra, volte=self.quante(adesso))
