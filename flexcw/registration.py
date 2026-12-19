"""Registrazione VOLONTARIA: un'email all'autore con nominativo e nome, solo per sapere chi usa il programma.
Il programma e' gratuito e senza limitazioni, con o senza registrazione."""
from urllib.parse import quote

from . import __version__

REG_EMAIL = "iu4jnr@gmail.com"

TEXTS = {
    "it": {
        "title": "Registrazione volontaria",
        "info": ("SDR Multimode Decoder è un software GRATUITO e senza alcuna limitazione, e tale resterà.\n\n"
                 "La registrazione è del tutto VOLONTARIA e non obbligatoria: serve solo all'autore (IU4JNR) per sapere "
                 "chi usa il programma. Se vuoi registrarti, indica nominativo e nome (facoltativi) e premi il pulsante: "
                 "si apre il tuo programma di posta con il messaggio già pronto da inviare.\n\n"
                 "Privacy: all'autore arriva solo quello che scrivi tu nel messaggio, usato solo per statistiche; "
                 "puoi chiederne la cancellazione scrivendo allo stesso indirizzo."),
        "call": "Nominativo (facoltativo)",
        "name": "Nome (facoltativo)",
        "send": "Invia la registrazione via email",
        "copy": "Copia il testo del messaggio",
        "close": "Chiudi",
        "btn": "Registrazione…",
        "subject": "Registrazione SDR Multimode Decoder {v}",
        "body": "Registrazione volontaria - SDR Multimode Decoder {v}\nNominativo: {call}\nNome: {name}\n",
    },
    "en": {
        "title": "Voluntary registration",
        "info": ("SDR Multimode Decoder is FREE software with no limitation whatsoever, and will remain so.\n\n"
                 "Registration is entirely VOLUNTARY and not required: it only lets the author (IU4JNR) know "
                 "who uses the program. If you wish to register, enter your callsign and name (both optional) and press the button: "
                 "your mail program opens with the message ready to send.\n\n"
                 "Privacy: the author only receives what you write in the message, used only for statistics; "
                 "you can ask for its deletion by writing to the same address."),
        "call": "Callsign (optional)",
        "name": "Name (optional)",
        "send": "Send the registration by email",
        "copy": "Copy the message text",
        "close": "Close",
        "btn": "Registration…",
        "subject": "SDR Multimode Decoder {v} registration",
        "body": "Voluntary registration - SDR Multimode Decoder {v}\nCallsign: {call}\nName: {name}\n",
    },
}


def texts(lang):
    return TEXTS["en" if lang == "en" else "it"]


def message_text(lang, call="", name=""):
    return texts(lang)["body"].format(v=__version__, call=call.strip(), name=name.strip())


def mailto_url(lang, call="", name=""):
    t = texts(lang)
    return (f"mailto:{REG_EMAIL}?subject={quote(t['subject'].format(v=__version__))}"
            f"&body={quote(message_text(lang, call, name))}")
