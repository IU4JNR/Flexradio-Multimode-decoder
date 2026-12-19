"""Controllo release GitHub e aggiornamento (rete simulata)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from flexcw import updater as U


def rel(tag, exe=True, draft=False):
    a = [{"browser_download_url": U.ALLOWED_PREFIX + f"{tag}/Flex.MM.Dec.v.1.10.beta.exe"}] if exe else []
    return {"tag_name": tag, "draft": draft, "html_url": U.RELEASES_PAGE + "/tag/" + tag, "assets": a, "body": "note"}


def test_versions():
    assert U.parse_version("1.10 beta") == (1, 10, 0) and U.parse_version("v1.09-beta") == (1, 9, 0)
    assert U.is_newer("v1.10-beta", "1.09 beta") and not U.is_newer("v1.09-beta", "1.09 beta")
    assert not U.is_newer("v1.9-beta", "1.10 beta")          # 1.9 < 1.10 (confronto numerico, non testuale)
    assert not U.is_newer("boh", "1.09 beta")


def test_check():
    i = U.check_latest("1.09 beta", lambda url: rel("v1.10-beta"))
    assert i and i["version"] == "1.10" and i["url"].endswith(".exe"), i
    assert U.check_latest("1.10 beta", lambda url: rel("v1.10-beta")) is None
    assert U.check_latest("1.09 beta", lambda url: rel("v1.10-beta", draft=True)) is None
    assert U.check_latest("1.09 beta", lambda url: rel("v1.10-beta", exe=False))["url"] == ""
    bad = rel("v1.10-beta"); bad["assets"][0]["browser_download_url"] = "https://evil.example/x.exe"
    assert U.check_latest("1.09 beta", lambda url: bad)["url"] == ""      # solo asset di questo repository


def test_download_refuses_foreign_url():
    try:
        U.download("https://evil.example/setup.exe")
    except ValueError:
        return
    raise AssertionError("download esterno accettato")


def test_args():
    a = U.installer_args("C:/x/setup.exe")
    assert "/UPDATE" in a and "/SILENT" in a


if __name__ == "__main__":
    for t in (test_versions, test_check, test_download_refuses_foreign_url, test_args):
        t(); print("ok ", t.__name__)
    print("OK")
