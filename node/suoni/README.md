# I suoni che arrivano col programma

Qui stanno i suoni della **libreria del nodo** che sono file. Gli altri — rapace, falco, sparo,
cannoncino, allarme corvi — non sono file: il nodo se li compone con qualche riga di matematica
(`audio.BUILTIN_SOUNDS`), e per quelli non c'è niente da scrivere qui.

Un file in questa cartella arriva su ogni nodo con l'installazione, compare nella libreria dei suoni
come **nostro**, e non si può togliere né sovrascrivere con un suono caricato a mano: per toglierlo si
toglie da qui e si aggiorna il nodo.

Finisce nel comando **audio generato** («suoni, non allarmi»), non nel dissuasore: un dissuasore non
si usa mai verso le persone, e quello che spediamo noi è un suono di casa — quello che si vuole
sentire quando arriva qualcuno alla porta. L'8/12 era finito nel posto sbagliato e all'azione di
Natale non veniva nemmeno offerto; adesso lo tiene una prova.

Ogni file va scritto in questa tabella **prima** di essere aggiunto, e una prova lo pretende: un suono
che arriva con il programma lo distribuiamo noi, quindi di ognuno si deve sapere chi l'ha fatto e con
che diritto — è la stessa regola dei modelli in `THIRD_PARTY_NOTICES.md`.

I limiti sono quelli del nodo, e anche quelli li tiene una prova: **al massimo 30 secondi e 2 MB**,
mono, 22050 Hz, 16 bit. Si prepara così:

    ffmpeg -i partenza.m4a -vn -ac 1 -ar 22050 -c:a pcm_s16le -af "volume=-1.8dB" -t 30 nome.wav

**Il nome del file è il collegamento, e conta più di quanto sembri.** Un file che serve a *sostituire*
un suono che il nodo si compone da sé deve chiamarsi **come quello**: la libreria si carica dopo la
matematica, quindi a nome uguale il file prende il posto della sintesi. Con un nome diverso non la
sostituisce — gli si siede accanto, e le azioni di serie continuano a suonare la sintesi. È andata
così il 9/12: il pianoforte si chiamava `jingle_bells`, l'azione «🎄 Christmas is coming» chiede
`natale`, e per mezza giornata il file c'era, compariva nella tendina, durava quel che doveva durare —
e non suonava mai. Adesso lo tiene una prova, che guarda la libreria e le azioni **insieme**.

| file | cos'è | di chi è | note |
|---|---|---|---|
| `natale.wav` | il ritornello di *Jingle Bells* al pianoforte, 7,5 s | registrato dal figlio di Marco Dalicco l'8/12/2026, e distribuito con Mirto sotto la licenza del progetto (Apache-2.0) | la melodia di J. L. Pierpont (1857) è di pubblico dominio. Dal file originale: 1,8 dB di margine sotto il fondo scala, perché i picchi erano incollati al soffitto e una cassa piccola su un picco schiacciato fa un crepitio invece di una nota. Si chiama `natale` perché **prende il posto** del `natale` che il nodo si componeva da sé: è il suono che chiede l'azione «🎄 Christmas is coming» |
