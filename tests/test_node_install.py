"""Strumenti di installazione del nodo: sezione [camera], configurazione di MediaMTX, credenziali."""
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "node"))

from mirto_node import install_tools as it  # noqa: E402

from tests.test_node_cli import bash_che_funziona, solo_sul_pinguino  # noqa: E402


class CameraNonVistaTest(unittest.TestCase):
    """Una camera attiva che il sistema non vede deve dirlo, e dire cosa fare.

    Trovato provando il 20/10: il flat era mezzo fuori sede. Mirto diceva «can't open the camera»,
    MediaMTX «selected camera is not available», e il verdetto vero («libcamera interfaces=0», nessuna
    riga in dmesg) stava due livelli sotto. Il nodo lo sapeva — `detect_sensor()` restituiva vuoto — e
    lo diceva in una riga fra cento: «Camera: non rilevata».
    """

    def test_a_camera_the_system_cannot_see_is_announced_loudly(self):
        msg = it.riga_camera("")
        self.assertIn("ATTENZIONE", msg)
        self.assertIn("NON la vede", msg)
        self.assertIn("flat", msg, "senza il rimedio l'avviso non serve a niente")
        self.assertIn("mirto-nodo camera", msg, "e serve la via d'uscita: spegnerla")
        self.assertIn("rpicam-hello", msg, "e come controllare se il rimedio ha funzionato")

    def test_a_camera_that_works_says_only_the_sensor(self):
        msg = it.riga_camera("imx219", noir=True, tuning="/x/imx219_noir.json")
        self.assertEqual(msg, "Camera: imx219 · NoIR · /x/imx219_noir.json")
        self.assertNotIn("ATTENZIONE", msg)


class InstallToolsTest(unittest.TestCase):
    def test_prepare_config_keeps_noir(self):
        with tempfile.TemporaryDirectory() as d:
            toml = Path(d, "node.toml")
            toml.write_text('nome = "Ingresso"\n')
            old = Path(d, "mediamtx.yml")
            old.write_text("rpiCameraTuningFile: /usr/share/libcamera/ipa/rpi/vc4/imx219_noir.json\n")
            self.assertTrue(it.prepare_config(toml, old))
            self.assertIn("noir = true", toml.read_text())
            self.assertFalse(it.prepare_config(toml, old))  # non la duplica
            self.assertEqual(toml.read_text().count("[camera]"), 1)

    def test_mediamtx_yaml(self):
        y = it.mediamtx_yaml(dict(it.CAMERA_DEFAULTS, fps=10), "mirto", "abc123", "/x/imx219_noir.json")
        for needle in ("rtspTransports: [tcp]", "moq: no", "user: mirto", "pass: abc123", "action: read",
                       "source: rpiCamera", "rpiCameraFPS: 10", "rpiCameraBitrate: 1500000", "rpiCameraIDRPeriod: 20", "rpiCameraTuningFile: /x/imx219_noir.json"):
            self.assertIn(needle, y)
        self.assertNotIn("action: publish", y)  # nessuno può pubblicare da fuori
        self.assertNotIn("TuningFile", it.mediamtx_yaml(it.CAMERA_DEFAULTS, "u", "p"))

    def test_tuning_and_sensor(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "vc4").mkdir()
            (root / "vc4" / "imx219_noir.json").write_text("{}")
            self.assertEqual(it.tuning_file("imx219", True, "Raspberry Pi 4 Model B", root),
                             str(root / "vc4" / "imx219_noir.json"))
            self.assertEqual(it.tuning_file("imx219", False, "Raspberry Pi 4 Model B", root), "")
            self.assertEqual(it.tuning_file("imx219", True, "Raspberry Pi 5 Model B", root), "")  # pisp assente
        out = "Available cameras\n-----------------\n0 : imx219 [3280x2464 10-bit RGGB] (/base/…)\n"
        run = lambda *a, **k: types.SimpleNamespace(stdout=out, stderr="")  # noqa: E731
        self.assertEqual(it.detect_sensor(run), "imx219")

    def test_credentials(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "rtsp")
            f.write_text("mirto:0a1b2c\n")
            self.assertEqual(it.read_credentials(f), ("mirto", "0a1b2c"))
            f.write_text("mirto:con spazi\n")
            with self.assertRaises(ValueError):
                it.read_credentials(f)


if __name__ == "__main__":
    unittest.main()


