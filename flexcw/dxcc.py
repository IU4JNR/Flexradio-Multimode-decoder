"""Paese DXCC di un nominativo.

Fonte principale: cty.dat (country-files.com), se disponibile. Altrimenti una tabella integrata
semplificata che copre i prefissi principali (puo' sbagliare su prefissi rari ed eccezioni).
"""
import os
import re
import sys
import urllib.request
from collections import namedtuple
from functools import lru_cache

from .config import config_dir

Entity = namedtuple("Entity", "name cont valid")

CTY_URLS = (
    "https://www.country-files.com/cty/cty.dat",
    "https://www.country-files.com/bigcty/cty.dat",
    "http://www.country-files.com/cty/cty.dat",
)

_OVERRIDES = re.compile(r"\(\d+\)|\[\d+\]|<[^>]*>|\{[^}]*\}|~[^~]*~")
_SUFFIXES = {"P", "M", "MM", "AM", "QRP", "QRPP", "A", "B", "LH", "T", "R", "J", "AA", "AG", "AE", "KT", "SK"}


def _builtin_lines():
    L = """
Italy|EU|I
Sardinia|EU|IS0 IM0
San Marino|EU|T7
Vatican|EU|HV
Sovereign Military Order of Malta|EU|1A
Malta|EU|9H
Germany|EU|DA DB DC DD DE DF DG DH DJ DK DL DM DN DO DP DQ DR
France|EU|F TM TP TQ TV TW HW HX HY
Corsica|EU|TK
Monaco|EU|3A
Andorra|EU|C3
Guadeloupe|NA|FG TO
Martinique|NA|FM
French Guiana|SA|FY
Reunion Island|AF|FR
Mayotte|AF|FH
St. Pierre & Miquelon|NA|FP
New Caledonia|OC|FK TX
French Polynesia|OC|FO
Wallis & Futuna|OC|FW
St. Barthelemy|NA|FJ
St. Martin|NA|FS
England|EU|G M 2E
Scotland|EU|GM MM 2M
Wales|EU|GW MW 2W
Northern Ireland|EU|GI MI 2I
Isle of Man|EU|GD MD 2D
Jersey|EU|GJ MJ 2J
Guernsey|EU|GU MU 2U
Ireland|EU|EI EJ
Spain|EU|EA EB EC ED EE EF EG EH AM AN AO
Balearic Islands|EU|EA6 EB6 EC6 ED6 EE6 EF6 EG6 EH6 AM6 AN6 AO6
Canary Islands|AF|EA8 EB8 EC8 ED8 EE8 EF8 EG8 EH8 AM8 AN8 AO8
Ceuta & Melilla|AF|EA9 EB9 EC9 ED9 EE9 EF9 EG9 EH9 AM9 AN9 AO9
Portugal|EU|CS CT CQ CR
Azores|EU|CU CT8 CQ8 CR8 CS8
Madeira Islands|AF|CT3 CQ3 CR3 CS3
Gibraltar|EU|ZB ZG
Netherlands|EU|PA PB PC PD PE PF PG PH PI
Curacao|SA|PJ2
Bonaire|SA|PJ4
Sint Maarten|NA|PJ7
Aruba|SA|P4
Suriname|SA|PZ
Belgium|EU|ON OO OP OQ OR OS OT
Luxembourg|EU|LX
Switzerland|EU|HB HE
Liechtenstein|EU|HB0
Austria|EU|OE
Denmark|EU|OZ OU OV 5P 5Q
Faroe Islands|EU|OY
Greenland|NA|OX XP
Norway|EU|LA LB LC LD LE LF LG LH LI LJ LK LL LM LN
Svalbard|EU|JW
Jan Mayen|EU|JX
Bouvet|AF|3Y
Sweden|EU|SA SB SC SD SE SF SG SH SI SJ SK SL SM 7S 8S
Finland|EU|OF OG OH OI
Aland Islands|EU|OH0 OF0 OG0 OI0
Market Reef|EU|OJ0
Iceland|EU|TF
Poland|EU|SN SO SP SQ SR 3Z HF
Czech Republic|EU|OK OL
Slovak Republic|EU|OM
Hungary|EU|HA HG
Romania|EU|YO YP YQ YR
Bulgaria|EU|LZ
Greece|EU|SV SW SX SY SZ J4
Crete|EU|SV9 SW9 SX9 SY9 SZ9 J49
Dodecanese|EU|SV5 SW5 SX5 SY5 SZ5 J45
European Turkey|EU|TA1 TB1 TC1 YM1
Asiatic Turkey|AS|TA TB TC YM
Cyprus|AS|5B C4 H2 P3
Serbia|EU|YT YU
Montenegro|EU|4O
Croatia|EU|9A
Slovenia|EU|S5
Bosnia-Herzegovina|EU|E7
North Macedonia|EU|Z3
Albania|EU|ZA
Kosovo|EU|Z6
Ukraine|EU|UR US UT UU UV UW UX UY UZ EM EN EO
Belarus|EU|EU EV EW
Moldova|EU|ER
Lithuania|EU|LY
Latvia|EU|YL
Estonia|EU|ES
Georgia|AS|4L
Armenia|AS|EK
Azerbaijan|AS|4J 4K
Japan|AS|JA JB JC JD JE JF JG JH JI JJ JK JL JM JN JO JP JQ JR JS 7J 7K 7L 7M 7N 8J 8N
Ogasawara|AS|JD1
China|AS|BA BB BC BD BG BH BI BJ BK BL BM BN BO BP BQ BR BS BT XS 3H 3I 3J 3K 3L 3M 3N 3O 3P 3Q 3R 3S 3T 3U
Taiwan|AS|BU BV BW BX
Hong Kong|AS|VR
Macao|AS|XX9
South Korea|AS|HL DS DT 6K 6L 6M 6N
North Korea|AS|P5 HM
India|AS|VU AT AU AV AW 8T 8U 8V 8W 8X 8Y
Nepal|AS|9N
Bhutan|AS|A5
Bangladesh|AS|S2 S3
Sri Lanka|AS|4S 4R
Maldives|AS|8Q
Pakistan|AS|AP AQ AR AS 6P 6Q 6R 6S
Afghanistan|AS|T6 YA
Thailand|AS|HS E2
Vietnam|AS|3W XV
Cambodia|AS|XU
Laos|AS|XW
Myanmar|AS|XY XZ
Malaysia|AS|9M2 9M4 9W2 9W4
East Malaysia|OC|9M6 9M8 9W6 9W8
Singapore|AS|9V S6
Brunei|OC|V8
Indonesia|OC|JZ PK PL PM PN PO YB YC YD YE YF YG YH 7A 7B 7C 7D 7E 7F 7G 7H 7I 8A 8B 8C 8D 8E 8F 8G 8H 8I
Philippines|OC|DU DV DW DX DY DZ 4D 4E 4F 4G 4H 4I
Mongolia|AS|JT JU JV
Kazakhstan|AS|UN UO UP UQ
Uzbekistan|AS|UJ UK UL UM
Turkmenistan|AS|EZ
Tajikistan|AS|EY
Kyrgyzstan|AS|EX
Israel|AS|4X 4Z
Jordan|AS|JY
Lebanon|AS|OD
Syria|AS|YK 6C
Iraq|AS|YI
Iran|AS|EP EQ 9B 9C 9D
Saudi Arabia|AS|HZ 7Z 8Z
Kuwait|AS|9K
Bahrain|AS|A9
Qatar|AS|A7
United Arab Emirates|AS|A6
Oman|AS|A4
Yemen|AS|7O
Australia|OC|VK AX VH VI VJ VL VM VN VZ
Norfolk Island|OC|VK9N
Lord Howe Island|OC|VK9L
Christmas Island|OC|VK9X
Cocos-Keeling Islands|OC|VK9C
Heard Island|AF|VK0H
Macquarie Island|OC|VK0M
New Zealand|OC|ZL ZM
Cook Islands|OC|ZK1 E5
Fiji|OC|3D2
Tonga|OC|A3
Samoa|OC|5W
American Samoa|OC|AH8 KH8 NH8 WH8
Papua New Guinea|OC|P2
Solomon Islands|OC|H4
Vanuatu|OC|YJ
Kiribati|OC|T3
Tuvalu|OC|T2
Nauru|OC|C2
Palau|OC|T8
Micronesia|OC|V6
Marshall Islands|OC|V7
Hawaii|OC|AH6 KH6 NH6 WH6 AH7 KH7 NH7 WH7
Guam|OC|AH2 KH2 NH2 WH2
Northern Mariana Islands|OC|AH0 KH0 NH0 WH0
United States|NA|K N W AA AB AC AD AE AF AG AI AJ AK
Alaska|NA|KL NL WL AL
Puerto Rico|NA|KP3 KP4 NP3 NP4 WP3 WP4
US Virgin Islands|NA|KP2 NP2 WP2
Canada|NA|VE VA VO VY CF CG CH CI CJ CK CY CZ XJ XK XL XM XN XO
Mexico|NA|XA XB XC XD XE XF XG XH XI 4A 4B 4C 6D 6E 6F 6G 6H 6I 6J
Cuba|NA|CL CM CO T4
Dominican Republic|NA|HI
Haiti|NA|HH
Jamaica|NA|6Y
Bahamas|NA|C6
Bermuda|NA|VP9
Cayman Islands|NA|ZF
Turks & Caicos|NA|VP5
British Virgin Islands|NA|VP2V
Anguilla|NA|VP2E
Montserrat|NA|VP2M
Barbados|NA|8P
Trinidad & Tobago|SA|9Y 9Z
Grenada|NA|J3
St. Lucia|NA|J6
St. Vincent|NA|J8
Antigua & Barbuda|NA|V2
St. Kitts & Nevis|NA|V4
Dominica|NA|J7
Costa Rica|NA|TI TE
Panama|NA|HO HP H3 H8 H9 3E 3F
Guatemala|NA|TD TG
Honduras|NA|HQ HR
El Salvador|NA|HU YS
Nicaragua|NA|HT H6 H7 YN
Belize|NA|V3
Brazil|SA|PP PQ PR PS PT PU PV PW PX PY ZV ZW ZX ZY ZZ
Argentina|SA|LU LO LP LQ LR LS LT LV LW L2 L3 L4 L5 L6 L7 L8 L9 AY AZ
Chile|SA|CA CB CC CD CE XQ XR 3G
Uruguay|SA|CV CW CX
Paraguay|SA|ZP
Bolivia|SA|CP
Peru|SA|OA OB OC 4T
Ecuador|SA|HC HD
Galapagos Islands|SA|HC8 HD8
Colombia|SA|HJ HK 5J 5K
Venezuela|SA|YV YW YX YY 4M
Guyana|SA|8R
Falkland Islands|SA|VP8
South Africa|AF|ZR ZS ZT ZU
Egypt|AF|SU 6A 6B
Morocco|AF|CN 5C 5D 5E 5F 5G
Algeria|AF|7R 7T 7U 7V 7W 7X 7Y
Tunisia|AF|3V TS
Libya|AF|5A
Kenya|AF|5Y 5Z
Tanzania|AF|5H 5I
Uganda|AF|5X
Rwanda|AF|9X
Burundi|AF|9U
Ethiopia|AF|ET 9E 9F
Sudan|AF|ST 6T 6U
Nigeria|AF|5N 5O
Ghana|AF|9G
Ivory Coast|AF|TU
Senegal|AF|6V 6W
Mali|AF|TZ
Cameroon|AF|TJ
Gabon|AF|TR
Congo|AF|TN
DR Congo|AF|9O 9P 9Q 9R 9S 9T
Angola|AF|D2 D3
Zambia|AF|9I 9J
Zimbabwe|AF|Z2
Botswana|AF|A2
Namibia|AF|V5
Mozambique|AF|C8 C9
Madagascar|AF|5R 5S 6X
Mauritius|AF|3B8
Seychelles|AF|S7
Malawi|AF|7Q
Lesotho|AF|7P
Eswatini|AF|3DA
Cape Verde|AF|D4
St. Helena|AF|ZD7
Ascension Island|AF|ZD8
Tristan da Cunha|AF|ZD9
Antarctica|AN|CE9 KC4 8J1
"""
    out = []
    for line in L.strip().splitlines():
        name, cont, pre = line.split("|")
        out.append((name, cont, pre.split()))
    # Russia: distretti europei, asiatici (8, 9, 0) e Kaliningrad (2)
    eu, asia, kgd = ["R", "U"], [], []
    letters = [f"R{c}" for c in "ABCDEFGHIJKLMNOQTUVWXYZ"] + [f"U{c}" for c in "ABCDEFGHI"]
    for p in ["R", "U"] + letters:
        asia += [p + "8", p + "9", p + "0"]
        kgd.append(p + "2")
    eu += letters
    out.append(("European Russia", "EU", eu))
    out.append(("Asiatic Russia", "AS", asia))
    out.append(("Kaliningrad", "EU", kgd))
    return out


