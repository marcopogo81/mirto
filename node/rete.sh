#!/bin/sh
# Battito e guardia della rete del nodo Mirto. Lo tiene acceso mirto-rete.service e batte da sé.
# Per leggere il risultato:   journalctl -u mirto-rete --since "ieri 23:00" --output cat
#
# **Batte da sé invece di farsi riaccendere da un timer.** Prima era un timer al minuto, e systemd
# scriveva tre righe sue a ogni accensione («Starting…», «Deactivated successfully», «Finished…»):
# quattromilatrecento righe di rumore al giorno contro millequattrocento utili. Il 7/12, il giorno
# stesso in cui è nato, il registro era già illeggibile — e un registro illeggibile non serve la notte
# in cui serve. Un servizio acceso che dorme sessanta secondi scrive solo le righe sue.
#
# 1. **Una riga al minuto.** Il giorno dopo si sa se il nodo era vivo mentre Mirto non lo vedeva, e
#    quanto era forte il segnale mentre se ne andava. Un nodo tranquillo non scrive niente per ore, e
#    un silenzio non dice di chi è: queste righe sì.
# 2. **Se il router non risponde, si riprova da soli.** Prima riassociare la radio, poi riavviare
#    NetworkManager, e solo alla fine riavviare il nodo: dal rimedio più leggero al più brutale.
# 3. **Se il router risponde ma le mie porte sono chiuse, si riprova da soli allo stesso modo.**
#    L'8/12 il nodo è stato irraggiungibile venti minuti *vedendo il router per tutto il tempo*: il
#    guasto era di qua, e la prima domanda da sola era cieca. Vedi «la seconda domanda», più sotto.
#
# La scala è fatta di minuti perché un buco di uno o due minuti rientra da sé — il 5/12 è rientrato
# sette volte su dieci — e un rimedio dato troppo presto spegne la casa invece di curarla.
# Gli stessi minuti per le due scale: il guasto è diverso, ma la ragione dell'attesa è la stessa.
RIASSOCIA=3        # minuti di guasto prima del primo rimedio  (riassociare la radio / rialzare le porte)
RINNOVA=6          # … prima del secondo, più pesante          (NetworkManager / un altro tentativo)
RIAVVIA=10         # … prima di riavviare la macchina

# **Un ping che scade non vuol dire «non risponde»: vuol dire «più lento di così».**
#
# Il 12/12 questa guardia ha scritto `risponde=no` per 190 minuti, ha riassociato la radio, ha
# riavviato NetworkManager e ha riavviato il nodo due volte. Il router rispondeva per tutto il tempo:
# ci metteva tre secondi. Con `-W 2` un router così è muto per definizione, e il rimedio è scattato su
# un collegamento che funzionava. *Un rimedio non deve poter diventare il guasto, e nemmeno una
# misura* — e questa misura era peggio: diceva una cosa per un'altra.
#
# Nessuno poteva accorgersene, perché il battito scriveva un sì/no e mai **quanti millisecondi**. Un
# numero dice da sé le tre cose diverse che il sì/no appiattiva in una:
#
#   ping=3ms      collegamento sano
#   ping=2964ms   il router c'è, ma a questa latenza non passa un video
#   ping=-        il router non ha risposto entro PAZIENZA secondi: quello è un buco
#
# La pazienza sta sopra i tre secondi visti il 12/12, perché la domanda della prima scala è «esisti?»,
# non «sei in forma?»: alla seconda risponde il numero, e la risposta non è un riavvio.
PAZIENZA=5
# Dove si lascia il numero per chi lo deve leggere senza lanciare processi: `stato_rete` lo prende da
# qui e lo passa a Mirto, che lo dice in parole. La misura si fa una volta sola, nel posto dove si
# faceva già — due posti che misurano la stessa cosa non vanno mai d'accordo. In /run perché un numero
# vecchio è una bugia: al riavvio deve sparire, e chi lo legge ne guarda comunque l'età.
RITARDO="${MIRTO_RETE_RITARDO:-/run/mirto-rete-ritardo}"
# Gli altri fatti della radio, per gli stessi lettori e per la stessa ragione: **vivevano solo nel
# registro del nodo.** Il 12/12 la banda è stata il legame più forte di tutta la giornata (tutti i
# 184 buchi sui 2,4 GHz, zero sui 5) e l'8/12 il Mac era finito da sé sulla radio di un ripetitore —
# stesso nome di rete, un'altra antenna. Chi guardava Mirto non poteva vedere né l'una né l'altra
# cosa: vedeva «Wi-Fi, 47 %». Un file a parte dal ritardo perché è un'altra misura, e perché quello
# è già in mano a chi lo legge: non si cambia la forma di una cosa appena verificata sul ferro.
RADIO_FATTI="${MIRTO_RETE_RADIO:-/run/mirto-rete-radio}"
NON_PIU_DI_UNO=3600   # secondi fra due riavvii della macchina decisi da qui
OGNI="${MIRTO_RETE_OGNI:-60}"   # secondi fra due battiti

