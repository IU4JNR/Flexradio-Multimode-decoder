# Flex CW Skimmer

Skimmer CW multicanale per radio FlexRadio (SmartSDR API). Riceve lo stream **DAX IQ** del panadapter,
rileva tutti i segnali CW nella banda coperta (fino a 192 kHz), li decodifica in parallelo e genera spot.

## Cosa fa

- Si collega alla radio via **SmartSDR API** (TCP 4992), con ricerca automatica delle radio in rete.
- Crea uno stream **DAX IQ** (24/48/96/192 kHz) agganciato al panadapter scelto.
- Rileva e decodifica fino a 120 segnali CW contemporaneamente, con stima automatica della velocità (WPM).
- Riconosce i nominativi (con conferma su più ripetizioni / contesto CQ, DE, TEST).
- Invia gli spot **al panadapter della radio** (`spot add`) e a un **cluster telnet locale** (porta 7300)
  a cui collegare N1MM+, DXLab, Logger32, Win-Test, ecc.
- Pulsanti banda (160–10 m) per spostare il panadapter.

## Edizione SDRconnect (1.1.0 beta)

- **1.1.0 beta**: spot dal Reverse Beacon Network (vedi sotto).
- **1.0.1 beta**: avviso all'avvio sul Full IQ richiesto; nessun errore di invio dopo la disconnessione; disconnessione piu robusta. Nuova icona (sfondo bianco, sinusoide nera e scritta MMDEC).

Versione separata per **SDRconnect** (SDRplay, 1.0.6 o successiva) che usa la sua WebSocket API (porta 5454) per IQ e controllo.
Stessi decoder e funzioni (CW, RTTY, PSK, AMTOR/SITOR, PACTOR, riconoscimento automatico). Differenze: nessuno spot sulla radio,
cluster telnet sulla porta 7301, sintonia sul VFO di SDRconnect, flusso IQ decimato a ~192 kHz.
Compilazione: workflow **Build SDR Connect MM decoder (beta)** (tag `sdrconnect-v1.1.0-beta`), installer `SDRConnectMMDecoder-Setup-1.1.0-beta.exe`.
Beta: realizzata dalla documentazione pubblica dell'API; richiede il Full IQ abilitato in SDRconnect. Verificata con SDRconnect reale (1.0.12) e con un finto server (`tests/test_sdrconnect.py`).

## Novità 1.5.0 (Flex) / 1.1.0 beta (SDR Connect MM decoder)

- **Spot RBN** (Reverse Beacon Network, `telnet.reversebeacon.net:7000`): scheda "Spot RBN" con casella "Mostra spot RBN".
- **Filtri per continente**: chi spotta (continente dello skimmer) e chi viene spottato. Esempio: W1WW spotta IU4JNR = NA→EU.
  Filtri anche per banda e dB minimi; marcatori azzurri sullo spettro; doppio clic per sintonizzare.

## Novità 1.4.0

- **AMTOR / SITOR** (FEC e ARQ, 100 baud) e **PACTOR-I** (100/200 baud, pacchetti validati dal CRC16).
- **Riconoscimento automatico del modo**: prova RTTY, AMTOR, PACTOR, PSK31/63 e si blocca su quello che produce dati validi.
- **Parole CW incollate**: euristica con abbreviazioni radioamatoriali e vocabolari EN/IT (CQDX → CQ DX, QRZDE → QRZ DE).
- PACTOR II/III/IV e G-TOR non sono supportati. I decoder sono verificati solo con segnali sintetici.

## Novità 1.3.0

- **RTTY** a 45.45, 50, 75 e 100 baud, con **autoselezione del baud** o scelta manuale; opzione "inverti" mark/space.
- **PSK31 e PSK63** (con scelta automatica del baud se sono attivi entrambi).
- Menu **Modi** nella barra (CW, RTTY, PSK31, PSK63, baud RTTY) e scheda **RTTY / PSK** nelle impostazioni.
- **Bandplan digitale** separato (modificabile): RTTY/PSK non vengono mai decodificati fuori dai suoi limiti. I valori predefiniti sono una proposta da verificare.
- Colonna **Modo** negli spot e nei canali; il modo viene inviato alla radio, al cluster e scritto nell'ADIF.
- I decoder digitali sono verificati con segnali sintetici (`tests/test_digital.py`); il collaudo su segnali reali va fatto in aria.

## Novità 1.2.0

