"""Loads app/locales/<code>.yaml. One file holds everything that differs for a language; see README.md."""
from pathlib import Path

import yaml

BASE = "en"      # English: the gloss in reports, and what an unknown language falls back to
DEFAULT = "hi"   # assumed before a call says which language it is


class _Loader(yaml.SafeLoader):
    """YAML 1.1 reads yes/no/on/off as booleans. Here they are words patients say, so only true/false are."""


_Loader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in rules if tag != "tag:yaml.org,2002:bool"]
    for first, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_Loader.add_implicit_resolver("tag:yaml.org,2002:bool", __import__("re").compile(r"^(?:true|false)$"), list("tf"))


def load(folder: Path) -> dict[str, dict]:
    docs = [yaml.load(p.read_text(encoding="utf-8"), Loader=_Loader) for p in sorted(folder.glob("*.yaml"))]
    return {d["code"]: d for d in sorted(docs, key=lambda d: (d.get("order", 99), d["code"]))}


ALL = load(Path(__file__).parent)


def get(lang: str) -> dict:
    return ALL.get(lang) or ALL[BASE]


def table(*path: str) -> dict:
    """{code: value} of one entry across the languages that have it."""
    out = {}
    for code, doc in ALL.items():
        node = doc
        for key in path:
            node = (node or {}).get(key)
        if node is not None:
            out[code] = node
    return out


def words(*path: str) -> list[str]:
    """One word list from every language together: patients mix languages in a sentence."""
    return list(dict.fromkeys(w for found in table("vocab", *path).values() for w in found))


def groups(path: str, names: tuple[str, ...]) -> dict[str, list[str]]:
    """{name: merged words}, in the order the code checks them."""
    return {name: words(path, name) for name in names}


def mapping(*path: str) -> dict:
    return {k: v for found in table("vocab", *path).values() for k, v in found.items()}


def public() -> list[dict]:
    """What the web app needs to know about each language."""
    return [{
        "code": code, "name": d["name"], "native": d["native"], "bcp47": d["bcp47"],
        "voice_fallback": d.get("voice_fallback"), "showcase": d.get("showcase") or {},
        "assistant": (d.get("assistant") or {}).get("ui"),
    } for code, d in ALL.items()]
