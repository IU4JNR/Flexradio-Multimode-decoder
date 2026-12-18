"""Guida in linea in stile Windows: sommario ad albero, indice analitico, ricerca e argomenti con riquadri colorati."""
import os
import re
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from . import helpdata, helpdata_en

LANGS = {"it": (helpdata.HELP_TOPICS, helpdata.HELP_INTRO), "en": (helpdata_en.HELP_TOPICS, helpdata_en.HELP_INTRO)}
TR = {   # etichette dell'interfaccia
    "it": dict(back="◀ Indietro", fwd="Avanti ▶", toc="Sommario", save="Stampa / Salva…", pdf="Apri il manuale PDF",
               close="Chiudi", index="Indice", search="Cerca", go="Cerca", none="(nessun risultato)", lang="English",
               box=("ℹ  NOTA", "💡  SUGGERIMENTO", "⚠  ATTENZIONE", "🧪  DA VERIFICARE", "★  NOVITÀ")),
    "en": dict(back="◀ Back", fwd="Forward ▶", toc="Contents", save="Print / Save…", pdf="Open the PDF manual",
               close="Close", index="Index", search="Search", go="Search", none="(no results)", lang="Italiano",
               box=("ℹ  NOTE", "💡  TIP", "⚠  WARNING", "🧪  TO BE VERIFIED", "★  NEW")),
}

BOX = {  # tipo: (sfondo, colore del titolo, etichetta)
    "note": ("#14304f", "#7fb8ff", "ℹ  NOTA"),
    "tip": ("#123a22", "#6fdc97", "💡  SUGGERIMENTO"),
    "warn": ("#3d3010", "#ffc857", "⚠  ATTENZIONE"),
    "limit": ("#3d1616", "#ff8a8a", "🧪  DA VERIFICARE"),
    "new": ("#2b1d4d", "#c2a3ff", "★  NOVITÀ"),
}


def pdf_path(lang="it"):
    """Percorso del manuale PDF installato accanto al programma (o in docs/ durante lo sviluppo)."""
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else \
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs")
    for d in (base, os.path.join(base, "docs")):
        p = os.path.abspath(os.path.join(d, "Manual_Flex_Multimode_Decoder_EN.pdf" if lang == "en" else "Manuale_Flex_Multimode_Decoder.pdf"))
        if os.path.exists(p):
            return p
    return ""


def _plain(blocks):
    out = []
    for b in blocks:
        if b[0] in ("p", "li"):
            out.append(b[1])
        elif b[0] == "table":
            out += [" ".join(r) for r in b[1]]
        elif b[0] == "box":
            out.append(b[2])
            out.append(_plain(b[3]))
    return " ".join(out)