# I due posti dove si tiene il conto. Si possono spostare — le prove lo fanno — ma di serie sono questi.
# Il conto dei minuti sta in /run perché si deve azzerare al riavvio: è il buco in corso, non la storia.
# La memoria dell'ultimo riavvio invece deve sopravvivere proprio al riavvio che ha deciso lei.
CONTO="${MIRTO_RETE_CONTO:-/run/mirto-rete-buco}"
MEMORIA="${MIRTO_RETE_MEMORIA:-/var/lib/mirto-node/ultimo-riavvio-rete}"
# Il conto della seconda domanda sta accanto al primo, e come il primo si azzera al riavvio.
SORDINA="${MIRTO_RETE_SORDINA:-/run/mirto-rete-sordo}"
CONFIGURAZIONE="${MIRTO_RETE_CONF:-/etc/mirto-node/node.toml}"
# Il segnale che `install.sh` accende mentre gira. Sta in /run perché deve sparire al riavvio da sé, e
# scade comunque dopo venti minuti: un'installazione interrotta non deve zittire la guardia per sempre.
SEGNALE_INSTALLO="${MIRTO_RETE_INSTALLO:-/run/mirto-installazione}"
INSTALLO_SCADE=1200

# **Il riavvio è l'ultima carta, e va data con parsimonia.** Se è il router di casa a essere spento,
# riavviarsi ogni dieci minuti non lo riaccende: consuma la microSD e tiene la casa senza camera
# proprio mentre non c'è nessuno. Uno all'ora: se la rete torna, il nodo c'è; se non torna, almeno il
# nodo non si distrugge aspettandola. Le due scale — quella del router muto e quella delle porte
# chiuse — si contano a parte ma **condividono questa memoria**: due scale con due memorie fanno due
# riavvii all'ora, e il risparmio sulla microSD sarebbe finto.
riavvia_una_volta_all_ora() {
  ORA="$(date +%s)"
  PRIMA=0
  [ -f "$MEMORIA" ] && PRIMA="$(cat "$MEMORIA" 2>/dev/null || echo 0)"
  if [ "$((ORA - PRIMA))" -gt "$NON_PIU_DI_UNO" ]; then
    echo "$1: riavvio il nodo."
    mkdir -p "$(dirname "$MEMORIA")" 2>/dev/null || true
    echo "$ORA" > "$MEMORIA" 2>/dev/null || true
    systemctl reboot
  else
    echo "$1, ma ho già riavviato meno di un'ora fa: aspetto."
  fi
}

