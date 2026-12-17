"""Client WebSocket minimale (RFC 6455, solo ws://), senza dipendenze esterne."""
import base64
import hashlib
import os
import socket
import struct
import threading

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WsError(Exception):
    pass


class WsClient:
    def __init__(self, host, port, path="/", timeout=5.0):
        self.host, self.port, self.path = host, int(port), path
        self.timeout = timeout
        self.sock = None
        self.alive = False
        self._wlock = threading.Lock()
        self._buf = b""

    # ------------------------------------------------------------------ connessione
    def connect(self):
        s = socket.create_connection((self.host, self.port), timeout=self.timeout)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {self.path} HTTP/1.1\r\nHost: {self.host}:{self.port}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        s.sendall(req.encode())
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = s.recv(4096)
            if not chunk:
                raise WsError("connessione chiusa durante l'handshake")
            data += chunk
            if len(data) > 65536:
                raise WsError("risposta handshake troppo lunga")
        head, _, rest = data.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise WsError("handshake rifiutato: " + lines[0])
        hdr = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:])}
        exp = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        if hdr.get("sec-websocket-accept") != exp:
            raise WsError("handshake: chiave di risposta errata")
        self._buf = rest
        s.settimeout(None)
        self.sock = s
        self.alive = True

    def close(self):
        self.alive = False
        try:
            if self.sock:
                try:
                    self._send_frame(0x8, b"")
                except Exception:
                    pass
                self.sock.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ invio
    def _send_frame(self, opcode, payload):
        mask = os.urandom(4)
        n = len(payload)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload)) if n < 512 else _xor(payload, mask)
        with self._wlock:
            self.sock.sendall(head + mask + masked)

    def send_text(self, text):
        self._send_frame(0x1, text.encode("utf-8"))

    # ------------------------------------------------------------------ ricezione
    def _read(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WsError("connessione chiusa")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def recv(self):
        """Restituisce (opcode, payload) di un messaggio completo (testo=1, binario=2)."""
        msg, mop = b"", None
        while True:
            b0, b1 = self._read(2)
            fin, op = b0 & 0x80, b0 & 0x0F
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else None
            data = self._read(n) if n else b""
            if mask:
                data = _xor(data, mask)
            if op == 0x8:
                self.alive = False
                raise WsError("chiusura richiesta dal server")
            if op == 0x9:
                self._send_frame(0xA, data)
                continue
            if op == 0xA:
                continue
            if op in (0x1, 0x2):
                mop, msg = op, data
            else:                      # 0x0 continuazione
                msg += data
            if fin:
                return mop, msg


def _xor(data, mask):
    import numpy as np
    a = np.frombuffer(data, np.uint8)
    m = np.frombuffer((mask * (len(a) // 4 + 1))[:len(a)], np.uint8)
    return (a ^ m).tobytes()
