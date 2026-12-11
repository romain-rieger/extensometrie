"""Icône de l'application : exe (icone.ico, compilation) et fenêtre / barre des
tâches (icone.png, chargée par l'interface)."""
import os
import struct

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


def tailles_ico(chemin):
    with open(chemin, "rb") as f:
        _, typ, n = struct.unpack("<HHH", f.read(6))
        assert typ == 1                        # fichier .ico
        return sorted((e[0] or 256) for e in (struct.unpack("<BBBBHHII", f.read(16))
                                              for _ in range(n)))


def test_icone_ico_multi_resolution():
    assert {16, 32, 48, 256} <= set(tailles_ico(os.path.join(SRC, "icone.ico")))


def test_icone_png_presente():
    with open(os.path.join(SRC, "icone.png"), "rb") as f:
        assert f.read(8) == b"\x89PNG\r\n\x1a\n"


def test_chemin_ressource():
    import ressources
    assert os.path.isfile(ressources.chemin("icone.png"))


def test_compilation_embarque_l_icone():
    bat = open(os.path.join(SRC, "..", "build_windows.bat"), encoding="ascii").read()
    assert '--icon "%BASE%src\\icone.ico"' in bat
    assert '--add-data "%BASE%src\\icone.png:."' in bat