class ServizioSenzaRootTest(unittest.TestCase):
    """S-03: il servizio del nodo non gira più da root.

    Il server HTTPS ascolta su tutta la rete di casa ed esegue `aplay`, `bluetoothctl` e scrive
    nei LED. Finché girava da root, un errore qualsiasi in quel codice era un errore da root.
    """

    NODE = ROOT / "node"
    INSTALL = (ROOT / "node" / "install.sh").read_text(encoding="utf-8")

    def unit(self, nome: str) -> str:
        """Il testo della unit come l'installer la scrive (fra «cat > …» e «UNIT»)."""
        inizio = self.INSTALL.index(f"cat > /etc/systemd/system/{nome} <<UNIT")
        return self.INSTALL[inizio:self.INSTALL.index("\nUNIT", inizio)]

    def test_the_service_has_a_user_of_its_own(self):
        self.assertIn("useradd --system --no-create-home --shell /usr/sbin/nologin", self.INSTALL)
        unit = self.unit("mirto-node.service")
        self.assertIn("User=$NODE_USER", unit)
        self.assertIn("Group=$NODE_USER", unit)

    def test_the_unit_gives_up_the_powers_it_does_not_need(self):
        unit = self.unit("mirto-node.service")
        for riga in ("NoNewPrivileges=yes", "CapabilityBoundingSet=", "ProtectKernelTunables=yes",
                     "RestrictSUIDSGID=yes", "ProtectSystem=full", "ProtectHome=yes"):
            self.assertIn(riga, unit, riga)
        self.assertIn("ReadWritePaths=$CONF", unit)
        self.assertNotIn("/boot/firmware", unit,
                         "la microSD non è più scrivibile dal servizio: la tocca il servizio da root")

    def test_the_led_is_still_writable_after_the_hardening(self):
        """ProtectKernelTunables rende /sys di sola lettura: il LED va riaperto per nome.

        Trovato sul nodo vero: permessi giusti sul file, gruppo giusto, e «luce di prova» che non
        faceva niente. L'irrobustimento aveva chiuso fuori l'unica cosa che il nodo scrive in /sys.
        """
        unit = self.unit("mirto-node.service")
        if "ProtectKernelTunables=yes" not in unit:
            return  # senza quella protezione /sys resta scrivibile: niente da riaprire
        self.assertIn("/sys/class/leds/ACT", unit,
                      "con /sys di sola lettura il LED non si accende, qualunque siano i permessi")
        self.assertIn("-/sys/class/leds/", unit, "con il «-»: su un dispositivo senza quel LED si parte lo stesso")

    def test_only_the_groups_it_really_uses(self):
        self.assertIn("for g in audio bluetooth video gpio; do", self.INSTALL,
                      "audio per la cassa, bluetooth per la sirena, video per la camera")
        self.assertIn("SupplementaryGroups=$GROUPS_NODE", self.unit("mirto-node.service"))

    def test_the_configuration_belongs_to_the_service(self):
        self.assertIn('chown -R "$NODE_USER:$NODE_USER" "$CONF"', self.INSTALL)
        self.assertIn('install -d -m 700 -o "$NODE_USER" -g "$NODE_USER" "$CONF"', self.INSTALL)

    def test_the_led_rule_only_touches_files_that_always_exist(self):
        regola = (self.NODE / "99-mirto-leds.rules").read_text(encoding="utf-8")
        self.assertIn('SUBSYSTEM=="leds"', regola)
        self.assertIn("mirto-node", regola)
        self.assertIn("trigger", regola, "è l'unico file che il nodo scrive, ed esiste sempre")
        self.assertNotIn("brightness", regola,
                         "scrivere la luminosità non comanda il LED verde: non serve il permesso")
        for mai in ("delay_on", "delay_off"):
            self.assertNotIn(f"/{mai}", regola,
                             "esiste solo mentre il trigger è «timer»: la regola non lo troverebbe")
        self.assertIn("/etc/udev/rules.d/99-mirto-leds.rules", self.INSTALL)

    def test_the_microsd_is_handled_by_a_root_service(self):
        script = (self.NODE / "boot-segnali.sh").read_text(encoding="utf-8")
        for lavoro in ("mirto-abbina", "pin-da-mostrare", "pin-da-togliere", "camera-da-applicare"):
            self.assertIn(lavoro, script, lavoro)
        self.assertIn("boot-segnali.sh", self.INSTALL)
        percorso = self.unit("mirto-boot-segnali.path")
        for lavoro in ("/boot/firmware/mirto-abbina", "$CONF/pin-da-mostrare", "$CONF/pin-da-togliere",
                       "$CONF/camera-da-applicare"):
            self.assertIn(f"PathExists={lavoro}", percorso, lavoro)
        self.assertIn("Type=oneshot", self.unit("mirto-boot-segnali.service"))

    def test_every_job_of_the_root_service_is_actually_watched(self):
        """Un biglietto che nessuno aspetta resta lì: «registrazioni-da-preparare» era così.

        Il servizio da root parte da mirto-boot-segnali.path, che elenca i file da aspettare: se il
        programma lascia un biglietto che non è in quell'elenco, viene eseguito solo per caso — al
        riavvio, o quando arriva uno degli altri. Trovato il 20/10 scrivendo «nome-da-applicare», che dal 21/10 non esiste più.
        """
        script = (self.NODE / "boot-segnali.sh").read_text(encoding="utf-8")
        percorso = self.unit("mirto-boot-segnali.path")
        # i biglietti sono quelli che lo script *aspetta* («[ -s "$CONF/x" ]»), non quelli che scrive
        biglietti = set(re.findall(r'\[ -[se] "\$CONF/([a-z-]+)" \]', script))
        self.assertIn("pin-da-mostrare", biglietti, "la prova non sta leggendo i biglietti giusti")
        attesi = set(re.findall(r'PathExists=\$CONF/([a-z-]+)', percorso))
        self.assertEqual(biglietti - attesi, set(), "biglietti che il servizio non aspetta")

    def test_only_a_mount_point_already_in_fstab_can_be_mounted(self):
        """Il biglietto che rimonta il disco non deve poter far montare qualcosa di nuovo.

        Il nodo gira senza privilegi: tutto quello che chiede a root passa da un file, e un file lo
        puo\' scrivere anche qualcos\'altro. Qui root accetta solo un punto di mount che in
        /etc/fstab c\'e\' gia\', cioe\' un disco che qualcuno ha scelto dal pannello.
        """
        script = (self.NODE / "boot-segnali.sh").read_text(encoding="utf-8")
        self.assertIn("disco-da-rimontare", script)
        self.assertIn("/etc/fstab", script, "il controllo e\' che quel punto stia gia\' in fstab")
        self.assertIn('[ "${PUNTO#/}" != "$PUNTO" ]', script, "e che sia un percorso completo")
        dopo = script.index('if [ -s "$CONF/disco-da-rimontare" ]')
        self.assertIn("mountpoint -q", script[dopo:dopo + 1400],
                      "gia' montato: non si rimonta sopra")

    def test_the_node_code_does_not_call_what_windows_has_not(self):
        """Il nodo gira solo su Linux, ma le sue prove girano anche su Windows.

        Il 22/10 la CI e' morta li': `os.statvfs` su Windows non esiste, e il codice lo chiamava sempre.
        Non e' un capriccio della CI - e' il modo in cui ci si accorge che una funzione di sistema e'
        stata usata senza chiedersi dove giri. Chi serve davvero si cerca con `getattr` e si usa se c'e'.
        """
        import re as _re

        sospette = ("statvfs", "geteuid", "getuid", "chown", "fchown", "setuid")
        # cli.py resta fuori: «mirto-nodo» e' un comando che gira solo sul Raspberry, chiede
        # l'amministratore nella prima riga di main() e nessuna prova lo esegue. Qui si guardano i
        # moduli di cui le prove chiamano davvero le funzioni, su tutti e tre i sistemi.
        colpevoli = []
        for file in sorted((self.NODE / "mirto_node").glob("*.py")):
            if file.name == "cli.py":
                continue
            testo = file.read_text(encoding="utf-8")
            for nome in sospette:
                for m in _re.finditer(rf"\bos\.{nome}\(", testo):
                    riga = testo.count("\n", 0, m.start()) + 1
                    intorno = testo[max(0, m.start() - 400):m.start()]
                    if f'"{nome}"' in intorno or "try:" in intorno.rsplit("\n", 6)[0]:
                        continue       # cercata con getattr, o gia' dentro un try
                    colpevoli.append(f"{file.name}:{riga} os.{nome}")
        self.assertEqual(colpevoli, [],
                         "su Windows queste non ci sono tutte: cercale con getattr, o mettile in un "
                         "try, altrimenti e' la suite a morire e non si capisce perche'")

    def test_a_dead_mount_is_removed_before_remounting(self):
        """Finche\' il mount morto e\' li\', «mount» non puo\' rimetterci niente sopra."""
        script = (self.NODE / "boot-segnali.sh").read_text(encoding="utf-8")
        dopo = script.index('if [ -s "$CONF/disco-da-rimontare" ]')
        blocco = script[dopo:dopo + 1200]
        self.assertIn("findmnt -no SOURCE", blocco, "si guarda quale dispositivo e\' montato li\'")
        self.assertIn('[ ! -e "$SORGENTE" ]', blocco, "e se quel dispositivo non c\'e\' piu\'...")
        self.assertIn("umount -l", blocco, "...il mount morto si toglie")
        self.assertLess(blocco.index("umount -l"), blocco.index('mount "$PUNTO"'),
                        "prima si toglie quello morto, poi si rimonta")

    def test_the_recordings_stay_deletable_by_the_node(self):
        self.assertIn('chmod 2775 "$REC_DIR" "$REC_DIR/cam"', self.INSTALL,
                      "setgid e gruppo in scrittura: cancellare dipende dai permessi della cartella")
        self.assertIn('usermod -aG mediamtx "$NODE_USER"', self.INSTALL)
        self.assertIn("/etc/tmpfiles.d/mirto-node.conf", self.INSTALL,
                      "al riavvio, e su un disco rimontato, i permessi vanno rifatti")
        script = (self.NODE / "boot-segnali.sh").read_text(encoding="utf-8")
        self.assertIn("registrazioni-da-preparare", script)
        self.assertIn('case "$CARTELLA" in', script,
                      "il percorso arriva da un file: va controllato prima di passarlo a chown")

    def test_a_disk_without_unix_permissions_does_not_kill_the_installation(self):
        """22/10, difetto vero: una chiavetta vfat ha fermato l'aggiornamento al passo 4/8.

        «chmod: Operation not permitted» su `/mnt/mirto-reg`, e con `set -e` l'installazione e' morta
        li'. Su vfat e exfat proprietario e setgid non esistono — li decide il mount, uguali per tutti i
        file — quindi chown e chmod devono poter fallire senza portarsi via tutto il resto.
        """
        self.assertIn('chown -R mediamtx:mediamtx "$REC_DIR" 2>/dev/null', self.INSTALL,
                      "su un disco senza permessi Unix chown fallisce: non deve essere fatale")
        self.assertIn('chmod 2775 "$REC_DIR" "$REC_DIR/cam" 2>/dev/null', self.INSTALL)
        self.assertIn("vfat/exfat", self.INSTALL, "quando succede va detto, non nascosto")
        dentro = self.INSTALL.index('chown -R mediamtx:mediamtx "$REC_DIR"')
        self.assertIn("if ", self.INSTALL[dentro - 60:dentro],
                      "chown e chmod stanno dentro un «if»: il ramo che fallisce prosegue")
        self.assertIn("rm -f /etc/tmpfiles.d/mirto-node.conf", self.INSTALL,
                      "senza permessi Unix, tmpfiles.d riproverebbe a ogni avvio e fallirebbe a ogni avvio")

    def test_the_camera_is_never_left_off_when_the_installation_dies(self):
        """Un aggiornamento puo' fallire; non puo' lasciare una casa senza camera.

        install.sh spegne MediaMTX per liberare la camera e la riaccende cinquanta righe piu' sotto. Il
        22/10 e' morto in mezzo e il nodo e' rimasto senza stream finche' qualcuno non se n'e' accorto:
        da allora, appena spegne si prende l'impegno di riaccendere anche morendo.
        """
        stop = self.INSTALL.index("sc stop mediamtx")
        trap = self.INSTALL.index("trap 'systemctl start mediamtx")
        riavvio = self.INSTALL.index("sc restart mediamtx")
        tolto = self.INSTALL.index("trap - EXIT")
        self.assertLess(stop, trap, "la rete di sicurezza si mette subito dopo aver spento")
        self.assertLess(trap, riavvio)
        self.assertLess(riavvio, tolto, "si toglie solo dopo che la camera e' stata riaccesa davvero")
        self.assertIn('if [ "$FIRST" = 0 ]; then\n    trap', self.INSTALL,
                      "al primo avvio i servizi partono dopo install.sh: li' non si accende niente")

    def test_a_node_without_internet_can_still_be_updated(self):
        """Il nodo di prova sta su un cavo diretto, senza internet: «apt-get update» fallisce."""
        self.assertIn("if apt-get update -qq 2>/dev/null; then", self.INSTALL,
                      "con «set -e» un apt-get update fallito fermerebbe tutta l'installazione")
        self.assertIn('if [ -n "$MANCANTI" ]; then', self.INSTALL,
                      "senza rete si va avanti solo se i programmi ci sono già")
        for c in ("aplay", "bluetoothctl", "avahi-daemon", "openssl", "python3", "curl"):
            self.assertIn(c, self.INSTALL, c)

    def test_ffmpeg_is_wanted_but_never_required(self):
        """ffmpeg serve **solo** all'audio nelle registrazioni, che e' spento di serie.

        Metterlo fra i necessari vorrebbe dire un'installazione che fallisce su un nodo che funziona
        benissimo — e questo copione lo rilancia ogni aggiornamento del nodo (N-02), anche su un nodo
        senza internet: il nodo di casa sta su un cavo diretto. Un aggiornamento che non passa per un
        programma che quel nodo non usera' mai e' il modo piu' rapido per lasciare indietro i nodi.
        """
        self.assertIn("apt-get install -y -qq ffmpeg", self.INSTALL, "si prova a installarlo")
        dopo = self.INSTALL.split("install -y -qq ffmpeg", 1)[1][:200]
        self.assertIn("|| echo", dopo, "e se non si riesce si va avanti, dicendolo")
        mancanti = self.INSTALL.split('for c in ', 1)[1].split(';', 1)[0]
        self.assertNotIn("ffmpeg", mancanti,
                         "senza rete un nodo senza ffmpeg si aggiorna comunque: l'audio e' l'unica "
                         "cosa che non avra'")

    def test_the_image_carries_a_user_nobody_can_use_yet(self):
        """Il primo nodo nato da questa immagine, il 20/10, non aveva nessun utente: scatola chiusa.

        L'utente lo doveva creare cloud-init al primo avvio; quando `firstboot.sh` è arrivato al passo
        della password, nel sistema non c'era ancora nessuno con uid ≥ 1000, e ha saltato tutto in
        silenzio. Niente password, niente foglio, e in quel nodo non poteva entrare nessuno — né il
        padrone né noi. Ora l'utente sta **dentro l'immagine**, bloccato, e la password gliela dà il
        primo avvio: così non dipende più dall'ordine dei servizi.
        """
        img = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        self.assertIn("useradd -R", img)
        self.assertIn('usermod -R "$MNT" -L mirto', img, "nasce bloccato: nessuna password nota")
        self.assertIn("manca l'utente mirto", img, "e un controllo che se ne accorga")
        boot = (self.NODE / "firstboot.sh").read_text(encoding="utf-8")
        self.assertIn("NESSUN UTENTE", boot, "se comunque manca, il foglio deve dirlo invece di sparire")

    def test_the_image_says_in_its_name_what_it_carries(self):
        """Il nome del file porta la **versione**, non solo la data.

        Marco, 25/10: *«quando crei l'immagine mettici la versione, altrimenti bisogna scoprirlo»*.
        In `privato/` ci sono cinque immagini che si chiamano tutte uguale tranne la data, e per
        sapere cosa c'era dentro una scheda bisognava accenderla. La versione si legge dal programma
        che il copione sta per copiare dentro l'immagine: non si chiede a nessuno e non si scrive a
        mano, quindi non puo' raccontare una versione diversa da quella che installa.
        """
        img = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        self.assertIn('mirto_node/__init__.py', img, "la versione si legge dal programma che copia")
        self.assertIn('NAME="mirto-node-$STAMP${VERSIONE:+-$VERSIONE}"', img)
        versione = ""
        for riga in (self.NODE / "mirto_node" / "__init__.py").read_text(encoding="utf-8").splitlines():
            if riga.startswith("__version__"):
                versione = riga.split("=", 1)[1].strip().strip("\"'")
        self.assertTrue(versione, "il programma del nodo dichiara una versione")
        # Senza versione leggibile il nome resta quello di prima invece di diventare «…-.img.xz»:
        # un'immagine con un trattino appeso sembrerebbe rotta a chi la riceve.
        self.assertIn("${VERSIONE:+-$VERSIONE}", img)

    def test_the_user_checks_catch_a_closed_or_open_image(self):
        """I controlli finali bocciano sia l'immagine senza utente sia quella con una password dentro."""
        import subprocess
        import tempfile

        solo_sul_pinguino(self)
        bash = bash_che_funziona()
        if bash is None:
            self.skipTest("bash non disponibile")
        img = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        blocco = img[img.index("STATO_UTENTE="):img.index("# Qui si guarda l'immagine vera")]
        casi = (("mirto:!:20000:0:99999:7:::\n", "sudo:x:27:mirto\n", "0", "bloccato: va bene"),
                ("mirto:$6$sale$cifrata:20000:0:99999:7:::\n", "sudo:x:27:mirto\n", "1", "ha una password"),
                ("pi:!:20000:0:99999:7:::\n", "sudo:x:27:pi\n", "1", "non c'è mirto"),
                ("mirto:!:20000:0:99999:7:::\n", "sudo:x:27:\n", "1", "mirto non può usare sudo"))
        for shadow, group, atteso, perche in casi:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "etc").mkdir()
                (Path(d) / "etc" / "shadow").write_text(shadow)
                (Path(d) / "etc" / "group").write_text(group)
                code = f'MNT="{d}"\nBAD=0\n{{\n{blocco}\n}} >/dev/null\nprintf "%s" "$BAD"'
                res = subprocess.run([bash, "-c", code], capture_output=True, text=True)
                self.assertEqual(res.stdout, atteso, f"{perche}: {res.stderr}")

    def test_the_network_announcement_stays_readable(self):
        """Avahi gira senza privilegi: un annuncio 0600 è un nodo invisibile.

        Successo il 20/10 per una umask ereditata dal primo avvio, ma capita anche a chi lancia
        install.sh con una umask stretta: i file li scrive «cat >», che rispetta la umask di chi passa.
        """
        for f in ("mirto-cam.service", "mirto-node.service"):
            self.assertIn(f"chmod 644 /etc/avahi/services/{f}", self.INSTALL, f)
        self.assertIn("\numask 022\n", self.INSTALL,
                      "e i permessi di tutto il resto non dipendono da chi lancia l'installazione")

    def test_the_program_stays_readable_however_it_arrived(self):
        """Il 21/10 il nodo è sparito da Mirto mentre la camera continuava a funzionare.

        `PermissionError: [Errno 13] … /opt/mirto-node/mirto_node/server.py`: i file erano arrivati
        dal Mac con permessi 600, `rsync -a` li porta tali e quali e `cp -r` li copia tali e quali in
        /opt — e il servizio, che gira senza privilegi (S-03), non può più leggere il proprio
        programma. `umask 022` non basta: vale per i file nuovi, non per le copie. L'installazione
        deve rendere leggibile quello che installa, qualunque cosa le venga messa davanti.
        """
        self.assertIn('chmod -R u=rwX,go=rX "$DEST"', self.INSTALL)
        img = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        self.assertIn('chmod -R u=rwX,go=rX "$MNT/opt/mirto-node"', img,
                      "altrimenti un'immagine può nascere con /opt illeggibile")

    def test_the_image_keeps_its_logs_across_reboots(self):
        """Il 20/10 di un primo avvio andato storto non restava niente: journald scriveva solo in memoria."""
        img = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        self.assertIn('mkdir -p "$MNT/var/log/journal"', img)

    def test_what_lands_on_the_microsd_is_flushed(self):
        """La partizione di avvio è FAT e non ha giornale: senza «sync» un distacco perde il PIN."""
        script = (self.NODE / "boot-segnali.sh").read_text(encoding="utf-8")
        for biglietto in ("pin-da-mostrare", "pin-da-togliere"):
            inizio = script.index(f'if [ -{"s" if biglietto.endswith("mostrare") else "e"} "$CONF/{biglietto}" ]')
            blocco = script[inizio:script.index("\nfi", inizio)]
            self.assertIn("sync", blocco, f"manca il sync nel blocco {biglietto}")

    def test_the_compression_level_follows_the_machine(self):
        """Su un Raspberry da 1 GB «xz -6» ci mette un'ora per 4 GB: il livello va scelto, non subito.

        Provato il 20/10 su un 3B: 264 MB compressi in 25 minuti, con **un core solo**, perché xz
        riduce da sé i thread quando la memoria è poca. Metà della dimensione non vale un'ora.
        """
        import subprocess

        solo_sul_pinguino(self)
        bash = bash_che_funziona()
        if bash is None:
            self.skipTest("bash non disponibile")
        script = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        righe = [r for r in script.splitlines() if r.startswith(("LIVELLO=", '[ -n "$LIVELLO"'))]
        self.assertEqual(len(righe), 2, "le righe che scelgono il livello sono cambiate")
        for mem, env, atteso in ((1024, "", "2"), (900, "", "2"), (4096, "", "6"), (16384, "", "6"),
                                 (1024, "MIRTO_XZ=9", "9")):
            code = f"{env} MEM_MB={mem}\n" + "\n".join(righe) + '\nprintf "%s" "$LIVELLO"'
            res = subprocess.run([bash, "-c", code], capture_output=True, text=True, check=True)
            self.assertEqual(res.stdout, atteso, f"{mem} MB, {env or 'senza MIRTO_XZ'}")

    def test_the_image_carries_every_file_the_installation_expects(self):
        """Quello che install.sh cerca accanto a sé deve stare dentro l'immagine, aggiornato.

        Al primo avvio install.sh gira da /opt/mirto-node e **non ricopia niente** (HERE == DEST):
        un file dimenticato da make_public_image.sh resta quello vecchio del cartone di partenza, per
        sempre. Il 21/10 mancava boot-segnali.sh, e un'immagine nuova avrebbe avuto l'unità che
        sorveglia «disco-da-fare» insieme a un copione che non sa cosa farne.
        """
        inst = (self.NODE / "install.sh").read_text(encoding="utf-8")
        img = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        voluti = sorted(set(re.findall(r'"\$HERE/([A-Za-z0-9._-]+)"', inst)) - {"mirto_node"})
        self.assertIn("boot-segnali.sh", voluti, "l'elenco si legge da install.sh: è cambiato?")
        blocco = img[img.index('echo "5/7'):img.index('echo "     controlli')]
        for f in voluti:
            self.assertIn(f'"$HERE/{f}"', blocco, f"make_public_image.sh non mette {f} nell'immagine")
            self.assertTrue((self.NODE / f).exists(), f"{f} non esiste nemmeno nel repository")
        self.assertIn("cmp -s", blocco, "e dopo averli copiati si controlla che siano gli stessi")

    def test_the_update_package_carries_every_file_the_installation_expects(self):
        """Lo stesso controllo dell'immagine, sul **pacchetto** che Mirto manda per aggiornare.

        Il 26/10 il primo aggiornamento vero da Mirto e' fallito con «l'installazione non e' andata
        a buon fine» e nient'altro. Il pacchetto non portava `prepare_image.sh` ne'
        `node.toml.example`, e `install.sh` li cerca accanto a se' al passo 2: con `set -e` muore li'
        e il nodo resta com'era. Non si era mai visto perche' fino a quel giorno nessun `/aggiorna`
        aveva mai installato davvero -- la 0.12.0 era stata messa a mano con rsync, che manda la
        cartella intera e quindi copre il difetto.

        Due elenchi scritti a mano in due file diversi restano pari finche' qualcuno se lo ricorda.
        Questa prova li lega: l'elenco si legge da `install.sh`, e `DA_MANDARE` deve contenerlo.
        """
        from mirto.actions.aggiorna_nodo import DA_MANDARE

        inst = (self.NODE / "install.sh").read_text(encoding="utf-8")
        voluti = sorted(set(re.findall(r'"\$HERE/([A-Za-z0-9._-]+)"', inst)))
        self.assertIn("prepare_image.sh", voluti, "l'elenco si legge da install.sh: e' cambiato?")
        self.assertIn("mirto_node", voluti, "idem per il programma")
        mancanti = [f for f in voluti if f not in DA_MANDARE]
        self.assertEqual(mancanti, [], "il pacchetto dell'aggiornamento non porta file che install.sh "
                                       "cerca accanto a se': l'installazione morirebbe al passo 2\n  "
                                       + "\n  ".join(mancanti))

    def test_what_the_package_promises_is_really_inside_it(self):
        """E non basta che l'elenco sia giusto: i file devono finire davvero nell'archivio."""
        import io
        import tarfile

        from mirto.actions.aggiorna_nodo import DA_MANDARE, fai_pacchetto

        crudo, _versione, _sha = fai_pacchetto()
        with tarfile.open(fileobj=io.BytesIO(crudo)) as tar:
            dentro = {m.name.split("/")[0] for m in tar.getmembers()}
        mancanti = sorted(n for n in DA_MANDARE if n not in dentro and (self.NODE / n).exists())
        self.assertEqual(mancanti, [], "elencati e non impacchettati:\n  " + "\n  ".join(mancanti))

    def test_the_cleanup_keeps_a_list_of_what_stays_not_of_what_goes(self):
        """Elencare i file da cancellare resta indietro di una funzione: il 21/10 erano otto.

        Fra quelli nuovi c'era wifi-da-collegare.json, che tiene la password del Wi-Fi di casa finché il
        servizio da root non l'ha usata: in un'immagine che si manda a tutti non ci deve arrivare mai.
        """
        pulizia = (self.NODE / "prepare_image.sh").read_text(encoding="utf-8")
        self.assertIn('TIENI="primo-avvio"', pulizia, "la pulizia dice cosa TIENE")
        self.assertIn("ATTENZIONE: in $CONF resta ancora", pulizia, "e verifica di averlo fatto")

    def test_the_image_is_not_made_if_a_state_file_survived(self):
        """La prova che conta: il controllo sull'immagine vera deve fermare anche un file che non conosce."""
        import subprocess

        solo_sul_pinguino(self)
        bash = bash_che_funziona()
        if bash is None:
            self.skipTest("bash non disponibile")
        script = (self.NODE / "make_public_image.sh").read_text(encoding="utf-8")
        inizio = script.index('TIENI_CONF="primo-avvio"')
        fine = script.index("primo-avvio: il nodo non si configurerebbe al primo avvio", inizio)
        blocco = script[inizio:script.index("\n", fine)] + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / "etc" / "mirto-node"
            conf.mkdir(parents=True)
            (conf / "primo-avvio").write_text("")
            code = f'MNT="{tmp}"\nBAD=0\n' + blocco + 'printf "%s" "$BAD"'
            res = subprocess.run([bash, "-c", code], capture_output=True, text=True)
            self.assertEqual(res.stdout[-1], "0", f"immagine pulita rifiutata: {res.stdout}")
            # ora ci si lascia dentro la password del Wi-Fi di casa, come succederebbe se il biglietto
            # per root non fosse stato consumato prima di spegnere
            (conf / "wifi-da-collegare.json").write_text('{"ssid": "CasaMia", "password": "segreto"}')
            res = subprocess.run([bash, "-c", code], capture_output=True, text=True)
            self.assertEqual(res.stdout[-1], "1", "un file di stato rimasto deve fermare l'immagine")
            self.assertIn("wifi-da-collegare.json", res.stdout)
            (conf / "wifi-da-collegare.json").unlink()
            (conf / "primo-avvio").unlink()
            res = subprocess.run([bash, "-c", code], capture_output=True, text=True)
            self.assertEqual(res.stdout[-1], "1", "e senza primo-avvio l'immagine non si configura")

    def test_the_image_does_not_carry_the_notes_away(self):
        pulizia = (self.NODE / "prepare_image.sh").read_text(encoding="utf-8")
        for f in ("pin-da-mostrare", "pin-da-togliere"):
            self.assertIn(f, pulizia, f)


