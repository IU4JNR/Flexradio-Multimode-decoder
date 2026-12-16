"""Parser minimale VITA-49 (formato usato da FlexRadio)."""
import struct


def parse(data):
    """Ritorna (ptype, stream_id, class_code, count, payload) oppure None."""
    if len(data) < 8:
        return None
    w0 = struct.unpack_from(">I", data, 0)[0]
    ptype = w0 >> 28
    c = (w0 >> 27) & 1
    t = (w0 >> 26) & 1
    tsi = (w0 >> 22) & 3
    tsf = (w0 >> 20) & 3
    count = (w0 >> 16) & 0xF
    size = w0 & 0xFFFF
    off = 4
    sid = None
    if ptype in (1, 3, 4, 5):
        sid = struct.unpack_from(">I", data, off)[0]
        off += 4
    cc = None
    if c:
        cc = struct.unpack_from(">I", data, off + 4)[0] & 0xFFFF
        off += 8
    if tsi:
        off += 4
    if tsf:
        off += 8
    end = min(len(data), size * 4) if size else len(data)
    if t:
        end -= 4
    if end <= off:
        return None
    return ptype, sid, cc, count, memoryview(data)[off:end]
