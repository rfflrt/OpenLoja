"""Busca de texto que ignora maiúsculas e acentos.

Filtra em Python: o lower() do SQLite não trata "É" nem "ç".
"""

import unicodedata


def sem_acentos(texto: str | None) -> str:
    """'Café Ç' -> 'cafe c'."""
    decomposto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in decomposto if not unicodedata.combining(c)).lower()


def bate(busca: str, texto: str) -> bool:
    """Todas as palavras da busca aparecem no texto (vazia = sempre)."""
    alvo = sem_acentos(texto)
    return all(termo in alvo for termo in sem_acentos(busca).split())
