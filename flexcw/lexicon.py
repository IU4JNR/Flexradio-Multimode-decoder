"""Euristica lessicale per il CW: separa le parole decodificate "incollate" (spazi mancanti) usando
le abbreviazioni dei radioamatori e i vocabolari comuni di inglese e italiano.

Esempi: CQDX -> CQ DX, CQDE -> CQ DE, QRZDE -> QRZ DE, TNXFBQSO -> TNX FB QSO,
        CQCQDEIU4JNRK -> CQ CQ DE IU4JNR K. Un nominativo valido o una parola nota non viene mai spezzato.
"""
import re

CALL_RE = re.compile(
    r"^(?:[A-Z0-9]{1,3}/)?(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}(?:/[A-Z0-9]{1,4})?$")

HAM = """
CQ DE DX QRZ QRL QRM QRN QRP QRO QRT QRV QRX QRS QRQ QRU QRA QRG QRH QRI QRK QSB QSL QSO QSY QSX QSA QSD QSK QSP
QSU QTH QTR QTC QTA QTE QTF QTI QTO QTU QTV QTX QZ TEST CONTEST PSE PLS TNX TKS TU TKX UR URS RST RS RPRT REPORT
K KN KS AR SK BK BT AS AA AB AL BN CL CW SSB FM AM RTTY PSK FT8 GM GA GE GN GD GB GL GUD OM YL XYL HI HW FB ES AGN
ANT RIG PWR PA WX TEMP NAME NAM OP NR FER CPY CFM CUL CUAGN CUAG VY DR EU NA SA AF OC AN WKD WID WID WAS BTU SRI
SORRY BCNU BURO DIRECT BUREAU SOTA POTA IOTA WWFF DXPED DXPEDITION UP DN DOWN SPLIT LIST NIL NW NOW HR HERE
LID LOG LOGGED TRX TX RX TEST ANS ANSWER CALL CALLING CHK CKT COND CONDX CUZ DIPOLE YAGI VERT HEX BEAM WIRE
EME MS ES ELSE ENUF FINE FM GUD GM HAM HPE HOPE LOCATOR LOC LOCAL MNI MANY OLD ON OK OT PAT PX QUAD
RCVR RECEIVER RFI RIG SIG SIGS SKED SRI STN SUM TEMP TFC THX TMW TNX TRIED UFB VFB VY WATT WATTS WIRE WK WKD
WL WUD XMTR XTAL YR YRS 73 88 99 5NN 599 579 559 449 339 599 R ROGER QSLVIA VIA PSE QRZ DE CQ AGN NR
""".split()

EN = """
THE AND YOU FOR ARE IS MY YOUR NAME HERE WITH THANK THANKS YOU PLEASE GOOD MORNING AFTERNOON EVENING NIGHT DAY
FINE BUSINESS RIG ANTENNA ANTENNAS WEATHER SUNNY RAIN COLD HOT WARM SNOW CLOUDY WIND TEMP RECEIVER STATION
RADIO LOCATION QTH CALL CALLING SIGNAL STRONG WEAK READ REPORT COPY COPIED AGAIN SLOWER SLOW FAST SPEED WORDS
PER MINUTE HOW WHAT WHERE WHEN THIS THAT HAVE HAS WILL WELL VERY MUCH MANY SOME BEST REGARDS WISH LUCK HOPE
SEE YOU NEXT TIME BYE HELLO HI OLD MAN FRIEND CONTEST CONTACT LOGGING LOGGED NEW COUNTRY ZONE NUMBER SERIAL
SORRY NOT SURE TRY TRYING QSO FROM ABOUT ALSO WORK WORKED WORKING WITH FOR OVER OUT START END STOP WAIT
""".split()

