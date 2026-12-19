# SDR Multimode Decoder (SDR MM Dec v. 1.0)

Decodificatore multimodo e skimmer per radio **FlexRadio serie 6000/8000**, tramite **SmartSDR API** (TCP 4992) e flusso **DAX IQ** (VITA-49 su UDP, fino a 192 kHz). Riceve in HF e 6 m.
È la versione per Flex di [SDRConnect MM Decoder](https://github.com/IU4JNR/MMSKM).

> **Software gratuito.** Questo programma è e resterà gratuito; la donazione (pulsante *Buy me a coffee*) è del tutto volontaria e serve solo a incentivare lo sviluppo.
> *This software is and will always remain free; donating is voluntary and only encourages development.*

Manuale e guida in linea in **italiano e inglese** (`docs/Manuale_SDR_Multimode_Decoder.pdf`, `docs/Manual_SDR_Multimode_Decoder_EN.pdf`).

## Cosa fa

- Decodifica in parallelo molti segnali: **CW**, **RTTY** (45.45/50/75/100 baud), **PSK31/63**, **AMTOR/SITOR** (FEC e ARQ), **PACTOR-I**, con **riconoscimento automatico del modo** (attivo di default).
- **WSPR** (menu con i dial esatti, scheda dedicata), **Packet HF 300 baud**, **NAVTEX** (SITOR-B, menu Marittimo).
- Riconosce i nominativi (conferme, contesto CQ/DE/TEST, verifica dei call simili, database master) e li mostra in **Spot DX** con bandiera, Modo, Paese, **direzione (Dir °)**, stato DXCC/lavorato (import ADIF) ed export CSV/ADIF.
- Gli spot vanno anche sul **panadapter di SmartSDR** (`spot add`) e nel cluster telnet locale (porta 7300). **Spot RBN** con filtri.
- Panadapter/waterfall con zoom, AFC, Autotune, filtro CW regolabile, finestre di decodifica personalizzabili, bande 160–10 m dal menu a tendina e **GEN HF**; cambiando banda lo slice va in CW (GEN HF in USB).
- Guida in linea in stile Windows (sommario, indice, ricerca) e pulsante «Buy me a coffee».

## Uso

1. Avvia SmartSDR (o Maestro) con almeno uno slice aperto.
2. Avvia SDR Multimode Decoder, premi **Cerca** (o scrivi l'IP della radio) e **Connetti**. Il flusso DAX IQ viene creato in automatico.
3. Consenti l'app nel firewall di Windows (UDP in ingresso): l'installer lo propone.

## Non disponibile (rispetto a SDRConnect MM Decoder)

Con una Flex (HF + 6 m, max 192 kHz) **non** sono presenti ACARS, VDL2, RDS, Packet VHF e le bande V/U/SHF. Non implementati: GMDSS/DSC, Olivia, Contestia, DominoEX, Thor. VARA HF non è decodificabile; Winlink solo se su AX.25; DV/DMR/C4FM/D-STAR non realizzabili.

## Stato di verifica

Il percorso radio è provato con una radio SmartSDR **simulata** (TCP + VITA-49) e con segnali sintetici; WSPR, Packet HF e NAVTEX sono provati solo con segnali sintetici. Non è ancora stato verificato su una radio reale: segnala eventuali problemi allegando il Log.

## Compilazione

`build.bat` (Python 3.10+ e Inno Setup 6) oppure il workflow GitHub *Build SDR Multimode Decoder* (Actions → Run workflow, tag `v1.10-beta`), che crea la release con l'installer e i manuali.

---

# English

Multimode decoder and skimmer for **FlexRadio 6000/8000** radios over the **SmartSDR API** and **DAX IQ** stream (HF and 6 m, up to 192 kHz): CW, RTTY, PSK31/63, AMTOR/SITOR/NAVTEX, PACTOR-I, WSPR and 300-baud HF Packet, with automatic mode recognition, Spot DX table with flags and bearings, spots on the radio panadapter, Italian/English help and manuals. Not available on a Flex: ACARS, VDL2, RDS, VHF Packet. Untested on a real radio so far (simulated radio and synthetic signals only).

**Free software, voluntary donation** — this software is and will remain free; the *Buy me a coffee* button is entirely optional.

## Collegamento e aggiornamenti (v. 1.0)
- All'avvio un popup (nella lingua dell'installazione) chiede se collegarsi con **SmartSDR**, **AetherSDR** o **TCI**.
- All'avvio il programma cerca su GitHub una release più recente: se c'è compare il pulsante **Aggiorna**, che scarica l'installer, disinstalla la versione precedente e installa la nuova (impostazioni conservate).
- Il collegamento TCI è provato solo con un server simulato, non con un AetherSDR reale.

## Registrazione / Registration (v. 1.0)
- **IT** – Il programma è **gratuito** (donazione volontaria, nessun vantaggio per chi dona). Per la piena funzionalità richiede una **registrazione gratuita**: menu *Registrazione…* → *Richiedi il codice via email* (iu4jnr@gmail.com) → incolla il codice ricevuto. Senza codice funziona 30 minuti a ogni avvio (avviso dopo 20), poi si blocca e va riavviato. Il codice è legato all'hardware: se cambi computer o componenti principali serve una nuova registrazione. Le versioni beta non richiedono codice.
- **EN** – The program is **free** (voluntary donation, no advantage for donors). Full functionality requires a **free registration**: *Registration…* → *Request the code by email* → paste the code received. Without a code it works 30 minutes at every start (notice after 20), then stops and must be restarted. The code is tied to the hardware: a new computer or main components need a new registration. Beta versions need no code.
- **Generatore (solo autore)**: `tools/license_generator.py` (finestra grafica; `genkey` crea la coppia di chiavi, `issue` emette un codice e lo registra in `licenses.csv`). La chiave privata `*.key` non va mai nel repository (è nel `.gitignore`); il programma contiene solo la chiave pubblica (`flexcw/license_pub.py`). Il workflow produce anche `SDRMMD_LicenseGenerator.exe` come artefatto (non incluso nell'installer né nella release).
