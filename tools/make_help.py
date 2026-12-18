"""Genera flexcw/helpdata.py (argomenti dell'help interno) dal manuale illustrato in HTML.
Uso: python tools/make_help.py"""
import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
JOBS = (("Manuale_Flex_Multimode_Decoder.html", "helpdata.py"), ("Manual_Flex_Multimode_Decoder_EN.html", "helpdata_en.py"))


class P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.topics = []          # [(id, titolo, livello, [blocchi])]
        self.cur = None
        self.stack = []           # contesto: box
        self.txt = []
        self.mode = None          # h2, h3, p, li, th, td, bt
        self.row = None
        self.table = None
        self.box = None
        self.bold = 0

    def _flush(self, kind):
        t = re.sub(r"\s+", " ", "".join(self.txt)).strip()
        self.txt = []
        return t

    def _add(self, b):
        if self.box is not None:
            self.box["body"].append(b)
        elif self.cur is not None:
            self.cur[3].append(b)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "")
        if tag == "h2":
            self.mode = "h2"; self.txt = []; self._id = a.get("id", "")
        elif tag == "h3":
            self.mode = "h3"; self.txt = []
        elif tag == "div" and "box" in cls.split():
            kind = next((k for k in ("note", "tip", "warn", "limit", "new") if k in cls.split()), "note")
            self.box = {"kind": kind, "title": "", "body": []}
        elif tag == "b" and "t" in cls.split() and self.box is not None:
            self.mode = "bt"; self.txt = []
        elif tag in ("p", "li") and self.cur is not None and self.mode is None:
            self.mode = tag; self.txt = []
        elif tag == "table":
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("th", "td") and self.row is not None:
            self.mode = tag; self.txt = []
        elif tag == "br":
            self.txt.append(" ")

    def handle_endtag(self, tag):
        if tag == "h2" and self.mode == "h2":
            t = self._flush("h2")
            self.cur = (self._id, t, 1, [])
            self.topics.append(self.cur)
            self.mode = None
        elif tag == "h3" and self.mode == "h3":
            t = self._flush("h3")
            self.cur = (self._id + "_%d" % len(self.topics), t, 2, [])
            self.topics.append(self.cur)
            self.mode = None
        elif tag == "b" and self.mode == "bt":
            self.box["title"] = self._flush("bt"); self.mode = None
        elif tag in ("p", "li") and self.mode == tag:
            t = self._flush(tag)
            if t:
                self._add(("p" if tag == "p" else "li", t))
            self.mode = None
        elif tag in ("th", "td") and self.mode == tag:
            self.row.append(self._flush(tag)); self.mode = None
        elif tag == "tr" and self.row is not None:
            self.table.append(self.row); self.row = None
        elif tag == "table" and self.table is not None:
            self._add(("table", self.table)); self.table = None
        elif tag == "div" and self.box is not None:
            b, self.box = self.box, None
            if self.cur is not None:
                self.cur[3].append(("box", b["kind"], b["title"], b["body"]))
            else:
                self.intro = getattr(self, "intro", []) + [("box", b["kind"], b["title"], b["body"])]

    def handle_data(self, d):
        if self.mode in ("h2", "h3", "p", "li", "th", "td", "bt"):
            self.txt.append(d)
        elif self.box is not None and self.mode is None:
            pass


def build(src, dst):
    SRC, DST = os.path.join(ROOT, "docs", src), os.path.join(ROOT, "flexcw", dst)
    p = P()
    p.feed(open(SRC, encoding="utf-8").read())
    # il primo argomento: introduzione (riquadro iniziale); il sommario HTML viene scartato
    topics = [t for t in p.topics if t[1]]
    out = ["# generato da tools/make_help.py dal manuale illustrato: NON modificare a mano",
           "HELP_TOPICS = " + repr(topics) + "\n",
           "HELP_INTRO = " + repr(getattr(p, "intro", [])) + "\n"]
    open(DST, "w", encoding="utf-8").write("\n".join(out))
    print(dst, len(topics), "argomenti")


def main():
    for s, d in JOBS:
        build(s, d)


if __name__ == "__main__":
    main()
