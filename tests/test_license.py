"""Registrazione: codice hardware, codici firmati, prova di 30 minuti, generatore."""
import os, subprocess, sys, tempfile
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["APPDATA"]
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from flexcw import ed25519, license as L


def test_ed25519_rfc8032_vector():
    sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    assert ed25519.public_key(sk).hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    sig = ed25519.sign(sk, b"")
    assert sig.hex().startswith("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155")
    assert ed25519.verify(ed25519.public_key(sk), b"", sig)


def test_hardware_id_stable_and_formatted():
    a = L.hardware_id()
    assert L.HW_RE.fullmatch(a) and a == L.hardware_id()


def test_codes():
    sk = os.urandom(32); pub = ed25519.public_key(sk).hex()
    hw = L.hardware_id()
    c = L.make_code(sk, hw)
    assert L.verify_code(c, pub_hex=pub)
    assert L.verify_code("  " + c.lower().replace("-", " ") + "\n", pub_hex=pub)
    assert not L.verify_code(c, hw="0000-0000-0000-0000", pub_hex=pub)          # altro hardware
    assert not L.verify_code(c[:-8], pub_hex=pub) and not L.verify_code("", pub_hex=pub)
    other = ed25519.public_key(os.urandom(32)).hex()
    assert not L.verify_code(c, pub_hex=other)                                   # firmato con un'altra chiave
    t = list(c); t[7] = "A" if t[7] != "A" else "B"
    assert not L.verify_code("".join(t), pub_hex=pub)
    assert not L.verify_code(c, pub_hex="00" * 32)


def test_state_and_trial_phases():
    sk = os.urandom(32); pub = ed25519.public_key(sk).hex()
    st = L.LicenseState(pub_hex=pub)
    assert not st.licensed and st.needs_code and st.phase() == "ok"
    st.t0 -= L.BANNER_AT + 1
    assert st.phase() == "banner" and 0 < st.remaining() <= 600
    st.t0 -= 700
    assert st.phase() == "expired" and st.remaining() == 0
    assert not st.activate("ABCDE-" * 20)
    assert st.activate(L.make_code(sk, L.hardware_id())) and st.phase() == "ok" and st.licensed
    assert L.LicenseState(pub_hex=pub).licensed                                  # il codice e' salvato e riletto
    assert L.TRIAL_SECONDS == 1800 and L.BANNER_AT == 1200


def test_beta_needs_no_code():
    old = L.__version__
    try:
        L.__version__ = "1.11 beta"
        os.remove(L.key_path()) if os.path.exists(L.key_path()) else None
        assert L.LicenseState().licensed
    finally:
        L.__version__ = old


def test_mailto_and_texts():
    u = L.mailto_url("en", "IU4JNR", "Mario")
    assert u.startswith("mailto:iu4jnr@gmail.com?") and L.hardware_id() in u.replace("%0A", " ").replace("%3A%20", ": ") or L.hardware_id() in u
    for lg in ("it", "en"):
        t = L.texts(lg)
        assert "30" in t["disclaimer"] and "{m}" in t["banner"]
    assert "hardware" in L.texts("en")["disclaimer"].lower() and "HARDWARE" in L.texts("it")["disclaimer"]


def test_generator_cli():
    d = tempfile.mkdtemp()
    gen = os.path.join(ROOT, "tools", "license_generator.py")
    pubfile = os.path.join(ROOT, "flexcw", "license_pub.py")
    before = open(pubfile).read()
    try:
        key = os.path.join(d, "k.key")
        subprocess.run([sys.executable, gen, "genkey", "--out", key], check=True, cwd=d, capture_output=True)
        pub = ed25519.public_key(bytes.fromhex(open(key).read().strip())).hex()
        assert pub in open(pubfile).read()
        r = subprocess.run([sys.executable, gen, "issue", "--key", key, "--request", f"Codice hardware: {L.hardware_id()}\nNominativo: IU4JNR\n"],
                           check=True, cwd=d, capture_output=True, text=True)
        assert L.verify_code(r.stdout, pub_hex=pub)
        assert "IU4JNR" in open(os.path.join(d, "licenses.csv")).read()
        again = subprocess.run([sys.executable, gen, "genkey", "--out", key], cwd=d, capture_output=True)
        assert again.returncode != 0                       # non sovrascrive una chiave esistente
    finally:
        open(pubfile, "w").write(before)


if __name__ == "__main__":
    for t in (test_ed25519_rfc8032_vector, test_hardware_id_stable_and_formatted, test_codes, test_state_and_trial_phases,
              test_beta_needs_no_code, test_mailto_and_texts, test_generator_cli):
        t(); print("ok ", t.__name__)
    print("OK")