class Dxcc:
    def __init__(self):
        self.prefix = {}
        self.exact = {}
        self.coords = {}             # entita' -> (lat N, lon E) da cty.dat (altrimenti tabella geo.COORDS)
        self.full = False            # True se caricato cty.dat
        self.source = "tabella integrata"
        self.count = 0
        self._load_builtin()

    # ------------------------------------------------------------ caricamento
    def _load_builtin(self):
        self.prefix, self.exact = {}, {}
        for name, cont, pres in _builtin_lines():
            ent = Entity(name, cont, True)
            for p in pres:
                self.prefix[p] = ent
        self.full = False
        self.source = "tabella integrata (semplificata)"
        self.count = len({e.name for e in self.prefix.values()})
        self.lookup.cache_clear()

    def load_cty_text(self, text):
        prefix, exact, names, coords = {}, {}, set(), {}
        cur, acc = None, []
        for raw in text.splitlines():
            if not raw.strip():
                continue
            if raw[0] not in " \t":
                parts = [p.strip() for p in raw.split(":")]
                if len(parts) < 8:
                    continue
                valid = not parts[7].startswith("*")
                cur = Entity(parts[0], parts[3], valid)
                try:
                    coords[parts[0]] = (float(parts[4]), -float(parts[5]))     # cty.dat: longitudine positiva a ovest
                except ValueError:
                    pass
                names.add(parts[0])
                acc = []
                continue
            if cur is None:
                continue
            acc.append(raw.strip())
            if raw.rstrip().endswith(";"):
                for tok in " ".join(acc).rstrip(";").split(","):
                    tok = _OVERRIDES.sub("", tok.strip()).upper()
                    if not tok:
                        continue
                    if tok.startswith("="):
                        exact[tok[1:]] = cur
                    else:
                        prefix[tok] = cur
                acc = []
        if len(names) < 100 or not prefix:
            raise ValueError("cty.dat non valido")
        self.prefix, self.exact, self.coords = prefix, exact, coords
        self.full, self.source, self.count = True, "cty.dat", len(names)
        self.lookup.cache_clear()
        return len(names)

    def latlon(self, entity):
        """(lat, lon) del centro dell'entita' (cty.dat se caricato, altrimenti tabella approssimata) o None."""
        from .geo import COORDS
        return self.coords.get(entity) or COORDS.get(entity)

    def load_cty_file(self, path):
        with open(path, "r", encoding="latin-1") as f:
            return self.load_cty_text(f.read())

    def auto_load(self, cfg_path=""):
        """Cerca cty.dat: percorso nelle impostazioni, cartella dati dell'app, file incluso nell'installer."""
        cands = []
        if cfg_path:
            cands.append(cfg_path)
        cands.append(os.path.join(config_dir(), "cty.dat"))
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        cands.append(os.path.join(base, "flexcw", "data", "cty.dat"))
        cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "cty.dat"))
        for p in cands:
            if p and os.path.isfile(p):
                try:
                    self.load_cty_file(p)
                    return p
                except Exception:
                    continue
        return None

    @staticmethod
    def download_cty(dest=None, urls=CTY_URLS, timeout=20):
        """Scarica cty.dat. Ritorna il percorso del file salvato oppure None."""
        dest = dest or os.path.join(config_dir(), "cty.dat")
        for u in urls:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "FlexMultimodeDecoder"})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    data = r.read()
                if len(data) < 50000:
                    continue
                Dxcc().load_cty_text(data.decode("latin-1"))     # verifica che sia valido
                with open(dest, "wb") as f:
                    f.write(data)
                return dest
            except Exception:
                continue
        return None

    # ---------------------------------------------------------------- ricerca
    @lru_cache(maxsize=4096)
    def lookup(self, call):
        call = (call or "").upper().strip()
        if not call:
            return None
        if call in self.exact:
            return self.exact[call]
        if "/" in call:
            parts = [p for p in call.split("/") if p]
            while len(parts) > 1 and (parts[-1] in _SUFFIXES or (len(parts[-1]) == 1 and parts[-1].isdigit())):
                parts.pop()
            if len(parts) == 2:
                a, b = sorted(parts, key=len)          # a = parte corta (prefisso), b = nominativo
                if a in self.exact:
                    return self.exact[a]
                e = self._longest(a if not a.isdigit() else b)
                if e:
                    return e
                return self._longest(b)
            call = parts[0] if parts else call
            if call in self.exact:
                return self.exact[call]
        return self._longest(call)

    def _longest(self, s):
        for i in range(min(len(s), 6), 0, -1):
            e = self.prefix.get(s[:i])
            if e:
                return e
        return None