class HelpWindow(tk.Toplevel):
    def __init__(self, app, title="Guida", colors=None, start=None, lang="it"):
        super().__init__(app)
        self.app, self.lang = app, lang if lang in LANGS else "it"
        self.T, self.INTRO = LANGS[self.lang]
        self.tr = TR[self.lang]
        tr = self.tr
        c = colors or {}
        self.bg, self.panel, self.fg = c.get("bg", "#0d1117"), c.get("panel", "#161b22"), c.get("fg", "#e6edf3")
        self.acc = c.get("acc", "#58a6ff")
        self.title(title)
        self.geometry("1020x700")
        self.configure(bg=self.bg)
        self.topics = {t[0]: t for t in self.T}
        self.order = [t[0] for t in self.T]
        self.hist, self.pos = [], -1
        self.cur = None

        bar = ttk.Frame(self, padding=(8, 6))
        bar.pack(fill="x")
        self.b_back = ttk.Button(bar, text=tr["back"], command=lambda: self._nav(-1))
        self.b_back.pack(side="left")
        self.b_fwd = ttk.Button(bar, text=tr["fwd"], command=lambda: self._nav(1))
        self.b_fwd.pack(side="left", padx=4)
        ttk.Button(bar, text=tr["toc"], command=lambda: self.nb.select(0)).pack(side="left", padx=4)
        ttk.Button(bar, text=tr["save"], command=self._print).pack(side="left", padx=4)
        pdf = pdf_path(self.lang)
        ttk.Button(bar, text=tr["pdf"], command=self._open_pdf,
                   state="normal" if pdf else "disabled").pack(side="left", padx=4)
        ttk.Button(bar, text=tr["close"], command=self.destroy).pack(side="right")
        ttk.Button(bar, text=tr["lang"], command=self._switch_lang).pack(side="right", padx=6)

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw)
        pw.add(left, weight=1)
        self.nb = ttk.Notebook(left)
        self.nb.pack(fill="both", expand=True)

        # --- Sommario
        f1 = ttk.Frame(self.nb)
        self.nb.add(f1, text=tr["toc"])
        self.tree = ttk.Treeview(f1, show="tree", selectmode="browse")
        sb1 = ttk.Scrollbar(f1, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb1.set)
        sb1.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        parent = ""
        for t in self.T:
            if t[2] == 1:
                parent = self.tree.insert("", "end", iid=t[0], text="📘 " + t[1], open=True)
            else:
                self.tree.insert(parent, "end", iid=t[0], text="📄 " + t[1])
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._tree_sel())

        # --- Indice analitico
        f2 = ttk.Frame(self.nb)
        self.nb.add(f2, text=tr["index"])
        self.ix_var = tk.StringVar()
        e = ttk.Entry(f2, textvariable=self.ix_var)
        e.pack(fill="x", padx=4, pady=4)
        self.ix_list = tk.Listbox(f2, bg=self.panel, fg=self.fg, selectbackground=self.acc, relief="flat",
                                  activestyle="none", exportselection=False)
        self.ix_list.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self._index = self._build_index()
        self._fill_index()
        self.ix_var.trace_add("write", lambda *a: self._fill_index())
        self.ix_list.bind("<Double-Button-1>", lambda e: self._index_go())
        self.ix_list.bind("<Return>", lambda e: self._index_go())

        # --- Cerca
        f3 = ttk.Frame(self.nb)
        self.nb.add(f3, text=tr["search"])
        self.q_var = tk.StringVar()
        qe = ttk.Entry(f3, textvariable=self.q_var)
        qe.pack(fill="x", padx=4, pady=4)
        qe.bind("<Return>", lambda e: self._search())
        ttk.Button(f3, text=tr["go"], command=self._search).pack(anchor="e", padx=4)
        self.q_list = tk.Listbox(f3, bg=self.panel, fg=self.fg, selectbackground=self.acc, relief="flat",
                                 activestyle="none", exportselection=False)
        self.q_list.pack(fill="both", expand=True, padx=4, pady=4)
        self.q_hits = []
        self.q_list.bind("<Double-Button-1>", lambda e: self._search_go())
        self.q_list.bind("<Return>", lambda e: self._search_go())

        # --- Contenuto
        right = ttk.Frame(pw)
        pw.add(right, weight=4)
        sb = ttk.Scrollbar(right)
        sb.pack(side="right", fill="y")
        self.txt = tk.Text(right, wrap="word", bg=self.panel, fg=self.fg, relief="flat", padx=22, pady=14,
                           yscrollcommand=sb.set, borderwidth=0, cursor="arrow", spacing1=2, spacing3=4,
                           font=("Segoe UI", 11))
        self.txt.pack(fill="both", expand=True)
        sb.config(command=self.txt.yview)
        fam = tkfont.Font(font=self.txt["font"]).actual("family")
        self.txt.tag_configure("h1", font=(fam, 18, "bold"), foreground=self.acc, spacing1=4, spacing3=10)
        self.txt.tag_configure("h2", font=(fam, 14, "bold"), foreground=self.acc, spacing1=10, spacing3=6)
        self.txt.tag_configure("li", lmargin1=28, lmargin2=44)
        self.txt.tag_configure("b", font=(fam, 11, "bold"))
        self.txt.tag_configure("code", font=("Consolas", 10), background="#222b36")
        self.txt.tag_configure("th", font=(fam, 10, "bold"), background="#1f3a5f", lmargin1=12, lmargin2=12)
        self.txt.tag_configure("td", lmargin1=12, lmargin2=12, background="#1b222c")
        for k, (bg, fgc, lab) in BOX.items():
            self.txt.tag_configure("box_" + k, background=bg, lmargin1=22, lmargin2=22, rmargin=14, spacing1=1, spacing3=1)
            self.txt.tag_configure("boxt_" + k, background=bg, foreground=fgc, font=(fam, 9, "bold"),
                                   lmargin1=22, lmargin2=22, spacing1=8)
        self.txt.bind("<Key>", lambda e: "break" if e.keysym not in ("Prior", "Next", "Up", "Down", "Home", "End") else None)
        self.show(start or self.order[0])

    # ------------------------------------------------------------ navigazione
    def _tree_sel(self):
        s = self.tree.selection()
        if s and s[0] != self.cur:
            self.show(s[0])

    def _nav(self, d):
        n = self.pos + d
        if 0 <= n < len(self.hist):
            self.pos = n
            self.show(self.hist[n], push=False)

    def show(self, tid, push=True):
        t = self.topics.get(tid)
        if not t:
            return
        self.cur = tid
        if push:
            self.hist = self.hist[:self.pos + 1] + [tid]
            self.pos = len(self.hist) - 1
        self.b_back.state(["!disabled"] if self.pos > 0 else ["disabled"])
        self.b_fwd.state(["!disabled"] if self.pos < len(self.hist) - 1 else ["disabled"])
        try:
            if self.tree.selection() != (tid,):
                self.tree.selection_set(tid)
                self.tree.see(tid)
        except tk.TclError:
            pass
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("end", t[1] + "\n", "h1" if t[2] == 1 else "h2")
        if tid == self.order[0] and self.INTRO:
            for b in self.INTRO:
                self._block(b)
        for b in t[3]:
            self._block(b)
        # capitoli senza testo proprio: elenca i sottoargomenti come collegamenti
        if not t[3]:
            i = self.order.index(tid)
            for oid in self.order[i + 1:]:
                if self.topics[oid][2] == 1:
                    break
                self._link(oid)
        self.txt.configure(state="disabled")
        self.txt.yview_moveto(0)
        self.title_text = t[1]

    def _link(self, oid):
        tag = "lnk_" + oid
        self.txt.insert("end", "   ➜ " + self.topics[oid][1] + "\n", ("li", tag))
        self.txt.tag_configure(tag, foreground=self.acc, underline=True)
        self.txt.tag_bind(tag, "<Button-1>", lambda e, o=oid: self.show(o))
        self.txt.tag_bind(tag, "<Enter>", lambda e: self.txt.configure(cursor="hand2"))
        self.txt.tag_bind(tag, "<Leave>", lambda e: self.txt.configure(cursor="arrow"))

    def _rich(self, text, *tags):
        """Testo con **grassetto** non presente nell'HTML semplificato: il codice `x` non c'e'; si inserisce piano."""
        self.txt.insert("end", text, tags)

    def _block(self, b, boxkind=None):
        tags = ("box_" + boxkind,) if boxkind else ()
        k = b[0]
        if k == "p":
            self.txt.insert("end", b[1] + "\n", tags)
        elif k == "li":
            self.txt.insert("end", "•  " + b[1] + "\n", ("li",) + tags)
        elif k == "table":
            for i, r in enumerate(b[1]):
                self.txt.insert("end", "   " + "   │   ".join(r) + "\n", ("th" if i == 0 else "td",) + tags)
            self.txt.insert("end", "\n")
        elif k == "box":
            kind, title, body = b[1], b[2], b[3]
            lab = self.tr["box"][list(BOX).index(kind) if kind in BOX else 0]
            self.txt.insert("end", f"{lab}  ·  {title}\n" if title else f"{lab}\n", ("boxt_" + kind,))
            for sb in body:
                self._block(sb, kind)
            self.txt.insert("end", "\n")

    # ------------------------------------------------------------ indice / ricerca
    def _build_index(self):
        items = {}
        for t in self.T:
            items[re.sub(r"^\d+\.\s*", "", t[1])] = t[0]
            for b in t[3]:
                if b[0] == "table" and len(b[1]) > 1:
                    for r in b[1][1:]:
                        k = re.sub(r"\s+", " ", r[0]).strip()
                        if 2 < len(k) < 40:
                            items.setdefault(k, t[0])
                elif b[0] == "box" and b[2]:
                    items.setdefault(re.sub(r"^(Novità|Nota|Suggerimento|Attenzione|Limiti?)\s*[·:]?\s*", "", b[2]).strip() or b[2], t[0])
        return sorted(((k, v) for k, v in items.items() if k), key=lambda kv: kv[0].lower())

    def _fill_index(self):
        q = self.ix_var.get().strip().lower()
        self.ix_list.delete(0, "end")
        self._ix_shown = [kv for kv in self._index if q in kv[0].lower()]
        for k, _ in self._ix_shown:
            self.ix_list.insert("end", k)

    def _index_go(self):
        s = self.ix_list.curselection()
        if s:
            self.show(self._ix_shown[s[0]][1])

    def _search(self):
        q = self.q_var.get().strip().lower()
        self.q_list.delete(0, "end")
        self.q_hits = []
        if not q:
            return
        words = q.split()
        for t in self.T:
            hay = (t[1] + " " + _plain(t[3])).lower()
            if all(w in hay for w in words):
                self.q_hits.append(t[0])
                self.q_list.insert("end", t[1])
        if not self.q_hits:
            self.q_list.insert("end", self.tr["none"])

    def _search_go(self):
        s = self.q_list.curselection()
        if s and self.q_hits:
            self.show(self.q_hits[s[0]])

    # ------------------------------------------------------------ azioni
    def _switch_lang(self):
        other = "en" if self.lang == "it" else "it"
        app = self.app
        self.destroy()
        app._help(lang=other)

    def _open_pdf(self):
        p = pdf_path(self.lang)
        if not p:
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(p)               # noqa
            else:
                import webbrowser
                webbrowser.open("file://" + p)
        except Exception:
            pass

    def _print(self):
        from tkinter import filedialog
        f = filedialog.asksaveasfilename(parent=self, defaultextension=".txt", initialfile="Guida.txt")
        if not f:
            return
        with open(f, "w", encoding="utf-8") as fh:
            for t in self.T:
                fh.write(t[1] + "\n" + "=" * len(t[1]) + "\n" + _plain(t[3]) + "\n\n")
