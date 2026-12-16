"""Tabella Morse e decodificatore del keying (una istanza per canale)."""
from collections import deque

MORSE = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E", "..-.": "F",
    "--.": "G", "....": "H", "..": "I", ".---": "J", "-.-": "K", ".-..": "L",
    "--": "M", "-.": "N", "---": "O", ".--.": "P", "--.-": "Q", ".-.": "R",
    "...": "S", "-": "T", "..-": "U", "...-": "V", ".--": "W", "-..-": "X",
    "-.--": "Y", "--..": "Z",
    "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4",
    ".....": "5", "-....": "6", "--...": "7", "---..": "8", "----.": "9",
    ".-.-.-": ".", "--..--": ",", "..--..": "?", "-..-.": "/", "-...-": "=",
    "-....-": "-", ".--.-.": "@",
    ".-.-.": "<AR>", "-.--.": "<KN>", "...-.-": "<SK>",
}


class KeyDecoder:
    MIN_DOT, MAX_DOT = 0.020, 0.250

    def __init__(self, frame_dt):
        self.dt = frame_dt
        self.dot = 0.06
        self.on = False
        self.run = 0
        self.off_acc = 0
        self.elems = ""
        self.recent = deque(maxlen=20)
        self.letter_done = True
        self.space_done = True
        self.good = 0.6          # regolarita' del keying (0..1)
        self.valid = 0.7         # quota di lettere riconosciute (non '?')
        self.short = 0.3         # quota di lettere di un solo elemento (E/T): tipico del rumore
        self.letters = 0         # lettere emesse in totale

    @property
    def quality(self):
        """Qualita' complessiva 0..1: keying regolare, lettere valide, poco 'rumore' E/T/I."""
        pen = max(0.0, self.short - 0.35) * 1.5
        q = self.good * self.valid * max(0.0, 1.0 - pen)
        w = self.wpm
        if w < 8 or w > 45:                  # velocita' implausibile: tipico di rumore
            q *= 0.6
        if self.letters < 6:                 # troppo presto per fidarsi
            q = min(q, 0.5)
        return max(0.0, min(1.0, q))

    @property
    def wpm(self):
        return 1.2 / self.dot

    # ------------------------------------------------------------------
    def feed(self, amps, thr_hi, thr_lo):
        out = []
        on, run = self.on, self.run
        for a in amps:
            if on:
                if a < thr_lo:
                    self._on_end(run, out)
                    on = False
                    run = 1
                else:
                    run += 1
            else:
                if a > thr_hi:
                    self.off_acc += run
                    on = True
                    run = 1
                else:
                    run += 1
        self.on, self.run = on, run
        if not on:
            total = (self.off_acc + run) * self.dt
            if not self.letter_done and total >= 2.2 * self.dot:
                self._emit_letter(out)
            if self.letter_done and not self.space_done and total >= 5.5 * self.dot:
                out.append(" ")
                self.space_done = True
        return "".join(out)

    def _emit_letter(self, out):
        if self.elems:
            ch = MORSE.get(self.elems, "?")
            out.append(ch)
            self.letters += 1
            self.valid = 0.9 * self.valid + 0.1 * (0.0 if ch == "?" else 1.0)
            self.short = 0.9 * self.short + 0.1 * (1.0 if len(self.elems) == 1 else 0.0)
        self.elems = ""
        self.letter_done = True

    def _on_end(self, run, out):
        dt, dot = self.dt, self.dot
        d = run * dt
        if d < max(0.3 * dot, 2 * dt):          # glitch: conta come pausa
            self.off_acc += run
            return
        gap = self.off_acc * dt
        if not self.letter_done and gap >= 2.2 * dot:
            self._emit_letter(out)
        if self.letter_done and not self.space_done and gap >= 5.5 * dot:
            out.append(" ")
        self.off_acc = 0
        if d > 8 * dot and d > 0.6:             # portante lunga / tune
            self.elems = ""
            self.letter_done = True
            self.space_done = True
            return
        self._learn(d)
        dot = self.dot
        self.elems += "-" if d >= 2.0 * dot else "."
        if len(self.elems) > 7:
            self.elems = ""
        ok = abs(d / dot - 1) < 0.4 or abs(d / dot - 3) < 0.9
        self.good = 0.93 * self.good + 0.07 * (1.0 if ok else 0.0)
        self.letter_done = False
        self.space_done = False

    def _learn(self, d):
        r = self.recent
        r.append(d)
        n = len(r)
        if n < 3:
            return
        xs = sorted(r)
        c1, c2 = xs[n // 5], xs[-1 - n // 5]
        for _ in range(6):
            thr = 0.5 * (c1 + c2)
            lo = [x for x in xs if x < thr]
            hi = [x for x in xs if x >= thr]
            if not lo or not hi:
                break
            c1, c2 = sum(lo) / len(lo), sum(hi) / len(hi)
        est = None
        if c1 > 0 and 2.0 <= c2 / c1 <= 4.5:
            est = 0.5 * (c1 + c2 / 3.0)
        else:
            m = sum(xs) / n
            q = m / self.dot
            if 0.6 < q < 1.5:
                est = m
            elif 2.2 < q < 4.0:
                est = m / 3.0
        if est:
            self.dot = min(self.MAX_DOT, max(self.MIN_DOT, 0.6 * self.dot + 0.4 * est))
