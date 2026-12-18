"""Bandiera (emoji) del paese DXCC: nome dell'entita' -> codice ISO -> indicatori regionali Unicode.
Sui sistemi che non disegnano le bandiere (es. Windows) compaiono le due lettere del paese."""

# nome (minuscolo, anche solo una parte) -> ISO 3166-1 alfa-2; le piu' specifiche per prime
_KEYS = (
    ("european russia", "RU"), ("asiatic russia", "RU"), ("kaliningrad", "RU"), ("russia", "RU"),
    ("european turkey", "TR"), ("asiatic turkey", "TR"), ("turkey", "TR"),
    ("sardinia", "IT"), ("italy", "IT"), ("sovereign military", "VA"), ("vatican", "VA"), ("san marino", "SM"),
    ("northern ireland", "GB"), ("england", "GB"), ("scotland", "GB"), ("wales", "GB"), ("guernsey", "GG"),
    ("jersey", "JE"), ("isle of man", "IM"), ("united kingdom", "GB"), ("shetland", "GB"),
    ("fed. rep. of germany", "DE"), ("germany", "DE"), ("corsica", "FR"), ("france", "FR"),
    ("monaco", "MC"), ("andorra", "AD"), ("liechtenstein", "LI"), ("luxembourg", "LU"), ("switzerland", "CH"),
    ("austria", "AT"), ("belgium", "BE"), ("netherlands", "NL"), ("denmark", "DK"), ("faroe", "FO"),
    ("greenland", "GL"), ("iceland", "IS"), ("norway", "NO"), ("svalbard", "SJ"), ("jan mayen", "SJ"),
    ("bouvet", "BV"), ("sweden", "SE"), ("finland", "FI"), ("aland", "AX"), ("market reef", "AX"),
    ("estonia", "EE"), ("latvia", "LV"), ("lithuania", "LT"), ("poland", "PL"), ("czech", "CZ"),
    ("slovak", "SK"), ("hungary", "HU"), ("slovenia", "SI"), ("croatia", "HR"), ("bosnia", "BA"),
    ("serbia", "RS"), ("montenegro", "ME"), ("kosovo", "XK"), ("north macedonia", "MK"), ("macedonia", "MK"),
    ("albania", "AL"), ("greece", "GR"), ("crete", "GR"), ("dodecanese", "GR"), ("bulgaria", "BG"),
    ("romania", "RO"), ("moldova", "MD"), ("ukraine", "UA"), ("belarus", "BY"), ("ireland", "IE"),
    ("spain", "ES"), ("balearic", "ES"), ("canary", "ES"), ("ceuta", "ES"), ("portugal", "PT"),
    ("azores", "PT"), ("madeira", "PT"), ("gibraltar", "GI"), ("malta", "MT"), ("cyprus", "CY"),
    ("united states", "US"), ("alaska", "US"), ("hawaii", "US"), ("puerto rico", "PR"), ("us virgin", "VI"),
    ("guam", "GU"), ("american samoa", "AS"), ("northern mariana", "MP"), ("canada", "CA"), ("mexico", "MX"),
    ("bermuda", "BM"), ("bahamas", "BS"), ("cuba", "CU"), ("jamaica", "JM"), ("haiti", "HT"),
    ("dominican", "DO"), ("cayman", "KY"), ("turks", "TC"), ("british virgin", "VG"), ("anguilla", "AI"),
    ("antigua", "AG"), ("montserrat", "MS"), ("guadeloupe", "GP"), ("martinique", "MQ"), ("dominica", "DM"),
    ("st. lucia", "LC"), ("st. vincent", "VC"), ("grenada", "GD"), ("barbados", "BB"), ("trinidad", "TT"),
    ("st. kitts", "KN"), ("st. barthelemy", "BL"), ("st. martin", "MF"), ("sint maarten", "SX"),
    ("aruba", "AW"), ("curacao", "CW"), ("bonaire", "BQ"), ("st. pierre", "PM"), ("belize", "BZ"),
    ("guatemala", "GT"), ("honduras", "HN"), ("el salvador", "SV"), ("nicaragua", "NI"), ("costa rica", "CR"),
    ("panama", "PA"), ("colombia", "CO"), ("venezuela", "VE"), ("guyana", "GY"), ("suriname", "SR"),
    ("french guiana", "GF"), ("ecuador", "EC"), ("galapagos", "EC"), ("peru", "PE"), ("bolivia", "BO"),
    ("brazil", "BR"), ("paraguay", "PY"), ("uruguay", "UY"), ("argentina", "AR"), ("chile", "CL"),
    ("falkland", "FK"), ("japan", "JP"), ("ogasawara", "JP"), ("south korea", "KR"), ("republic of korea", "KR"),
    ("north korea", "KP"), ("china", "CN"), ("hong kong", "HK"), ("macao", "MO"), ("taiwan", "TW"),
    ("mongolia", "MN"), ("philippines", "PH"), ("vietnam", "VN"), ("laos", "LA"), ("cambodia", "KH"),
    ("thailand", "TH"), ("myanmar", "MM"), ("malaysia", "MY"), ("singapore", "SG"), ("brunei", "BN"),
    ("indonesia", "ID"), ("papua", "PG"), ("india", "IN"), ("pakistan", "PK"), ("bangladesh", "BD"),
    ("sri lanka", "LK"), ("maldives", "MV"), ("nepal", "NP"), ("bhutan", "BT"), ("afghanistan", "AF"),
    ("iran", "IR"), ("iraq", "IQ"), ("israel", "IL"), ("jordan", "JO"), ("lebanon", "LB"), ("syria", "SY"),
    ("saudi", "SA"), ("kuwait", "KW"), ("bahrain", "BH"), ("qatar", "QA"), ("united arab", "AE"),
    ("oman", "OM"), ("yemen", "YE"), ("georgia", "GE"), ("armenia", "AM"), ("azerbaijan", "AZ"),
    ("kazakhstan", "KZ"), ("uzbekistan", "UZ"), ("turkmenistan", "TM"), ("tajikistan", "TJ"),
    ("kyrgyz", "KG"), ("australia", "AU"), ("lord howe", "AU"), ("macquarie", "AU"), ("heard", "HM"),
    ("christmas", "CX"), ("cocos", "CC"), ("norfolk", "NF"), ("new zealand", "NZ"), ("cook islands", "CK"),
    ("fiji", "FJ"), ("tonga", "TO"), ("samoa", "WS"), ("kiribati", "KI"), ("tuvalu", "TV"), ("nauru", "NR"),
    ("vanuatu", "VU"), ("solomon", "SB"), ("new caledonia", "NC"), ("french polynesia", "PF"),
    ("wallis", "WF"), ("marshall", "MH"), ("micronesia", "FM"), ("palau", "PW"), ("egypt", "EG"),
    ("libya", "LY"), ("tunisia", "TN"), ("algeria", "DZ"), ("morocco", "MA"), ("sudan", "SD"),
    ("ethiopia", "ET"), ("kenya", "KE"), ("uganda", "UG"), ("tanzania", "TZ"), ("rwanda", "RW"),
    ("burundi", "BI"), ("dr congo", "CD"), ("dem. rep. of the congo", "CD"), ("congo", "CG"), ("gabon", "GA"),
    ("cameroon", "CM"), ("nigeria", "NG"), ("ghana", "GH"), ("ivory coast", "CI"), ("senegal", "SN"),
    ("mali", "ML"), ("cape verde", "CV"), ("angola", "AO"), ("zambia", "ZM"), ("zimbabwe", "ZW"),
    ("malawi", "MW"), ("mozambique", "MZ"), ("madagascar", "MG"), ("mauritius", "MU"), ("mayotte", "YT"),
    ("reunion", "RE"), ("seychelles", "SC"), ("botswana", "BW"), ("namibia", "NA"), ("south africa", "ZA"),
    ("lesotho", "LS"), ("eswatini", "SZ"), ("swaziland", "SZ"), ("ascension", "SH"), ("st. helena", "SH"),
    ("tristan", "SH"), ("antarctica", "AQ"),
)


def iso_of(entity):
    e = (entity or "").lower()
    if not e:
        return ""
    for key, iso in _KEYS:
        if key in e:
            return iso
    return ""


def flag(entity):
    """Emoji bandiera dell'entita' (stringa vuota se sconosciuta)."""
    iso = iso_of(entity)
    if len(iso) != 2:
        return ""
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in iso)