class IRegistriSopravvivonoAlRiavvioTest(unittest.TestCase):
    """Un nodo che muore di notte deve poter dire perché, il giorno dopo.

    Il 6/12/2026 il nodo di casa è sparito dalla rete all'01:45 ed è tornato alle 08:44, riacceso a
    mano: sette ore. Siamo andati a leggere cosa fosse successo e non c'era niente —
    `journalctl --list-boots` mostrava **un avvio solo**, quello di dopo. Raspberry Pi OS tiene il
    journal in memoria e lo butta a ogni accensione: la causa di quella notte non la sapremo mai.

    Finché il nodo è in casa propria è una seccatura. Quando il nodo è di un tester, la prima cosa che
    gli chiederemmo è il registro — e scopriremmo insieme a lui che non esiste. Per questo la
    configurazione sta in `install.sh` e non in `firstboot.sh`: così la prendono anche i nodi già in
    giro, al primo aggiornamento, e non solo le schede nuove.
    """

    INSTALL = (ROOT / "node" / "install.sh").read_text(encoding="utf-8")

    def conf(self) -> str:
        """Il file che l'installer scrive, fra «cat > …» e «CONF»."""
        segno = "cat > /etc/systemd/journald.conf.d/mirto.conf <<CONF"
        self.assertIn(segno, self.INSTALL, "l'installer non configura più il journal")
        inizio = self.INSTALL.index(segno)
        return self.INSTALL[inizio:self.INSTALL.index("\nCONF", inizio)]

    def test_i_registri_restano_su_disco(self):
        self.assertIn("Storage=persistent", self.conf(),
                      "senza questo il nodo dimentica la notte in cui è caduto")

    def test_c_e_un_tetto_e_non_e_quello_di_serie(self):
        """**La riga che protegge la microSD.** Di serie journald prende il 10% del disco.

        Su una scheda da 64 GB sono sei giga di registri, e ogni scrittura la consuma — proprio la cosa
        che sospettiamo quando un nodo smette di rispondere. Un tetto basso è ciò che rende accettabile
        scrivere registri su una scheda SD invece che in memoria.
        """
        conf = self.conf()
        trovato = re.search(r"SystemMaxUse=(\d+)M\b", conf)
        self.assertTrue(trovato, f"nessun tetto allo spazio dei registri:\n{conf}")
        self.assertLessEqual(int(trovato.group(1)), 500,
                             "il tetto è così alto da non essere un tetto: la microSD si consuma")
        self.assertIn("SystemMaxFileSize=", conf, "senza, ruota in blocchi grossi quanto tutto il tetto")

    def test_il_file_e_leggibile_dal_servizio(self):
        """Lo stesso difetto degli annunci di avahi del 20/10: con una umask stretta nascerebbe 0600.

        Un file di configurazione che il suo demone non può leggere non dà errore: viene ignorato, e
        tutto sembra a posto finché non serve.
        """
        self.assertIn("chmod 644 /etc/systemd/journald.conf.d/mirto.conf", self.INSTALL)

    def test_journald_viene_riavviato_subito(self):
        """Altrimenti la configurazione vale dal riavvio dopo — cioè proprio quello che si vuole leggere."""
        self.assertRegex(self.INSTALL, r"sc restart systemd-journald")

    def test_i_passi_dell_installer_sono_numerati_bene(self):
        """Aggiungendo un passo è facile lasciare indietro «7/8» e far sembrare l'installazione monca."""
        numeri = re.findall(r'^echo "(\d+)/(\d+)\s', self.INSTALL, re.M)
        self.assertTrue(numeri)
        totali = {t for _n, t in numeri}
        self.assertEqual(len(totali), 1, f"i passi dichiarano totali diversi: {sorted(totali)}")
        self.assertEqual([n for n, _t in numeri], [str(i) for i in range(1, int(numeri[0][1]) + 1)],
                         "i passi non vanno da 1 al totale senza salti")