IT = """
CIAO GRAZIE MILLE PREGO BUONGIORNO BUONASERA BUONANOTTE BUONA BUON SERA GIORNATA MATTINA POMERIGGIO NOTTE
MIO TUO NOME QUI QTH ANTENNA ANTENNE METEO SOLE PIOGGIA FREDDO CALDO NUVOLOSO VENTO TEMPERATURA RICEVITORE
STAZIONE RADIO SEGNALE FORTE DEBOLE RAPPORTO COPIA RIPETI RIPETERE ANCORA PIANO VELOCE VELOCITA PAROLE
MINUTO COME COSA DOVE QUANDO QUESTO QUELLO HO HAI HA SONO SEI SIAMO MOLTO BENE MALE ANCHE TUTTI TUTTO PIU MENO
SALUTI CORDIALI AUGURI FORTUNA SPERO RIVEDERCI ARRIVEDERCI ALLA PROSSIMA VOLTA AMICO VECCHIO OM
CONTATTO NUOVO PAESE ZONA NUMERO SERIALE SCUSA SCUSATE SICURO PROVO FINE ATTENDI ATTENDO ATTENDERE
DA PER CON SENZA TRA FRA UNA UNO UN DEL DELLA DELLE DEI NEL NELLA SUL SULLA ITALIA ITALIANO ITALIANA
""".split()

VOCAB = set(w for w in HAM + EN + IT if w)
PRIORITY = set(HAM)                                  # le abbreviazioni radioamatoriali pesano di piu'
SINGLE = {"K", "R"}
_NUM = re.compile(r"^(?:[0-9]{2,4}|[0-9]NN|[0-9]{2}[NT])$")
MAX_LEN = 48

_master = None


def set_master(master):
    """Facoltativo: il database master aiuta a distinguere un call che finisce per K da 'call + K'."""
    global _master
    _master = master


def _is_call(t):
    return len(t) >= 4 and any(ch.isdigit() for ch in t) and bool(CALL_RE.match(t))


def _piece_cost(t):
    if t in VOCAB:
        base = 1.0 if t in PRIORITY else 1.25
        return base + (0.6 if t in SINGLE else 0.0) if len(t) == 1 else base
    if _NUM.match(t):
        return 1.2
    if _is_call(t):
        c = 2.0
        if t[-1] == "K" and _is_call(t[:-1]) and not (_master is not None and t in _master):
            c += 1.8                       # IU4JNRK = IU4JNR + K, salvo che il master conosca il call
        return c
    return None


def known(w):
    return w in VOCAB or bool(_NUM.match(w)) or _is_call(w)


def split_word(w):
    """Lista di parole in cui spezzare w (se non va spezzata: [w])."""
    n = len(w)
    if n < 4 or n > MAX_LEN or not w.isalnum() and "/" not in w:
        return [w]
    if "?" in w:
        return [w]
    if _is_call(w):                         # un nominativo isolato non si spezza (IU4JNK e' un call valido)...
        if (w[-1] == "K" and _master is not None and w not in _master and w[:-1] in _master):
            return [w[:-1], "K"]            # ...salvo che il master conosca solo la versione senza K
        return [w]
    if known(w):
        return [w]
    INF = float("inf")
    best = [(INF, None)] * (n + 1)
    best[0] = (0.0, [])
    for i in range(1, n + 1):
        for j in range(max(0, i - 24), i):
            if best[j][0] == INF:
                continue
            c = _piece_cost(w[j:i])
            if c is None:
                # frammento sconosciuto ai bordi (inizio/fine segnale perso): al massimo 2 caratteri
                if (j == 0 or i == n) and i - j <= 2 and w[j:i].isalnum() and not (j == 0 and i == n):
                    c = 3.5
                else:
                    continue
            tot = best[j][0] + c
            if tot < best[i][0]:
                best[i] = (tot, best[j][1] + [w[j:i]])
    pieces = best[n][1]
    if pieces:
        unknown = [p for p in pieces if _piece_cost(p) is None]
        if len(pieces) - len(unknown) >= (3 if unknown else 2) and len(unknown) <= 1:
            return pieces
    return [w]


def resegment_text(text):
    """Applica split_word alle parole complete di un testo (l'ultima, forse in corso, non viene toccata)."""
    parts = re.split(r"(\s+)", text)
    out = []
    for k, p in enumerate(parts):
        last = k == len(parts) - 1
        if p and not p.isspace() and not last:
            out.append(" ".join(split_word(p)))
        else:
            out.append(p)
    return "".join(out)