- **Riconoscimento del rumore**: qualità per canale (keying, lettere valide, E/T/I spurie, velocità plausibile); i canali rumorosi non mostrano testo né generano spot. Filtro "Qualità ≥" accanto all'SNR, colonna Q% negli spot.
- **Finestre regolabili**: separatori trascinabili tra panadapter, waterfall e tabelle; caselle per mostrare/nascondere ogni finestra; layout ricordato.
- **Anti-duplicati**: un nominativo non si ripete se non si sposta di almeno 200 Hz (impostabile).
- **Durata massima spot** (predefinita 30 min, 0 = illimitata): conta dall'ultima decodifica del nominativo; lo spot sulla radio viene rinnovato.
- **Finestre di decodifica flottanti** (tasto destro su un segnale): testo bianco su nero, chiamante in rosso, corrispondente in verde.
- **Verifica dei call**: tra call simili sulla stessa frequenza vince il più ripetuto (l'altro viene cancellato); database **master** (DTA/SCP) per verificare/correggere.
- **Zoom del panadapter** (rotella, trascinamento, pulsanti) e **AFC** sui canali.
- **Icona CWSK** (waterfall) per programma e installer; il segue-banda segue anche i cambi fatti dalla radio.
- **Manuale**: pulsante *Aiuto* nell'app, `MANUALE.txt` installato con il programma (sorgente: `docs/MANUALE.txt`).

## Novità 1.1.0

- **Bandplan per banda** (Impostazioni → Bandplan e decodifica). Predefiniti: 160m 1800-1850, 80m 3500-3570, 40m 7000-7070, 30m 10100-10140, 20m 14000-14070, 17m 18068-18120, 15m 21000-21080, 12m 24890-24920, 10m 28000-28300 kHz. Il decoder non va mai oltre questi limiti.
- **Riduzione dello spettro decodificato**: modalità *Bandplan*, *Segmento* (per banda, sempre tagliato al bandplan) o *Slice* (± kHz attorno agli slice della radio).
- **Waterfall** con clic per marcare e doppio clic per sintonizzare lo slice attivo (solo dentro il bandplan).
- **Tabella spot** con colori, ordinamento, filtri (SNR, banda, solo nuovi, testo), esportazione CSV/ADIF.
- **DXCC e log**: Paese/continente (cty.dat o tabella integrata approssimata), importazione del log ADIF per evidenziare *nuovo DXCC* / *nuova banda*, avviso sonoro per i nuovi.
- Tema scuro.

## Requisiti

- SmartSDR in esecuzione (o radio raggiungibile in rete) con almeno un panadapter aperto.
- Windows 10/11 a 64 bit per l'installer.

## Come ottenere l'installer Windows

**Opzione A – sul tuo PC Windows**

1. Installa [Python 3.10+](https://www.python.org/downloads/) (con tkinter) e [Inno Setup 6](https://jrsoftware.org/isdl.php).
2. Doppio clic su `build.bat`.
3. L'installer è in `dist\FlexCWSkimmer-Setup-1.5.0.exe`.

**Opzione B – senza Windows, con GitHub**

1. Carica la cartella in un repository GitHub.
2. Esegui il workflow *Build Windows installer* (Actions → Run workflow, oppure crea un tag `v1.0.0`).
3. Scarica l'artefatto `FlexCWSkimmer-Setup`.

L'installer crea le voci nel menu Start, la regola del firewall (opzionale) e un disinstallatore.

## Uso

1. Avvia l'app, premi **Cerca** (o scrivi l'IP della radio) e **Connetti**.
2. In **Impostazioni** inserisci il tuo nominativo.
3. Scegli la banda: gli spot compaiono nella tabella, nel panadapter e sul cluster telnet.
4. Nel logger, aggiungi un cluster telnet `localhost:7300`.

Se i segnali risultano specchiati rispetto alla frequenza reale, attiva **Inverti I/Q**.

## Struttura

```
flexcw/vita.py      parser VITA-49
flexcw/flexapi.py   client SmartSDR API + ricevitore DAX IQ
flexcw/dsp.py       rilevamento segnali + decodifica multicanale
flexcw/morse.py     decodificatore Morse adattivo
flexcw/spots.py     validazione nominativi + cluster telnet
flexcw/app.py       controller
flexcw/gui.py       interfaccia Tk
tests/test_dsp.py   collaudo con CW sintetico
tests/test_digital.py   collaudo RTTY/PSK sintetici (decoder e motore)
installer/          script Inno Setup
```

## Note

Il motore DSP è collaudato con segnali sintetici (`python tests/test_dsp.py`). Il collegamento alla radio
usa i comandi SmartSDR API documentati (`stream create type=dax_iq`, `spot add`, ecc.) ma va verificato
con la tua radio e versione di SmartSDR: in caso di rifiuto, il **Log** mostra la risposta esatta della radio.