un_giro() {
  RADIO="$(iw dev 2>/dev/null | awk '/Interface/ {print $2; exit}')"
  SSID="-"; SEGNALE="-"; BSSID="-"; FREQ="-"
  if [ -n "$RADIO" ]; then
    LINK="$(iw dev "$RADIO" link 2>/dev/null)"
    case "$LINK" in
      *"Not connected"*) SSID="staccata" ;;
      *) SSID="$(printf '%s\n' "$LINK" | sed -n 's/.*SSID: *//p' | head -1)"
         SEGNALE="$(printf '%s\n' "$LINK" | sed -n 's/.*signal: *\(-*[0-9]*\).*/\1/p' | head -1)"
         # **Il BSSID e la frequenza, non solo l'SSID.** La sera dell'8/12 il Mac si era messo da sé
         # sulla rete «_ext» del ripetitore: lo stesso nome, un'altra radio. Con il solo SSID nel
         # registro due antenne diverse scrivono la stessa riga, e un salto da una all'altra — che
         # spiegherebbe un buco di venti minuti — resta invisibile. Il BSSID dice *quale* antenna, la
         # frequenza dice se è la banda che passa i muri (2,4 GHz) o quella che non li passa (5 GHz).
         BSSID="$(printf '%s\n' "$LINK" | sed -n 's/.*Connected to *\([0-9a-fA-F:]*\).*/\1/p' | head -1)"
         FREQ="$(printf '%s\n' "$LINK" | sed -n 's/.*freq: *\([0-9]*\).*/\1/p' | head -1)" ;;
    esac
    # **Il segnale da solo è mezza misura, e il 12/12 è stata la metà che non serviva.** In 190 minuti
    # di buco il segnale era identico a quello dei minuti buoni: −74,5 contro −74,4. Un avviso basato
    # sui dBm non avrebbe detto niente, perché il segnale dice quanto forte si sente il router, non
    # quanto è libera l'aria per rispondergli.
    #
    # Il rumore è l'altra metà, e insieme fanno il numero che conta davvero:
    #
    #   segnale −75, rumore −95  →  canale sgombro: se i pacchetti cadono, è il nostro video
    #   segnale −75, rumore −80  →  qualcuno occupa il canale, e il nostro video c'entra poco
    #
    # Marco, il 12/12, davanti a quei buchi: *«possono essere i ladri in zona con un jammer?»*. Un
    # jammer non abbassa il segnale, alza il rumore — quindi era una domanda che il nostro battito non
    # poteva né confermare né smentire. Ora può.
    #
    # `survey dump` e non `scan`: lo scan abbandona il canale per girarli tutti, e farlo ogni minuto
    # vorrebbe dire creare noi il buco che stiamo cercando. Un rimedio non deve poter diventare il
    # guasto, e nemmeno una misura.
    RUMORE="-"; SNR="-"
    if [ -n "$SEGNALE" ] && [ "$SEGNALE" != "-" ]; then
      RUMORE="$(iw dev "$RADIO" survey dump 2>/dev/null \
                | awk '/\[in use\]/ {q=1} q && /noise:/ {print $2; exit}')"
      RUMORE="${RUMORE:--}"
      case "$RUMORE" in
        -[0-9]*) SNR=$((SEGNALE - RUMORE)) ;;
      esac
    fi
  fi
  ROUTER="$(ip route 2>/dev/null | awk '/^default/ {print $3; exit}')"
  RISPONDE=no
  # Il tempo si legge dalla risposta, non dal codice di uscita: «è arrivata una risposta» e «quanto ci
  # ha messo» sono la stessa misura, e chiederle separatamente vorrebbe dire pingare due volte.
  MS="$(                                                                                      \
    [ -n "$ROUTER" ] && ping -c 1 -W "$PAZIENZA" "$ROUTER" 2>/dev/null                        \
      | sed -n 's/.*time=\([0-9][0-9]*\)\(\.[0-9]*\)\{0,1\}[^0-9].*/\1/p' | head -1)"
  [ -n "$MS" ] && RISPONDE=si
  MS="${MS:--}"
  echo "$MS" > "$RITARDO" 2>/dev/null || true
  # La radio, per chi legge lo stato: chi la scrive è già qui e l'ha appena misurata.
  { echo "bssid=${BSSID:--}"
    echo "freq=${FREQ:--}"
    echo "segnale=${SEGNALE:--}"
    echo "rumore=${RUMORE:--}"
    echo "snr=${SNR:--}"
  } > "$RADIO_FATTI" 2>/dev/null || true

  BUCO=0
  if [ "$RISPONDE" = si ]; then
    rm -f "$CONTO"
  else
    [ -f "$CONTO" ] && BUCO="$(cat "$CONTO" 2>/dev/null || echo 0)"
    BUCO=$((BUCO + 1))
    echo "$BUCO" > "$CONTO" 2>/dev/null || true
  fi

  # --- La seconda domanda: «qualcuno può trovarmi e parlarmi?» -------------------------------------
  #
  # La prima domanda — «il router mi risponde?» — guarda una metà sola, e l'8/12 ha guardato la metà
  # sbagliata: il nodo vedeva il router per tutti i venti minuti in cui Mirto non lo vedeva. Un guasto
  # così è asimmetrico, e una guardia che chiede solo «arrivo fuori?» lo dichiara sano.
  #
  # **Non si misura «qualcuno mi ha parlato».** Era la domanda che volevo fare, ed è una trappola: di
  # notte il Mac è spento e nessuno parla col nodo per otto ore. Un rimedio appeso al silenzio
  # riavvierebbe la casa ogni ora *proprio quando tutto va bene* — un rimedio che diventa il guasto,
  # come il `device disconnect` di sotto. Si misurano invece **le mie porte**, che non dipendono da chi
  # c'è dall'altra parte: il mio nome si risolve? Qualcuno ascolta dove Mirto viene a bussare?
  #
  # E si conta «no» solo quando c'è lo strumento per dirlo. Senza `avahi-resolve` il nodo non annuncia
  # per scelta di chi l'ha installato, non per guasto; senza `ss` non lo so e basta. In entrambi i casi
  # «-»: una guardia che scambia «non lo so» per «è rotto» è peggio di nessuna guardia.
  PORTA_MIA="$(sed -n 's/^porta *= *\([0-9]*\).*/\1/p' "$CONFIGURAZIONE" 2>/dev/null | head -1)"
  PORTA_MIA="${PORTA_MIA:-8443}"
  NOME="-"; PORTA="-"
  if [ "$RISPONDE" = si ]; then
    if command -v avahi-resolve >/dev/null 2>&1; then
      NOME=no
      avahi-resolve -4 -n "$(hostname 2>/dev/null).local" >/dev/null 2>&1 && NOME=si
    fi
    if command -v ss >/dev/null 2>&1; then
      PORTA=no
      ss -ltn 2>/dev/null | grep -q ":$PORTA_MIA " && PORTA=si
    fi
  fi

  # **Mentre un'installazione gira, la porta è chiusa per forza.** `install.sh` ferma e ricopia il nodo:
  # per qualche minuto non ascolta nessuno, e non è sordità, è un aggiornamento. Riavviare il nodo lì in
  # mezzo accenderebbe un nodo fatto a metà — un rimedio che diventa il guasto. Il segnale sta in /run,
  # che si svuota al riavvio, e si ignora se è più vecchio di venti minuti: un'installazione interrotta
  # a metà non può zittire la guardia per sempre.
  INSTALLO=no
  if [ -f "$SEGNALE_INSTALLO" ]; then
    NATO="$(date -r "$SEGNALE_INSTALLO" +%s 2>/dev/null || echo 0)"
    [ "$(( $(date +%s) - NATO ))" -lt "$INSTALLO_SCADE" ] && INSTALLO=si
  fi

  SORDO=0
  if [ "$INSTALLO" = si ]; then
    rm -f "$SORDINA"
    [ "$NOME" = no ] || [ "$PORTA" = no ] \
      && echo "Le mie porte sono chiuse ma c'è un'installazione in corso: non è sordità, aspetto."
  elif [ "$RISPONDE" = si ] && { [ "$NOME" = no ] || [ "$PORTA" = no ]; }; then
    [ -f "$SORDINA" ] && SORDO="$(cat "$SORDINA" 2>/dev/null || echo 0)"
    SORDO=$((SORDO + 1))
    echo "$SORDO" > "$SORDINA" 2>/dev/null || true
  else
    rm -f "$SORDINA"
  fi

  # L'alimentazione nella stessa riga: un calo di tensione spegne la radio prima di spegnere il nodo, e
  # `throttled` diverso da 0x0 lo dice. Senza questo, davanti a un buco non si saprebbe distinguere una
  # radio capricciosa da un alimentatore che non ce la fa.
  printf 'vivo da %ss  radio=%s ssid=%s bssid=%s freq=%sMHz segnale=%s dBm rumore=%s dBm snr=%s  router=%s risponde=%s ping=%sms  buco=%smin  nome=%s porta%s=%s sordo=%smin  alimentazione=%s %s\n' \
    "$(cut -d. -f1 /proc/uptime 2>/dev/null || echo '?')" "${RADIO:--}" "${SSID:--}" "${BSSID:--}" \
    "${FREQ:--}" "$SEGNALE" "${RUMORE:--}" "${SNR:--}" \
    "${ROUTER:--}" "$RISPONDE" "$MS" "$BUCO" "$NOME" "$PORTA_MIA" "$PORTA" "$SORDO" \
    "$(vcgencmd get_throttled 2>/dev/null | cut -d= -f2 || true)" \
    "$(vcgencmd measure_temp 2>/dev/null | cut -d= -f2 || true)"

  if [ "$SORDO" -gt 0 ]; then
    # Gli stessi minuti della prima scala, per la stessa ragione: due minuti di porta chiusa durante un
    # riavvio di mediamtx o un ricarico della configurazione rientrano da sé.
    if [ "$SORDO" -eq "$RIASSOCIA" ] || [ "$SORDO" -eq "$RINNOVA" ]; then
      if [ "$NOME" = no ]; then
        echo "Il router risponde ma il mio nome non si risolve da $SORDO minuti: riavvio avahi."
        systemctl restart avahi-daemon >/dev/null 2>&1 || true
      fi
      if [ "$PORTA" = no ]; then
        echo "Il router risponde ma nessuno ascolta sulla porta $PORTA_MIA da $SORDO minuti: riavvio il nodo."
        systemctl restart mirto-node >/dev/null 2>&1 || true
      fi
    elif [ "$SORDO" -ge "$RIAVVIA" ]; then
      riavvia_una_volta_all_ora "Il router risponde ma nessuno può trovarmi da $SORDO minuti"
    fi
  fi

  [ "$BUCO" -eq 0 ] && return 0

  if [ "$BUCO" -eq "$RIASSOCIA" ]; then
    echo "Niente router da $BUCO minuti: riassocio la radio."
    # **Mai `nmcli device disconnect`.** Mette la scheda in «scollegata a mano», e in quello stato
    # NetworkManager non si riconnette piu da solo: se il `connect` che segue fallisce - per esempio
    # perche proprio in quel momento il router non ce - la radio resta giu per decisione, non per
    # guasto, e ci resta finche qualcuno non la rialza. **Un rimedio non deve poter diventare il
    # guasto.** `connection up` riattiva il profilo - riassocia se e gia su, collega se e giu - e non
    # mette mai la scheda in quello stato. Scritto l8/12, dopo averlo raccontato a Marco come rischio
    # che mi ero preso senza dirglielo.
    if [ -n "$RADIO" ] && command -v nmcli >/dev/null 2>&1; then
      PROFILO="$(nmcli -t -g GENERAL.CONNECTION device show "$RADIO" 2>/dev/null)"
      if [ -n "$PROFILO" ] && [ "$PROFILO" != "--" ]; then
        nmcli connection up "$PROFILO" >/dev/null 2>&1 || true
      else
        nmcli device connect "$RADIO" >/dev/null 2>&1 || true
      fi
    elif [ -n "$RADIO" ]; then
      # nodo senza NetworkManager (Pi OS vecchio, o rete configurata a mano): si spegne e riaccende
      ip link set "$RADIO" down >/dev/null 2>&1 || true
      ip link set "$RADIO" up >/dev/null 2>&1 || true
    fi
  elif [ "$BUCO" -eq "$RINNOVA" ]; then
    echo "Niente router da $BUCO minuti: riavvio chi gestisce la rete."
    systemctl restart NetworkManager >/dev/null 2>&1 \
      || systemctl restart wpa_supplicant >/dev/null 2>&1 || true
  elif [ "$BUCO" -ge "$RIAVVIA" ]; then
    riavvia_una_volta_all_ora "Niente router da $BUCO minuti"
  fi
}

# Con «--sempre» (è così che lo accende il servizio) non torna più: batte, dorme, ribatte. Senza, fa un
# giro solo ed esce — è la forma in cui lo provano le prove, e quella con cui si guarda com è adesso.
if [ "${1:-}" = --sempre ]; then
  while : ; do
    un_giro
    sleep "$OGNI"
  done
else
  un_giro
fi
exit 0