class LaNotteSiLeggeSoloSeIRegistriSonoGiaSuDiscoTest(unittest.TestCase):
    """Il 6/12 alle 13:14 abbiamo installato `Storage=persistent`. La notte dopo è andata perduta uguale.

    Il motivo: `systemctl restart systemd-journald` **non sposta** il registro dell'avvio in corso. Fino
    al travaso journald scrive in `/run/log/journal` (memoria), e `/var/log/journal` nasce vuota: i
    registri su disco cominciano dal riavvio successivo. Così il 7/12 `journalctl --list-boots` mostrava
    di nuovo **un avvio solo**, quello di dopo lo stacco della spina: due notti indagate, due notti
    senza registro.

    Si chiede con `journalctl --flush`. Su un nodo di un tester vale doppio: l'aggiornamento e il guasto
    da capire sono spesso lo stesso giorno.
    """

    INSTALL = (ROOT / "node" / "install.sh").read_text(encoding="utf-8")

    def test_il_registro_dell_avvio_in_corso_finisce_su_disco(self):
        self.assertIn("journalctl --flush", self.INSTALL,
                      "senza il travaso la configurazione vale dal riavvio dopo, e la notte da leggere "
                      "è proprio quella appena passata")

    def test_il_travaso_viene_chiesto_dopo_il_riavvio_di_journald(self):
        """Prima del riavvio il demone legge ancora la configurazione vecchia: il travaso non avviene."""
        self.assertGreater(self.INSTALL.index("journalctl --flush"),
                           self.INSTALL.index("sc restart systemd-journald"),
                           "il travaso è chiesto prima che journald sappia di dover scrivere su disco")


class LaRadioDelNodoNonVaInRisparmioTest(unittest.TestCase):
    """La causa più probabile dei nodi che escono di rete, togliendola una volta per tutte.

    Il chip Wi-Fi del Raspberry con il risparmio energetico acceso lascia l'access point e a volte non
    rientra. Su un dispositivo a batteria il risparmio è giusto; su un nodo attaccato alla presa non
    serve a niente e costa la casa.
    """

    INSTALL = (ROOT / "node" / "install.sh").read_text(encoding="utf-8")

    def test_il_risparmio_e_spento_per_ogni_connessione_presente_e_futura(self):
        self.assertRegex(self.INSTALL, r"/etc/NetworkManager/conf\.d/\S*\.conf",
                         "il risparmio energetico del Wi-Fi non è configurato")
        self.assertRegex(self.INSTALL, r"wifi\.powersave\s*=\s*2",
                         "wifi.powersave diverso da 2: 2 è l'unico valore che lo spegne")

    def test_vale_anche_sulla_connessione_gia_in_piedi(self):
        """Altrimenti la riga serve dal prossimo collegamento, e la notte da salvare è stanotte."""
        self.assertRegex(self.INSTALL, r"set power_save off",
                         "il risparmio resta acceso sulla radio già collegata")


