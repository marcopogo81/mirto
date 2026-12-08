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
#
# La scala è fatta di minuti perché un buco di uno o due minuti rientra da sé — il 5/12 è rientrato
# sette volte su dieci — e un rimedio dato troppo presto spegne la casa invece di curarla.
RIASSOCIA=3        # minuti senza router prima di riassociare la radio
RINNOVA=6          # … prima di riavviare NetworkManager
RIAVVIA=10         # … prima di riavviare il nodo
NON_PIU_DI_UNO=3600   # secondi fra due riavvii decisi da qui
OGNI="${MIRTO_RETE_OGNI:-60}"   # secondi fra due battiti

# I due posti dove si tiene il conto. Si possono spostare — le prove lo fanno — ma di serie sono questi.
# Il conto dei minuti sta in /run perché si deve azzerare al riavvio: è il buco in corso, non la storia.
# La memoria dell'ultimo riavvio invece deve sopravvivere proprio al riavvio che ha deciso lei.
CONTO="${MIRTO_RETE_CONTO:-/run/mirto-rete-buco}"
MEMORIA="${MIRTO_RETE_MEMORIA:-/var/lib/mirto-node/ultimo-riavvio-rete}"

un_giro() {
  RADIO="$(iw dev 2>/dev/null | awk '/Interface/ {print $2; exit}')"
  SSID="-"; SEGNALE="-"
  if [ -n "$RADIO" ]; then
    LINK="$(iw dev "$RADIO" link 2>/dev/null)"
    case "$LINK" in
      *"Not connected"*) SSID="staccata" ;;
      *) SSID="$(printf '%s\n' "$LINK" | sed -n 's/.*SSID: *//p' | head -1)"
         SEGNALE="$(printf '%s\n' "$LINK" | sed -n 's/.*signal: *\(-*[0-9]*\).*/\1/p' | head -1)" ;;
    esac
  fi
  ROUTER="$(ip route 2>/dev/null | awk '/^default/ {print $3; exit}')"
  RISPONDE=no
  [ -n "$ROUTER" ] && ping -c 1 -W 2 "$ROUTER" >/dev/null 2>&1 && RISPONDE=si

  BUCO=0
  if [ "$RISPONDE" = si ]; then
    rm -f "$CONTO"
  else
    [ -f "$CONTO" ] && BUCO="$(cat "$CONTO" 2>/dev/null || echo 0)"
    BUCO=$((BUCO + 1))
    echo "$BUCO" > "$CONTO" 2>/dev/null || true
  fi

  # L'alimentazione nella stessa riga: un calo di tensione spegne la radio prima di spegnere il nodo, e
  # `throttled` diverso da 0x0 lo dice. Senza questo, davanti a un buco non si saprebbe distinguere una
  # radio capricciosa da un alimentatore che non ce la fa.
  printf 'vivo da %ss  radio=%s ssid=%s segnale=%s dBm  router=%s risponde=%s  buco=%smin  alimentazione=%s %s\n' \
    "$(cut -d. -f1 /proc/uptime 2>/dev/null || echo '?')" "${RADIO:--}" "${SSID:--}" "$SEGNALE" \
    "${ROUTER:--}" "$RISPONDE" "$BUCO" \
    "$(vcgencmd get_throttled 2>/dev/null | cut -d= -f2 || true)" \
    "$(vcgencmd measure_temp 2>/dev/null | cut -d= -f2 || true)"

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
    # **Il riavvio è l'ultima carta, e va data con parsimonia.** Se è il router di casa a essere spento,
    # riavviarsi ogni dieci minuti non lo riaccende: consuma la microSD e tiene la casa senza camera
    # proprio mentre non c'è nessuno. Uno all'ora: se la rete torna, il nodo c'è; se non torna, almeno il
    # nodo non si distrugge aspettandola.
    ORA="$(date +%s)"
    PRIMA=0
    [ -f "$MEMORIA" ] && PRIMA="$(cat "$MEMORIA" 2>/dev/null || echo 0)"
    if [ "$((ORA - PRIMA))" -gt "$NON_PIU_DI_UNO" ]; then
      echo "Niente router da $BUCO minuti: riavvio il nodo."
      mkdir -p "$(dirname "$MEMORIA")" 2>/dev/null || true
      echo "$ORA" > "$MEMORIA" 2>/dev/null || true
      systemctl reboot
    else
      echo "Niente router da $BUCO minuti, ma ho già riavviato meno di un'ora fa: aspetto."
    fi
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
