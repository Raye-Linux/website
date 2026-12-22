"""The download page: what stays visible, what is folded, and the Net Install entry."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_pages as b  # noqa: E402
import site_v1_download as dl  # noqa: E402

ENTRY = {"folder": "https://dl.rayelinux.com/iso/x/", "iso": "raye-net-test.iso",
         "size": 123456789, "date": "2027-01-02", "sha256": "a" * 64}


def test_net_install_waits_while_the_entry_is_null(tmp_path, monkeypatch):
    entry = tmp_path / "net.json"
    entry.write_text("null")
    monkeypatch.setattr(dl, "NET_INSTALL_FILE", str(entry))
    block = dl.net_install("en", b)
    assert "Coming soon" in block and "<a " not in block


def test_one_entry_turns_net_install_into_a_download(tmp_path, monkeypatch):
    entry = tmp_path / "net.json"
    entry.write_text(json.dumps(ENTRY))
    monkeypatch.setattr(dl, "NET_INSTALL_FILE", str(entry))
    for lang in ("fr", "en"):
        block = dl.net_install(lang, b)
        assert 'href="https://dl.rayelinux.com/iso/x/raye-net-test.iso"' in block
        assert "a" * 64 in block and "sec-edition-badge" not in block
        assert "Coming soon" not in block and "Bientôt" not in block


def test_checksum_and_key_are_folded_but_size_and_button_are_not():
    for lang in ("fr", "en"):
        with open(os.path.join(b.ROOT, "telecharger" if lang == "fr" else "en/download",
                               "index.html"), encoding="utf-8") as f:
            page = f.read()
        before, folded = page.split('<details class="dl-verify">')[:2]
        folded = folded.split("</details>")[0]
        assert "data-accept" in before and ("GB" in before or "Go" in before)
        assert b.FINGERPRINT not in before and b.release_info()["sha256"] not in before
        for part in (b.FINGERPRINT, b.release_info()["sha256"], "SHA256SUMS.asc", "raye-archive.asc"):
            assert part in folded