class LaGuardiaDellaReteTest(unittest.TestCase):
    """**Un nodo che esce di rete e non rientra è rotto, chiunque sia la causa.**

    Il 5 e il 6/12/2026 questo nodo è sparito per quasi diciotto ore e poi per sette, e la seconda volta
    è tornato solo perché qualcuno ha staccato la spina. Si era chiamata in causa la rete di casa, e in
    parte era vero — ma non cambia niente: il computer che guarda il nodo può essere spento, il router
    può singhiozzare, e il nodo deve tornare raggiungibile da sé. Nessuno sale su una scala per
    riavviare una telecamera.

    La guardia gira ogni minuto e sale una scala: riassociare la radio, riavviare chi gestisce la rete,
    riavviare il nodo. In quest'ordine, perché un buco di uno o due minuti rientra da sé — il 5/12 è
    rientrato sette volte su dieci — e un rimedio dato troppo presto spegne la casa invece di curarla.

    Queste prove non leggono il copione: lo **eseguono**, con un router finto che non risponde. È la
    differenza fra credere che la scala sia giusta e vederla salire.
    """

    INSTALL = (ROOT / "node" / "install.sh").read_text(encoding="utf-8")

    @classmethod
    def copione(cls) -> str:
        """La guardia come viene consegnata al nodo: `node/rete.sh`, copiata in /opt da install.sh."""
        return (ROOT / "node" / "rete.sh").read_text(encoding="utf-8")

    def test_la_guardia_arriva_davvero_sul_nodo(self):
        """Un copione che install.sh non copia è un copione che sul nodo non esiste."""
        self.assertIn('"$HERE/rete.sh"', self.INSTALL, "install.sh non copia rete.sh in /opt")
        self.assertIn("ExecStart=$DEST/rete.sh", self.INSTALL, "il servizio non punta alla guardia copiata")
        self.assertRegex(self.INSTALL, r'chmod 755 .*\$DEST/rete\.sh',
                         "arrivata con una umask stretta non sarebbe eseguibile")

    def setUp(self):
        solo_sul_pinguino(self)
        self.bash = bash_che_funziona()
        if not self.bash:
            self.skipTest("senza una shell vera non si può eseguire la guardia")
        self.casa = Path(tempfile.mkdtemp())
        self.guardia = self.casa / "mirto-rete"
        self.guardia.write_text(self.copione(), encoding="utf-8")
        self.registro = self.casa / "comandi"
        self.registro.touch()
        self.ritardo = self.casa / "ritardo"
        (self.casa / "node.toml").write_text("porta = 8443\n", encoding="utf-8")
        self.finti = self.casa / "bin"
        self.finti.mkdir()
        self._finto("iw", f'''
            if [ "$1" = dev ] && [ -z "$2" ]; then echo "	Interface wlan0"; exit 0; fi
            if [ "$3" = link ]; then
              if [ -n "${{RADIO_STACCATA:-}}" ]; then echo "Not connected."; exit 0; fi
              printf 'Connected to 34:2c:c4:1b:8e:70 (on wlan0)\\n\\tSSID: Casa\\n\\tfreq: 5180\\n\\tsignal: -67 dBm\\n'
              exit 0
            fi
            if [ "$3" = survey ]; then
              # Tre canali, uno solo «in use»: il rumore da leggere e' quello, non il primo che capita.
              printf 'Survey data from wlan0\\n\\tfrequency:\\t\\t\\t5160 MHz\\n\\tnoise:\\t\\t\\t\\t-60 dBm\\n'
              printf 'Survey data from wlan0\\n\\tfrequency:\\t\\t\\t5180 MHz [in use]\\n'
              printf '\\tnoise:\\t\\t\\t\\t%s dBm\\n' "${{RUMORE_FINTO:--92}}"
              printf 'Survey data from wlan0\\n\\tfrequency:\\t\\t\\t5200 MHz\\n\\tnoise:\\t\\t\\t\\t-70 dBm\\n'
              exit 0
            fi
            echo "iw $*" >> "{self.registro}"
        ''')
        # Le due porte della seconda domanda. Rispondono «tutto bene» se non si dice il contrario:
        # così le prove della prima scala continuano a provare solo la prima scala.
        self._finto("hostname", "echo mirto-node-17a9")
        self._finto("avahi-resolve", f'echo "avahi-resolve $*" >> "{self.registro}"\n'
                                     'exit "${AVAHI_ESITO:-0}"')
        self._finto("ss", f'echo "ss $*" >> "{self.registro}"\n'
                          'if [ "${SS_ASCOLTA:-si}" = si ]; then\n'
                          '  echo "LISTEN 0      5          0.0.0.0:8443      0.0.0.0:*"\n'
                          'fi')
        self._finto("ip", f'''
            if [ "$1" = route ]; then echo "default via 192.168.1.1 dev wlan0"; exit 0; fi
            echo "ip $*" >> "{self.registro}"
        ''')
        # **Un ping finto che non dice il tempo non prova la guardia che abbiamo.** Il 12/12 la guardia
        # ha preso un router che rispondeva in tre secondi per un router muto, perché guardava il codice
        # di uscita e mai il tempo. Il finto deve saper fare le tre cose che fa un ping vero: rispondere
        # presto, rispondere tardi, non rispondere.
        # **Un ping finto che non scade non prova la guardia che abbiamo.** Il 12/12 la guardia ha preso
        # un router che rispondeva in tre secondi per un router muto: guardava il codice di uscita e mai
        # il tempo, e con due secondi di pazienza quel router era muto per definizione. Un finto che
        # risponde sempre subito farebbe passare quel difetto in silenzio — quindi questo legge il `-W`
        # che gli viene chiesto e tace se la risposta arriverebbe dopo, come fa un ping vero.
        self._finto("ping", f'echo "ping $*" >> "{self.registro}"\n'
                            '[ "${PING_ESITO:-0}" = 0 ] || exit 1\n'
                            'PAZIENZA_CHIESTA=2\n'
                            'while [ $# -gt 0 ]; do\n'
                            '  [ "$1" = -W ] && PAZIENZA_CHIESTA="$2"\n'
                            '  shift\n'
                            'done\n'
                            'MS="${PING_MS:-2.153}"\n'
                            'if [ "${MS%%.*}" -ge "$((PAZIENZA_CHIESTA * 1000))" ]; then\n'
                            '  echo "Request timeout for icmp_seq 1"\n'
                            '  exit 1\n'
                            'fi\n'
                            'echo "64 bytes from 192.168.1.1: icmp_seq=1 ttl=64 time=$MS ms"\n'
                            'exit 0')
        self._finto("vcgencmd", "echo 'throttled=0x0'")
        # Il finto nmcli deve saper rispondere **una** domanda: come si chiama il profilo attivo.
        # Senza, la guardia prende il ramo di riserva e la prova non guarda quello che gira davvero.
        self._finto("nmcli", f'echo "nmcli $*" >> "{self.registro}"\n'
                             'if [ "$1" = -t ] && [ "$3" = GENERAL.CONNECTION ]; then echo Casa; fi')
        self._finto("systemctl", f'echo "systemctl $*" >> "{self.registro}"')

    def _finto(self, nome: str, corpo: str) -> None:
        f = self.finti / nome
        f.write_text("#!/bin/sh\n" + corpo + "\nexit 0\n", encoding="utf-8")
        f.chmod(0o755)

    def _ambiente(self) -> dict:
        """L'ambiente della guardia, con **tutti** i posti dove tiene il conto nella cartella di prova.

        Sta in un posto solo perché il 12/12 era in due: `_gira` ne elencava cinque e
        `test_con_sempre_batte_piu_di_una_volta` tre, e aggiungendo il file del ritardo ho aggiornato
        solo il primo. Risultato: una prova che scriveva in `/run/mirto-rete-ritardo` — fuori dalla sua
        cartella, sulla macchina di chi lancia la suite. Due elenchi della stessa cosa non restano pari
        finché qualcuno se lo ricorda: questo è l'unico elenco.
        """
        import os

        amb = dict(os.environ)
        amb["PATH"] = f"{self.finti}:{amb['PATH']}"
        amb["MIRTO_RETE_CONTO"] = str(self.casa / "buco")
        amb["MIRTO_RETE_SORDINA"] = str(self.casa / "sordo")
        amb["MIRTO_RETE_INSTALLO"] = str(self.casa / "installazione-in-corso")
        amb["MIRTO_RETE_CONF"] = str(self.casa / "node.toml")
        amb["MIRTO_RETE_MEMORIA"] = str(self.casa / "memoria" / "ultimo-riavvio")
        amb["MIRTO_RETE_RITARDO"] = str(self.ritardo)
        amb["MIRTO_RETE_RADIO"] = str(self.casa / "radio")
        return amb

    def _gira(self, *, router_risponde: bool, volte: int = 1,
              nome_si_risolve: bool = True, porta_ascolta: bool = True,
              rumore: int | None = None, radio_staccata: bool = False,
              ritardo_ms: str | None = None) -> str:
        import subprocess
        amb = self._ambiente()
        amb["PING_ESITO"] = "0" if router_risponde else "1"
        if ritardo_ms is not None:
            amb["PING_MS"] = ritardo_ms
        amb["AVAHI_ESITO"] = "0" if nome_si_risolve else "1"
        if rumore is not None:
            amb["RUMORE_FINTO"] = str(rumore)
        if radio_staccata:
            amb["RADIO_STACCATA"] = "1"
        amb["SS_ASCOLTA"] = "si" if porta_ascolta else "no"
        detto = []
        for _ in range(volte):
            res = subprocess.run([self.bash, str(self.guardia)], capture_output=True, text=True, env=amb)
            self.assertEqual(res.returncode, 0, res.stderr)
            detto.append(res.stdout)
        return "\n".join(detto)

    def comandi(self) -> str:
        return self.registro.read_text(encoding="utf-8")

    def test_col_router_che_risponde_non_tocca_niente(self):
        """La prova che la guardia non è una guardia cieca: quando tutto va, non fa nulla."""
        detto = self._gira(router_risponde=True, volte=12)
        self.assertIn("risponde=si", detto)
        self.assertIn("buco=0min", detto)
        for rimedio in ("nmcli", "systemctl"):
            self.assertNotIn(rimedio, self.comandi(),
                             f"la guardia tocca la rete ({rimedio}) con il router che risponde")

    def test_un_minuto_o_due_di_buco_non_scatenano_niente(self):
        """Il 5/12 il nodo è rientrato da sé sette volte su dieci, in uno o due minuti."""
        self._gira(router_risponde=False, volte=2)
        self.assertNotIn("nmcli", self.comandi(), "basta un buco di due minuti per muovere la rete")
        self.assertNotIn("systemctl", self.comandi(), "basta un buco di due minuti per riavviare")

    def test_la_scala_sale_nell_ordine_giusto(self):
        self._gira(router_risponde=False, volte=10)
        c = self.comandi()
        self.assertIn("nmcli connection up Casa", c, "non riassocia mai la radio")
        self.assertNotIn("device disconnect", c,
                         "scollega la radio a mano: se il collegamento dopo fallisce resta giù")
        self.assertIn("systemctl restart NetworkManager", c, "non riavvia mai chi gestisce la rete")
        self.assertIn("systemctl reboot", c, "non riavvia il nodo nemmeno dopo dieci minuti")
        self.assertLess(c.index("nmcli connection up"), c.index("systemctl restart NetworkManager"),
                        "riavvia NetworkManager prima di provare a riassociare")
        self.assertLess(c.index("systemctl restart NetworkManager"), c.index("systemctl reboot"),
                        "riavvia il nodo prima di aver provato i rimedi leggeri")

    def test_il_nodo_non_si_riavvia_a_raffica(self):
        """Se è il router di casa a essere spento, riavviarsi ogni dieci minuti non lo riaccende.

        Consumerebbe la microSD e terrebbe la casa senza camera proprio mentre non c'è nessuno.
        """
        detto = self._gira(router_risponde=False, volte=25)
        self.assertEqual(self.comandi().count("systemctl reboot"), 1,
                         "più di un riavvio in venticinque minuti: è un nodo che si distrugge da sé")
        self.assertIn("ho già riavviato meno di un'ora fa", detto,
                      "il nodo non dice perché non riavvia: nel registro sembrerebbe un guasto")

    def test_il_conto_riparte_da_zero_dopo_che_la_rete_e_tornata(self):
        """Senza azzerare, un buco di quattro minuti fa scattare i rimedi al **primo** minuto del buco dopo.

        È la differenza fra una guardia e un nodo nervoso: la sera del 5/12 ci sono stati dieci buchi, e
        sommandoli il nodo si sarebbe riavviato tre volte senza che servisse.
        """
        self._gira(router_risponde=False, volte=2)     # sotto il primo rimedio: non deve toccare niente
        self._gira(router_risponde=True, volte=2)      # la rete torna
        detto = self._gira(router_risponde=False, volte=2)
        self.assertIn("buco=1min", detto, "il conto non è ripartito da zero")
        self.assertNotIn("nmcli", self.comandi(),
                         "i minuti del buco vecchio si sommano a quelli del nuovo")

    def test_la_riga_dice_le_tre_cose_che_servono_il_giorno_dopo(self):
        """Vivo o no, radio e segnale, alimentazione: le tre risposte che due notti non hanno avuto."""
        detto = self._gira(router_risponde=True)
        self.assertRegex(detto, r"vivo da \d+s", "non si saprà se il nodo era vivo durante il buco")
        self.assertIn("segnale=-67 dBm", detto, "non si saprà quanto era forte il segnale")
        self.assertIn("alimentazione=0x0", detto, "non si saprà se è stato un calo di tensione")

    def test_il_conto_dei_minuti_si_azzera_al_riavvio_e_la_memoria_no(self):
        """Due file con due vite diverse: se si scambiassero, la guardia dimenticherebbe i riavvii."""
        c = self.copione()
        self.assertRegex(c, r'CONTO="\$\{MIRTO_RETE_CONTO:-/run/', "il conto del buco in corso non sta in /run")
        self.assertRegex(c, r'MEMORIA="\$\{MIRTO_RETE_MEMORIA:-/var/lib/',
                         "la memoria dei riavvii sta in un posto che il riavvio cancella")

    def test_un_aggiornamento_aggiorna_anche_la_guardia(self):
        """`enable --now` accende un servizio spento e lascia in piedi quello che gira gia\u2019.

        La guardia e\u2019 un `while` dentro un bash: il copione nuovo sta su disco e quello vecchio
        continua a girare in memoria. Il 9/12 sera, dopo un aggiornamento andato a buon fine, il
        battito era ancora quello di prima \u2014 senza `nome=` e `porta8443=`: la seconda domanda era
        installata e spenta, che e\u2019 il modo peggiore di esserci, perche\u2019 nel registro sembra
        semplicemente che il nodo stia bene.
        """
        self.assertRegex(self.INSTALL, r"sc restart mirto-rete\.service",
                         "install.sh copia la guardia nuova e lascia girare quella vecchia")
        self.assertLess(self.INSTALL.index("sc enable --now mirto-rete.service"),
                        self.INSTALL.index("sc restart mirto-rete.service"),
                        "la riavvia prima di averla accesa")

    def test_la_guardia_parte_da_se_al_riavvio(self):
        self.assertRegex(self.INSTALL, r"sc enable --now mirto-rete\.service",
                         "una guardia da accendere a mano non c'è la notte che serve")
        self.assertIn("Restart=always", self.INSTALL.split("mirto-rete.service <<UNIT", 1)[1][:400],
                      "se la guardia muore una volta, non torna fino al riavvio")

    def test_batte_almeno_una_volta_al_minuto(self):
        trovato = re.search(r"OGNI=\"\$\{MIRTO_RETE_OGNI:-(\d+)\}\"", self.copione())
        self.assertTrue(trovato, "la guardia non dice ogni quanto batte")
        self.assertLessEqual(int(trovato.group(1)), 60,
                             "più di un minuto fra due battiti: un buco breve non si vede")

    # --- La seconda domanda: «qualcuno può trovarmi e parlarmi?» -------------------------------------
    #
    # L'8/12 il nodo è stato irraggiungibile venti minuti *vedendo il router per tutto il tempo*. La
    # prima scala, da sola, in quei venti minuti ha scritto «risponde=si buco=0min»: una guardia che
    # dichiara sano un nodo che nessuno riesce a chiamare. Queste prove salgono la seconda scala.

    def test_il_battito_dice_quale_antenna_e_su_quale_banda(self):
        """Con il solo SSID, il ripetitore «_ext» e il router scrivono la stessa riga.

        La sera dell'8/12 il Mac si era messo da sé sul ripetitore: stesso nome, altra radio. Un salto
        da un'antenna all'altra spiegherebbe un buco, ma nel registro non si vedrebbe.
        """
        detto = self._gira(router_risponde=True)
        self.assertIn("bssid=34:2c:c4:1b:8e:70", detto, "non si saprà a quale antenna era attaccato")
        self.assertIn("freq=5180MHz", detto, "non si saprà se era sulla banda che non passa i muri")

    # --- Il rumore: l'altra metà della misura ---------------------------------------------------------
    #
    # Il 12/12 il nodo ha perso il router per 190 minuti su 656, e **il segnale nei minuti di buco era
    # identico a quello dei minuti buoni**: −74,5 contro −74,4. Il segnale dice quanto forte si sente
    # il router, non quanto è libera l'aria per rispondergli. Marco, davanti a quei numeri: *«possono
    # essere i ladri in zona con un jammer?»* — e un jammer non abbassa il segnale, alza il rumore.
    # Era una domanda che il nostro battito non poteva né confermare né smentire.

    def test_il_battito_dice_anche_il_rumore_e_la_distanza_fra_i_due(self):
        detto = self._gira(router_risponde=True)
        self.assertIn("rumore=-92 dBm", detto, "il battito non dice quanto è occupata l'aria")
        self.assertIn("snr=25", detto, "non dice la distanza fra segnale e rumore, che è il numero "
                                       "che predice se i pacchetti passano")

    def test_legge_il_rumore_del_canale_in_uso_non_del_primo_che_capita(self):
        """`survey dump` elenca tutti i canali che la radio conosce, uno solo è quello in uso.

        Il finto `iw` ne mette tre di proposito, con il rumore buono in mezzo: chi prendesse il primo
        `noise:` leggerebbe −60 e scriverebbe nel registro che l'aria è intasata ogni singolo minuto,
        per sempre — un allarme che urla sempre non è un allarme.
        """
        detto = self._gira(router_risponde=True)
        self.assertNotIn("rumore=-60", detto, "legge il rumore di un canale su cui non è attaccato")
        self.assertNotIn("rumore=-70", detto, "legge il rumore di un canale su cui non è attaccato")

    def test_un_canale_intasato_si_vede_nel_numero_non_nel_segnale(self):
        """Il caso che il 12/12 non si sarebbe potuto distinguere: segnale buono, aria occupata."""
        detto = self._gira(router_risponde=True, rumore=-70)
        self.assertIn("segnale=-67 dBm", detto, "il segnale cambia: non è questo il caso da provare")
        self.assertIn("rumore=-70 dBm", detto)
        self.assertIn("snr=3", detto, "con tre decibel di margine i pacchetti non passano, e il "
                                      "battito deve farlo vedere")

    def test_il_rumore_si_chiede_senza_abbandonare_il_canale(self):
        """`iw scan` gira tutti i canali e per farlo lascia quello in uso.

        Farlo ogni minuto vorrebbe dire **creare noi** il buco che stiamo cercando: un rimedio non deve
        poter diventare il guasto, e nemmeno una misura. `survey dump` legge contatori che la radio
        tiene già e non tocca niente.
        """
        copione = self.copione()
        self.assertIn("survey dump", copione, "non chiede mai il rumore")
        for riga in copione.splitlines():
            if "iw " in riga and "#" not in riga.split("iw ")[0]:
                self.assertNotIn(" scan", riga,
                                 f"la guardia fa uno scan ogni minuto, e lo scan stacca la radio: {riga.strip()}")

    def test_senza_segnale_non_si_inventa_un_rumore(self):
        """Radio staccata: non c'è un canale in uso, quindi non c'è un rumore da leggere.

        Scriverne uno qualsiasi vorrebbe dire mettere nel registro un numero che non è stato misurato
        — e quelle sono le righe che poi si leggono come se fossero vere.
        """
        detto = self._gira(router_risponde=False, radio_staccata=True)
        self.assertIn("rumore=- ", detto, "inventa un rumore a radio staccata")
        self.assertIn("snr=-", detto, "inventa un margine a radio staccata")

    def test_con_le_porte_aperte_la_seconda_scala_non_tocca_niente(self):
        detto = self._gira(router_risponde=True, volte=12)
        self.assertIn("nome=si", detto)
        self.assertIn("porta8443=si", detto)
        self.assertIn("sordo=0min", detto)
        self.assertNotIn("systemctl", self.comandi(),
                         "la seconda scala si muove con il nome che si risolve e la porta aperta")

    def test_due_minuti_di_porte_chiuse_non_scatenano_niente(self):
        """Un ricarico della configurazione o un riavvio di mediamtx chiudono una porta per un minuto."""
        self._gira(router_risponde=True, volte=2, porta_ascolta=False, nome_si_risolve=False)
        self.assertNotIn("systemctl", self.comandi(),
                         "bastano due minuti di porta chiusa per riavviare qualcosa")

    def test_il_nome_che_non_si_risolve_fa_riavviare_chi_annuncia_il_nome(self):
        """Mirto cerca il nodo per nome. Se avahi muore, il router risponde e il nodo è introvabile."""
        detto = self._gira(router_risponde=True, volte=4, nome_si_risolve=False)
        self.assertIn("nome=no", detto, "non si vede nel registro che il nome non si risolveva")
        c = self.comandi()
        self.assertIn("systemctl restart avahi-daemon", c, "non riavvia mai chi annuncia il nome")
        self.assertNotIn("restart mirto-node", c,
                         "riavvia il nodo per un guasto del nome: il rimedio non guarda la causa")

    def test_la_porta_chiusa_fa_riavviare_il_nodo_non_chi_annuncia_il_nome(self):
        """Il contrario: se il nome si risolve ma dietro la porta non c'è nessuno, è il nodo a essere giù."""
        detto = self._gira(router_risponde=True, volte=4, porta_ascolta=False)
        self.assertIn("porta8443=no", detto, "non si vede nel registro che la porta era chiusa")
        c = self.comandi()
        self.assertIn("systemctl restart mirto-node", c, "non riavvia mai il nodo con la porta chiusa")
        self.assertNotIn("avahi-daemon", c,
                         "riavvia avahi per una porta chiusa: il rimedio non guarda la causa")

    def test_la_sordita_che_non_passa_arriva_al_riavvio_ma_uno_solo(self):
        detto = self._gira(router_risponde=True, volte=25, porta_ascolta=False)
        self.assertEqual(self.comandi().count("systemctl reboot"), 1,
                         "più di un riavvio in venticinque minuti di sordità")
        self.assertIn("nessuno può trovarmi", detto,
                      "il nodo non dice perché si riavvia: nel registro sembrerebbe un crollo")

    def test_le_due_scale_non_fanno_due_riavvii_all_ora(self):
        """Due scale con due memorie farebbero due riavvii all'ora, e il risparmio sarebbe finto."""
        self._gira(router_risponde=False, volte=10)                       # il router tace: riavvia
        self.assertEqual(self.comandi().count("systemctl reboot"), 1)
        detto = self._gira(router_risponde=True, volte=15, porta_ascolta=False)   # ora è sordo
        self.assertEqual(self.comandi().count("systemctl reboot"), 1,
                         "la seconda scala riavvia senza guardare la memoria della prima")
        self.assertIn("ho già riavviato meno di un'ora fa", detto)

    def test_la_sordina_si_azzera_quando_le_porte_tornano(self):
        self._gira(router_risponde=True, volte=2, porta_ascolta=False)
        self._gira(router_risponde=True, volte=2)
        detto = self._gira(router_risponde=True, volte=1, porta_ascolta=False)
        self.assertIn("sordo=1min", detto, "il conto della sordità non è ripartito da zero")
        self.assertNotIn("systemctl", self.comandi(),
                         "i minuti di sordità vecchi si sommano a quelli nuovi")

    def test_col_router_muto_la_sordita_non_si_conta(self):
        """Senza router non si sa niente delle proprie porte, e la prima scala sta già salendo.

        Contarle entrambe sommerebbe due rimedi sullo stesso guasto.
        """
        detto = self._gira(router_risponde=False, volte=2, porta_ascolta=False, nome_si_risolve=False)
        self.assertIn("sordo=0min", detto, "conta la sordità anche quando il router tace")
        self.assertIn("nome=-", detto, "dichiara il nome rotto senza aver potuto chiedere")

    def test_senza_lo_strumento_non_dichiara_il_guasto(self):
        """«Non lo so» non è «è rotto».

        Su un nodo installato senza avahi il nome non si annuncia per scelta di chi l'ha installato: una
        guardia che lo chiama guasto riavvierebbe la casa ogni ora per sempre.
        """
        import shutil
        if shutil.which("avahi-resolve"):
            self.skipTest("qui avahi-resolve esiste davvero: non si può provarne l'assenza")
        (self.finti / "avahi-resolve").unlink()
        detto = self._gira(router_risponde=True, volte=25, nome_si_risolve=False)
        self.assertIn("nome=-", detto, "senza lo strumento scrive una risposta che non ha")
        self.assertIn("sordo=0min", detto, "conta come sordità una domanda che non ha potuto fare")
        self.assertNotIn("systemctl", self.comandi(),
                         "riavvia per un guasto che non ha mai potuto misurare")

    def test_il_conto_della_sordita_si_azzera_al_riavvio(self):
        self.assertRegex(self.copione(), r'SORDINA="\$\{MIRTO_RETE_SORDINA:-/run/',
                         "il conto della sordità in corso non sta in /run: sopravviverebbe al riavvio")

    def test_mentre_un_installazione_gira_la_seconda_scala_sta_zitta(self):
        """`install.sh` ferma il nodo e lo ricopia: per qualche minuto la porta è chiusa per forza.

        Riavviare il nodo lì in mezzo accenderebbe un nodo fatto a metà — un rimedio che diventa il
        guasto, esattamente come il `device disconnect`.
        """
        (self.casa / "installazione-in-corso").touch()
        detto = self._gira(router_risponde=True, volte=15, porta_ascolta=False)
        self.assertNotIn("systemctl", self.comandi(),
                         "riavvia il nodo mentre lo si sta installando")
        self.assertIn("sordo=0min", detto, "conta come sordità i minuti di un aggiornamento")
        self.assertIn("non è sordità", detto, "nel registro quei minuti sembrerebbero un guasto")

    def test_un_installazione_interrotta_non_zittisce_la_guardia_per_sempre(self):
        """Un segnale rimasto lì per un copione morto a metà spegnerebbe la guardia fino al riavvio."""
        import os
        import time
        segnale = self.casa / "installazione-in-corso"
        segnale.touch()
        vecchio = time.time() - 3600
        os.utime(segnale, (vecchio, vecchio))
        self._gira(router_risponde=True, volte=4, porta_ascolta=False)
        self.assertIn("systemctl restart mirto-node", self.comandi(),
                      "un segnale di un'ora fa tiene ancora zitta la guardia")

    def test_install_sh_accende_e_spegne_quel_segnale(self):
        """Due posti che dicono la stessa cosa non vanno mai d'accordo: il nome del segnale è uno.

        Se `install.sh` ne accendesse un altro, la guardia riavvierebbe il nodo a metà copia e nessuno
        capirebbe perché — il copione e la guardia sembrerebbero entrambi giusti.
        """
        trovato = re.search(r'SEGNALE_INSTALLO="\$\{MIRTO_RETE_INSTALLO:-([^}]+)\}"', self.copione())
        self.assertTrue(trovato, "la guardia non dice quale segnale guarda")
        segnale = trovato.group(1)
        self.assertTrue(segnale.startswith("/run/"),
                        "il segnale dell'installazione non sta in /run: sopravviverebbe al riavvio")
        self.assertIn(f"SEGNALE_INSTALLO={segnale}", self.INSTALL,
                      f"install.sh non accende «{segnale}», che è quello che la guardia guarda")
        self.assertRegex(self.INSTALL, r'rm -f "\$SEGNALE_INSTALLO"',
                         "install.sh accende il segnale e non lo spegne mai")
        self.assertLess(self.INSTALL.index('SEGNALE_INSTALLO='),
                        self.INSTALL.index('rm -f "$SEGNALE_INSTALLO"'),
                        "lo spegne prima di accenderlo")

    def test_lo_strumento_per_la_seconda_domanda_arriva_sul_nodo(self):
        """`avahi-resolve` sta in `avahi-utils`, non in `avahi-daemon`.

        Senza quel pacchetto la guardia scriverebbe «nome=-» per sempre: metà della seconda domanda
        morta in silenzio, e nessuno se ne accorgerebbe fino alla notte in cui serviva.
        """
        if "avahi-resolve" not in self.copione():
            self.skipTest("la guardia non usa avahi-resolve")
        self.assertIn("avahi-utils", self.INSTALL,
                      "la guardia chiede avahi-resolve e install.sh non installa chi lo porta")
        self.assertIn("command -v avahi-resolve", self.copione(),
                      "se il pacchetto non si installa, la guardia deve saper dire «non lo so»")

    def test_batte_da_se_e_non_la_riaccende_un_timer(self):
        """**Un registro illeggibile non serve la notte in cui serve.**

        Il 7/12 la guardia è nata come timer al minuto, e systemd scriveva tre righe sue a ogni
        accensione: «Starting…», «Deactivated successfully», «Finished…». Quattromilatrecento righe di
        rumore al giorno contro millequattrocento utili, e il primo tentativo di leggere la giornata ha
        restituito uno schermo di righe di systemd. Un servizio acceso che dorme un minuto scrive solo
        le righe sue.
        """
        self.assertNotIn("cat > /etc/systemd/system/mirto-rete.timer", self.INSTALL,
                         "la guardia è tornata a farsi riaccendere da un timer: il registro si riempie "
                         "di righe di systemd e diventa illeggibile proprio quando serve")
        self.assertIn("--sempre", self.INSTALL, "il servizio non accende la guardia in modo che batta da sé")

    def test_il_timer_di_prima_viene_spento_e_tolto(self):
        """Su un nodo che ha già preso il timer, lasciarlo acceso vorrebbe dire due guardie che battono."""
        pezzo = self.INSTALL[self.INSTALL.index("mirto-rete.timer"):]
        self.assertIn("sc disable --now mirto-rete.timer", pezzo, "il timer vecchio resta accesso")
        self.assertIn("rm -f /etc/systemd/system/mirto-rete.timer", pezzo, "il file del timer vecchio resta")

    def test_con_sempre_batte_piu_di_una_volta(self):
        """La prova che il battito continua: senza il ciclo la guardia scriverebbe una riga e tacerebbe."""
        import subprocess
        amb = self._ambiente()
        amb["PING_ESITO"] = "0"
        amb["MIRTO_RETE_OGNI"] = "1"
        res = subprocess.run(["timeout", "4", self.bash, str(self.guardia), "--sempre"],
                             capture_output=True, text=True, env=amb)
        battiti = res.stdout.count("vivo da ")
        self.assertGreaterEqual(battiti, 2, f"in quattro secondi ha battuto {battiti} volte:\n{res.stdout}")

    # --- «risponde=no» non deve voler dire due cose diverse ----------------------------------------
    #
    # Il 12/12 il battito ha scritto `risponde=no` per 190 minuti e la guardia ha salito tutta la
    # scala, riavvii compresi. Poi il Mac ha pingato lo stesso router: **3 pacchetti su 3 arrivati,
    # 2848/2964/3061 ms**. Nessun pacchetto perso: il router rispondeva, e noi lo chiamavamo muto
    # perché avevamo due secondi di pazienza. Queste prove fanno rispondere il finto in tre secondi.

    def test_un_router_che_risponde_in_tre_secondi_non_e_un_router_muto(self):
        """**Il guasto del 12/12, provato.** Prima di questa riga, qui scattava la scala dei rimedi.

        Tre secondi sono un collegamento in ginocchio, e la cura è spostare il nodo o dargli il cavo.
        Ma non è un buco, e riassociare la radio o riavviare la macchina non raddrizza una latenza:
        peggio, toglie la casa alla camera proprio mentre la camera funzionerebbe ancora, male.
        """
        detto = self._gira(router_risponde=True, ritardo_ms="2964.294", volte=12)
        self.assertIn("risponde=si", detto)
        self.assertIn("buco=0min", detto)
        for rimedio in ("nmcli", "systemctl"):
            self.assertNotIn(rimedio, self.comandi(),
                             f"con un router che risponde in tre secondi la guardia tocca ancora la "
                             f"rete ({rimedio}): è il guasto del 12/12, intatto")

    def test_la_pazienza_del_ping_sta_sopra_i_tre_secondi_visti(self):
        """Una pazienza più corta del ritardo che abbiamo misurato farebbe tornare il 12/12 identico."""
        import re
        copione = self.copione()
        quanta = re.search(r"^PAZIENZA=([0-9]+)", copione, re.M)
        self.assertIsNotNone(quanta, "la guardia non dichiara più quanto aspetta il router")
        self.assertGreater(int(quanta.group(1)), 3,
                           "con questa pazienza il router del 12/12 (3061 ms) torna a essere «muto»")
        self.assertRegex(copione, r'ping -c 1 -W "\$PAZIENZA"',
                         "il ping non usa la pazienza dichiarata: due posti che dicono la stessa cosa")

    def test_il_battito_dice_quanti_millisecondi_ci_mette_il_router(self):
        """Il numero che stamattina avrebbe dato la causa alla prima riga invece che dopo sei ore."""
        detto = self._gira(router_risponde=True, ritardo_ms="2964.294")
        self.assertIn("ping=2964ms", detto,
                      f"il battito non dice quanto ci mette il router:\n{detto}")
        veloce = self._gira(router_risponde=True, ritardo_ms="2.153")
        self.assertIn("ping=2ms", veloce)

    def test_quando_il_router_tace_davvero_il_battito_non_inventa_un_numero(self):
        """«Non lo so» si scrive «-». Uno zero sarebbe un collegamento perfetto, cioè una bugia."""
        detto = self._gira(router_risponde=False)
        self.assertIn("risponde=no", detto)
        self.assertIn("ping=-ms", detto, f"il battito inventa un tempo che non c'è:\n{detto}")
        self.assertIn("buco=1min", detto, "un router che tace davvero deve restare un buco")

    def test_il_numero_resta_scritto_dove_il_nodo_lo_puo_leggere(self):
        """Perché Mirto lo dica all'utente serve che la guardia lo lasci lì: la misura si fa una volta."""
        self._gira(router_risponde=True, ritardo_ms="2964.294")
        self.assertEqual(self.ritardo.read_text(encoding="utf-8").strip(), "2964")
        self._gira(router_risponde=False)
        self.assertEqual(self.ritardo.read_text(encoding="utf-8").strip(), "-",
                         "col router muto resta scritto il numero di prima: un numero vecchio è una bugia")


class LaLibreriaDiSuoniCheArrivaColProgrammaTest(unittest.TestCase):
    """**Un suono che distribuiamo noi va dichiarato e deve stare nei limiti del nodo.**

    Marco, 8/12, col pianoforte di suo figlio: *«voglio che sia questo il suono per Mirto, quindi lo
    mettiamo nel repo, non carico a mano nulla, fa parte della libreria»*. Fino a quel giorno i suoni
    «nostri» erano solo quelli che il nodo si compone da sé — nessun file, nessuna licenza da
    verificare, come dice il commento di `load_generated`. Un file cambia le cose: arriva su ogni
    nodo, e di ognuno si deve sapere chi l'ha fatto e con che diritto.

    Due prove, e nessuna delle due conosce i nomi dei file: li chiede alla cartella. Un suono aggiunto
    domani è coperto da sé, che è l'unico modo perché un elenco scritto a mano non invecchi — la
    stessa lezione dei modelli mancanti nei crediti, il 7/12.
    """

    CARTELLA = ROOT / "node" / "suoni"

    def wav(self) -> list:
        return sorted(self.CARTELLA.glob("*.wav"))

    def test_ogni_suono_sta_nei_limiti_che_il_nodo_accetta(self):
        """Trenta secondi e 2 MB: sono i limiti del nodo, e un file nostro non può essere l'eccezione.

        Il nodo li fa rispettare a chi carica a mano; questi file non passano da lì, quindi se nessuno
        guardasse potremmo spedire un suono che il nodo stesso rifiuterebbe.
        """
        import struct
        import wave

        from mirto_node.server import MAX_SUONO_BYTE, MAX_SUONO_SECONDI  # noqa: PLC0415

        self.assertTrue(self.wav(), "la cartella dei suoni è vuota: la prova non prova niente")
        for p in self.wav():
            with self.subTest(p.name):
                self.assertLessEqual(p.stat().st_size, MAX_SUONO_BYTE,
                                     f"{p.name} pesa più di quanto il nodo accetti")
                with wave.open(str(p), "rb") as w:
                    secondi = w.getnframes() / float(w.getframerate() or 1)
                    self.assertEqual(w.getnchannels(), 1, f"{p.name} non è mono")
                    self.assertEqual(w.getsampwidth(), 2, f"{p.name} non è a 16 bit")
                    self.assertEqual(w.getframerate(), 22050, f"{p.name} non è a 22050 Hz")
                self.assertLessEqual(secondi, MAX_SUONO_SECONDI,
                                     f"{p.name} dura {secondi:.1f} s: il nodo lo taglierebbe")
                del struct

    def test_ogni_suono_e_scritto_nel_registro_della_cartella(self):
        """Di chi è, e con che diritto lo distribuiamo. Vale per un suono come per un modello."""
        registro = (self.CARTELLA / "README.md").read_text(encoding="utf-8")
        for p in self.wav():
            with self.subTest(p.name):
                self.assertIn(p.name, registro, f"{p.name} arriva coi nodi e non è dichiarato")

    def test_il_nodo_li_chiama_nostri_e_non_si_tolgono(self):
        """Chi guarda l'elenco non deve distinguere un suono calcolato da uno che è un file: per lui
        la parola «nostro» dice una cosa sola, «non l'ho messo io e non lo posso togliere»."""
        from mirto_node.audio import BUILTIN_SOUNDS, load_generated, load_sounds, suoni_di_libreria  # noqa: PLC0415

        nomi = suoni_di_libreria()
        self.assertEqual(nomi, sorted(p.stem.lower() for p in self.wav()),
                         "i nomi della libreria non corrispondono ai file")
        self.assertFalse(set(nomi) & set(BUILTIN_SOUNDS),
                         "un file ha lo stesso nome di un suono calcolato: uno dei due sparisce")
        # **Nell'audio generato, non nel dissuasore.** Il 9/12 il pianoforte del figlio di Marco
        # finiva fra i versi che spaventano gli uccelli, e all'azione di Natale non veniva nemmeno
        # offerto: sbagliato nelle due direzioni insieme. Un file che spediamo noi è un suono di casa.
        generato, dissuasore = load_generated(), load_sounds(None)
        for n in nomi:
            self.assertIn(n, generato, f"{n} non è fra i suoni dell'audio generato")
            self.assertTrue(generato[n], f"{n} è caricato vuoto")
            self.assertNotIn(n, dissuasore,
                             f"{n} è finito fra i suoni del dissuasore, che non si usa mai verso le persone")

    def test_arrivano_sul_nodo_in_tutt_e_tre_i_modi(self):
        """Installazione, immagine pubblica e aggiornamento da Mirto: se ne manca uno, un nodo ha la
        libreria e un altro no, e nessuno sa più cosa c'è sopra ciascuno."""
        def copia(copione: str, dove: str) -> bool:
            righe = (ROOT / "node" / copione).read_text(encoding="utf-8").splitlines()
            return any("$HERE/suoni" in r and dove in r for r in righe)

        self.assertTrue(copia("install.sh", "$DEST/suoni/"),
                        "l'installazione non copia i suoni dalla cartella del programma")
        self.assertTrue(copia("make_public_image.sh", "/opt/mirto-node/suoni/"),
                        "l'immagine pubblica non li porta dentro")
        self.assertIn('"suoni"', (ROOT / "mirto" / "actions" / "aggiorna_nodo.py").read_text(encoding="utf-8"),
                      "l'aggiornamento da Mirto non li manda")


class ChiMisuraEChiLeggeDevonoGuardareLoStessoFileTest(unittest.TestCase):
    """Il ritardo verso il router lo scrive `rete.sh` e lo legge `rete.py`: **un percorso, due file**.

    La guardia misura una volta al minuto perché quel ping lo fa già per decidere se salire la scala;
    `stato_rete` lo **legge** e non pinga, perché un ping dentro lo stato lo terrebbe fermo cinque
    secondi proprio quando serve. È la divisione giusta, e porta con sé il difetto di ogni divisione:
    il nome del file è scritto in due linguaggi diversi, e i due non possono importarsi a vicenda.

    Il giorno che uno dei due si sposta, **niente si rompe in modo visibile**: la guardia continua a
    scrivere, Mirto continua a leggere un file che non c'è, e il ritardo diventa «non lo so» per
    sempre. Che è indistinguibile da un nodo troppo vecchio per misurarlo — cioè un guasto travestito
    da versione vecchia. Questa prova legge il percorso dal copione e pretende che il modulo dica
    quello, invece di ripeterlo a mano: una terza copia sarebbe lo stesso difetto travestito da prova.
    """

    def test_anche_il_percorso_della_radio_e_lo_stesso_dai_due_lati(self):
        """Lo stesso difetto muto del ritardo, per i fatti della radio: banda, antenna, rumore.

        Se uno dei due si sposta, la guardia continua a scrivere e il nodo legge un file che non
        c'e: la banda diventa «non lo so» per sempre, e sembra un nodo troppo vecchio per dirla.
        """
        import re

        copione = (ROOT / "node" / "rete.sh").read_text(encoding="utf-8")
        modulo = (ROOT / "node" / "mirto_node" / "rete.py").read_text(encoding="utf-8")
        scritto = re.search(r'^RADIO_FATTI="\$\{MIRTO_RETE_RADIO:-([^}]+)\}"', copione, re.M)
        self.assertIsNotNone(scritto, "la guardia non dichiara piu dove lascia i fatti della radio")
        letto = re.search(r'^RADIO = Path\("([^"]+)"\)', modulo, re.M)
        self.assertIsNotNone(letto, "il modulo non dichiara piu dove li va a leggere")
        self.assertEqual(letto.group(1), scritto.group(1),
                         "chi scrive e chi legge guardano due file diversi: la banda diventa "
                         "«non lo so» per sempre, e sembra un nodo vecchio")

    def test_le_prove_della_guardia_non_scrivono_fuori_dalla_loro_cartella(self):
        """Ogni posto dove la guardia tiene il conto deve essere dirottabile, e le prove li dirottano tutti.

        Il 12/12 ho aggiunto il file del ritardo e aggiornato **un solo** elenco dei due: una prova ha
        scritto in `/run/mirto-rete-ritardo`, cioè sulla macchina di chi lancia la suite, fuori da
        ogni cartella temporanea. L'elenco qui si legge **dal copione**, non si riscrive: una terza
        copia sarebbe lo stesso difetto travestito da prova.
        """
        import inspect
        import re

        copione = (ROOT / "node" / "rete.sh").read_text(encoding="utf-8")
        # Solo le variabili il cui valore di serie è un percorso: `MIRTO_RETE_OGNI` è un numero di secondi.
        posti = set(re.findall(r'\$\{(MIRTO_RETE_[A-Z]+):-/[^}]*\}', copione))
        self.assertGreaterEqual(len(posti), 5, "il copione non dichiara più dove tiene il conto: "
                                               "questa prova è diventata cieca")
        ambiente = inspect.getsource(LaGuardiaDellaReteTest._ambiente)
        mancanti = sorted(p for p in posti if p not in ambiente)
        self.assertEqual(mancanti, [], f"le prove non dirottano {mancanti}: scrivono sul disco vero")

        # **E nell'altro verso**, che è il buco trovato falsificando questa prova: controllare che le
        # variabili dichiarate siano dirottate non dice niente su un percorso che smette di essere
        # una variabile. Scritto a mano, quel percorso tornerebbe a essere il disco vero e qui
        # resterebbe tutto verde. Quindi: togliendo i valori di serie dirottabili, nel copione non
        # deve restare **nessun** percorso di stato nudo.
        senza = re.sub(r'\$\{MIRTO_RETE_[A-Z]+:-[^}]*\}', '<dirottabile>', copione)
        nudi = [f"riga {i}: {riga.strip()[:70]}"
                for i, riga in enumerate(senza.splitlines(), 1)
                if re.search(r'/(?:run|var/lib|etc)/mirto', riga)]
        self.assertEqual(nudi, [], "percorsi di stato scritti a mano, che nessuna prova può "
                                   "dirottare:\n  " + "\n  ".join(nudi))

    def test_il_percorso_del_ritardo_e_lo_stesso_dai_due_lati(self):
        import re

        copione = (ROOT / "node" / "rete.sh").read_text(encoding="utf-8")
        modulo = (ROOT / "node" / "mirto_node" / "rete.py").read_text(encoding="utf-8")
        scritto = re.search(r'^RITARDO="\$\{MIRTO_RETE_RITARDO:-([^}]+)\}"', copione, re.M)
        self.assertIsNotNone(scritto, "la guardia non dichiara più dove lascia il ritardo")
        letto = re.search(r'^RITARDO = Path\("([^"]+)"\)', modulo, re.M)
        self.assertIsNotNone(letto, "il modulo non dichiara più dove lo va a leggere")
        self.assertEqual(letto.group(1), scritto.group(1),
                         "chi scrive e chi legge guardano due file diversi: il ritardo diventa "
                         "«non lo so» per sempre, e sembra un nodo vecchio")


class SenzaSudoESenzaRimediCheDiventanoGuastiTest(unittest.TestCase):
    """Due correzioni dell'8/12, nate dalla stessa giornata storta.

    La prima la chiede Marco dopo la quarta password: *«voglio darti accesso a lanciare te questi
    comandi»*. La via breve non è dare poteri, è **togliere il `sudo` da dove non serve**: i registri
    si leggono con l'appartenenza al gruppo `systemd-journal`, che esiste apposta. Ogni diagnosi di
    questi tre giorni è passata da un `sudo journalctl`, cioè da una password scritta a mano.

    La seconda è un rischio che mi ero preso senza dirlo, e che gli ho raccontato quando ha chiesto se
    l'aggiornamento avesse combinato guai: la guardia riassociava la radio con `nmcli device
    disconnect` seguito da `connect`. **`disconnect` mette la scheda in «scollegata a mano», e in
    quello stato NetworkManager non si riconnette più da solo**: se il `connect` falliva — per esempio
    perché proprio in quel momento il router si stava spostando — la radio restava giù per decisione.
    Un rimedio che può diventare il guasto che doveva curare non è un rimedio.
    """

    INSTALL = (ROOT / "node" / "install.sh").read_text(encoding="utf-8")
    GUARDIA = (ROOT / "node" / "rete.sh").read_text(encoding="utf-8")

    def test_chi_ha_installato_puo_leggere_i_registri_senza_sudo(self):
        self.assertIn("systemd-journal", self.INSTALL, "i registri restano dietro a un sudo")
        self.assertIn('usermod -aG systemd-journal "$SUDO_USER"', self.INSTALL,
                      "il gruppo non viene dato a chi ha installato il nodo")

    def test_e_il_nome_dell_utente_non_e_scritto_a_mano(self):
        """`$SUDO_USER` lo dice chi ha lanciato il comando: «mirto» scritto qui sarebbe sbagliato sul
        primo nodo installato da un utente che si chiama in un altro modo."""
        riga = next((r for r in self.INSTALL.splitlines() if "usermod -aG systemd-journal" in r), "")
        self.assertIn("SUDO_USER", riga, f"nome di utente scritto a mano: {riga.strip()}")

    def comandi(self) -> str:
        """Quello che la guardia **fa**, senza i commenti.

        Il commento che spiega perché `device disconnect` non c'è contiene quelle due parole: una
        prova che cerca nel testo intero vieta di spiegare la regola che fa rispettare.
        """
        return "\n".join(r for r in self.GUARDIA.splitlines() if not r.lstrip().startswith("#"))

    def test_la_guardia_non_scollega_mai_la_radio_a_mano(self):
        self.assertNotIn("device disconnect", self.comandi(),
                         "è tornato `nmcli device disconnect`: se il `connect` dopo fallisce, la "
                         "radio resta giù per decisione e nessuno la rialza più")

    def test_ma_la_riassocia_lo_stesso(self):
        """Togliere il rimedio sbagliato senza metterne uno giusto sarebbe peggio di prima."""
        self.assertRegex(self.comandi(), r"nmcli connection up",
                         "la guardia non riassocia più niente a tre minuti")


class IlSuonoDiCasaNonEUnDissuasoreTest(unittest.TestCase):
    """Marco, 9/12: *«ho riaperto Mirto ma il suono del Natale nell'azione è quello vecchio»*.

    Non era una cache da svuotare. L'8/12 avevo agganciato la libreria a `load_sounds`, che è la
    funzione del **dissuasore** — l'unico comando che la usa. Quindi il pianoforte di suo figlio
    finiva fra i versi che spaventano gli uccelli, e all'azione «🎄 Christmas is coming», che è un
    comando diverso (`audio_generato`), non veniva nemmeno offerto. Sbagliato nelle due direzioni
    insieme, e invisibile: nessuna prova guardava **in quale comando** finisse, solo che ci fosse.

    I due comandi non sono intercambiabili e la differenza non è tecnica: il dissuasore *non si usa
    mai verso le persone* ed è governato dai limiti del nodo; l'audio generato è «suoni, non allarmi»,
    ed è quello che si vuole sentire quando arriva qualcuno alla porta. Un file che spediamo noi è un
    suono di casa.
    """

    def test_la_libreria_sta_nellaudio_generato_e_non_nel_dissuasore(self):
        from mirto_node.audio import load_generated, load_sounds, suoni_di_libreria  # noqa: PLC0415

        nomi = suoni_di_libreria()
        self.assertTrue(nomi, "la libreria è vuota: la prova non prova niente")
        generato, dissuasore = load_generated(), load_sounds(None)
        for n in nomi:
            with self.subTest(n):
                self.assertIn(n, generato, f"{n} non è offerto dall'audio generato")
                self.assertNotIn(n, dissuasore, f"{n} è offerto come dissuasore")

    def test_ma_resta_nella_libreria_che_si_vede_nelle_impostazioni(self):
        """Chi guarda la scheda Suoni non sa quale comando li tiene, e non deve saperlo.

        Spostare il file di comando senza toccare l'elenco l'avrebbe fatto sparire da lì: la scheda
        legge i suoni del dissuasore, e da oggi quelli della libreria non ci sono più.
        """
        sorgente = (ROOT / "node" / "mirto_node" / "server.py").read_text(encoding="utf-8")
        pezzo = sorgente[sorgente.index("def sounds_state"):]
        pezzo = pezzo[:pezzo.index("\n    def ", 10)]
        self.assertIn("suoni_di_libreria()", pezzo, "l'elenco non guarda più la libreria")
        self.assertIn("GeneratedAudioDevice", pezzo,
                      "l'elenco non sa dove vivono adesso i suoni della libreria")


class UnSuonoCheSpediamoNoiSiChiamaComeQuelloCheSostituisceTest(unittest.TestCase):
    """Marco, 9/12 sera: *«sei sicuro che sta suonando il file che ti ho dato? a me non sembra»*.

    Non suonava. Il file l'avevo messo nel comando giusto, ma col **nome sbagliato**:
    `jingle_bells`, mentre l'azione «🎄 Christmas is coming» chiede il suono di nome `natale` — che
    il nodo si compone da sé con la matematica. Due suoni diversi che convivono: il file c'era, era
    offerto nella tendina, durava quel che doveva durare, e l'azione continuava a suonare la sua
    sintesi. Tutto verde, tutto sbagliato.

    **Il nome è il collegamento.** Un file che spediamo per *sostituire* un suono generato deve
    chiamarsi come quello, altrimenti non lo sostituisce: gli si siede accanto. E nessuna prova lo
    vedeva, perché tutte guardavano la libreria per conto suo e le azioni per conto loro. Queste due
    le guardano insieme, che è il punto dove il difetto viveva.
    """

    def test_ogni_suono_chiesto_da_unazione_nostra_esiste_davvero_sul_nodo(self):
        """Un'azione che chiede un suono che il nodo non ha è un'azione che non suona.

        L'elenco non è scritto a mano qui: è quello delle proposte, così un'azione nuova che chiede
        un suono nuovo porta con sé la sua prova invece di aggirarla.
        """
        from mirto.actions.presets import SUONO_RICHIESTO  # noqa: PLC0415
        from mirto_node.audio import load_generated, load_sounds  # noqa: PLC0415

        self.assertTrue(SUONO_RICHIESTO, "nessuna azione chiede un suono: la prova non prova niente")
        offerti = set(load_generated()) | set(load_sounds(None))
        for scopo, suono in SUONO_RICHIESTO.items():
            with self.subTest(scopo):
                self.assertIn(suono, offerti,
                              f"l'azione «{scopo}» chiede «{suono}», che il nodo non sa fare")

    def test_dove_c_e_un_nostro_file_suona_il_file_e_non_la_matematica(self):
        """Il file deve **vincere** sulla sintesi, non convivere con lei.

        La libreria si carica dopo i suoni composti proprio per questo: a nome uguale, il file prende
        il posto della matematica. Se un giorno l'ordine si invertisse, il nodo tornerebbe a suonare
        la sintesi senza che nessuno veda cambiare niente — tranne chi ascolta.
        """
        from mirto_node.audio import (  # noqa: PLC0415
            GENERATED_SOUNDS,
            RATE,
            CARTELLA_LIBRERIA,
            load_generated,
            nome_di_suono,
            wav_to_pcm,
        )

        file_nostri = sorted(CARTELLA_LIBRERIA.glob("*.wav"))
        self.assertTrue(file_nostri, "la libreria è vuota: la prova non prova niente")
        servito = load_generated(90, RATE)
        sostituiti = 0
        for p in file_nostri:
            nome = nome_di_suono(p.stem)
            with self.subTest(nome):
                self.assertEqual(servito[nome], wav_to_pcm(p.read_bytes(), RATE),
                                 f"«{nome}» non è il file che spediamo noi")
                if nome in GENERATED_SOUNDS:
                    sostituiti += 1
                    self.assertNotEqual(
                        servito[nome], GENERATED_SOUNDS[nome](volume=90, rate=RATE),
                        f"«{nome}» suona ancora la matematica: il file gli si è seduto accanto")
        self.assertTrue(sostituiti,
                        "nessun file della libreria sostituisce un suono generato: se è voluto, "
                        "nessuna azione di serie suonerà mai un file nostro")


class QuelloCheIlMacLasciaInGiroNonEUnSuonoTest(unittest.TestCase):
    """Il 9/12 sera, nella libreria del nodo di Marco, un suono di nome «__natale» che nessuno aveva
    messo — accanto al pianoforte di suo figlio, e marcato «nostro», quindi non si poteva togliere.

    Era il `tar` del Mac: per un file con attributi estesi spedisce accanto un `._nome.wav`,
    l'AppleDouble con quello che in un tar normale non entra. Non è un WAV (nel registro del nodo:
    «file does not start with RIFF id»), ma `glob("*.wav")` lo pesca — a differenza della shell, il
    `*` di pathlib prende anche i nomi che iniziano per punto — e `nome_di_suono()` lo trasformava in
    un nome plausibile.

    Il difetto si vedeva **solo sul ferro**: nel repository quel file non esiste, nasce durante il
    trasferimento. Qui si prova quello che si può provare da questa parte, che è la cosa giusta da
    tenere ferma comunque: *un file che comincia per punto non è un suono*, chiunque l'abbia lasciato
    lì. La cartella dice quali suoni spediamo, ma non tutto quello che ci finisce dentro l'abbiamo
    messo noi.
    """

    def _cartella(self) -> Path:
        """Una libreria finta: un suono vero, il suo AppleDouble, e il solito .DS_Store."""
        import struct
        import wave

        c = Path(tempfile.mkdtemp())
        with wave.open(str(c / "natale.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(struct.pack("<800h", *([1000] * 800)))
        (c / "._natale.wav").write_bytes(b"\x00\x05\x16\x07spazzatura di macOS")
        (c / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
        # **Un AppleDouble che è anche un WAV valido.** Senza questo, la prova dei suoni suonabili
        # passava per il motivo sbagliato: il `._natale.wav` vero non è un WAV, quindi lo scartava
        # l'errore di lettura e non la regola del punto — e una prova tenuta in piedi da un errore
        # non tiene niente. Questo file è leggibile, quindi solo la regola lo può lasciare fuori.
        with wave.open(str(c / "._furbo.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(struct.pack("<800h", *([500] * 800)))
        return c

    def test_un_file_che_comincia_per_punto_non_entra_nella_libreria(self):
        from mirto_node.audio import suoni_di_libreria  # noqa: PLC0415

        self.assertEqual(suoni_di_libreria(self._cartella()), ["natale"],
                         "la spazzatura di macOS compare fra i suoni che spediamo noi")

    def test_e_non_entra_nemmeno_fra_i_suoni_che_il_nodo_offre(self):
        """Il nome storto si vedeva qui: nella tendina dei suoni, pronto da scegliere in un'azione."""
        from mirto_node.audio import GENERATED_SOUNDS, load_generated  # noqa: PLC0415

        suoni = load_generated(90, 8000, libreria=self._cartella())
        intrusi = sorted(set(suoni) - set(GENERATED_SOUNDS) - {"natale"})
        self.assertEqual(intrusi, [], f"il nodo offre suoni che non ha nessuno messo: {intrusi}")

    def test_la_regola_sta_in_un_posto_solo(self):
        """Era un `glob("*.wav")` scritto in due punti, e il 9/12 i due punti hanno sbagliato insieme.

        Due posti che dicono la stessa cosa non vanno mai d'accordo: chi avesse corretto solo l'elenco
        dei nomi avrebbe lasciato il file finto dentro ai suoni suonabili, e viceversa — con la
        scheda Suoni e la tendina dell'azione che mostrano due liste diverse.
        """
        import inspect

        from mirto_node import audio as node_audio  # noqa: PLC0415

        for funzione in (node_audio.suoni_di_libreria, node_audio.load_generated):
            sorgente = inspect.getsource(funzione)
            with self.subTest(funzione.__name__):
                self.assertNotIn('glob("*.wav")', sorgente,
                                 "cerca i file da sé invece di chiedere a file_di_libreria")
                self.assertIn("file_di_libreria", sorgente)

    def test_e_non_viene_nemmeno_installato_sul_nodo(self):
        """Il nodo lo scarterebbe da sé, ma un file che non è un suono non deve nemmeno arrivare in /opt."""
        installa = (ROOT / "node" / "install.sh").read_text(encoding="utf-8")
        riga = next((r for r in installa.splitlines() if "suoni" in r and "-name" in r), "")
        self.assertTrue(riga, "install.sh non copia più i suoni della libreria")
        self.assertIn("! -name '.*'", riga,
                      "installa anche i file che il Mac lascia in giro accanto ai suoni")
