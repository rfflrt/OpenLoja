"""Versões leves das fotos dos produtos.

Foto de celular tem ~4000px; exibida num card de ~280px, faz o navegador
decodificar e reduzir dezenas de megapixels a cada redesenho (hover,
filtros). No envio, a foto é limitada a LADO_MAXIMO e ganha uma miniatura
WebP de LADO_MINIATURA para listas, cards e carrinho.
"""

import logging
import os
import threading
from collections.abc import Iterable
from pathlib import Path

from PIL import Image, ImageOps

from ..config import settings

LADO_MAXIMO = 1600  # foto grande da galeria
LADO_MINIATURA = 600  # cards (~280px) em telas de alta densidade
PASTA = "miniaturas"

log = logging.getLogger(__name__)


def _no_disco(caminho: str) -> Path:
    return settings.upload_dir / os.path.basename(caminho)


def _nome_miniatura(caminho: str) -> str:
    return os.path.splitext(os.path.basename(caminho))[0] + ".webp"


def _miniatura_no_disco(caminho: str) -> Path:
    return settings.upload_dir / PASTA / _nome_miniatura(caminho)


def miniatura(caminho: str | None) -> str | None:
    """Caminho (relativo a /static) da miniatura; o original se não houver."""
    if not caminho or not caminho.startswith("images/"):
        return caminho
    if _miniatura_no_disco(caminho).exists():
        return f"images/{PASTA}/{_nome_miniatura(caminho)}"
    return caminho


def apagar_miniatura(caminho: str | None) -> None:
    if caminho and caminho.startswith("images/"):
        _miniatura_no_disco(caminho).unlink(missing_ok=True)


def _salvar_atomico(imagem: Image.Image, destino: Path, formato: str, **opcoes):
    """Grava num temporário e troca: quem abrir a foto nunca a vê pela metade."""
    temporario = destino.with_name(f".{destino.name}.tmp")
    try:
        imagem.save(temporario, format=formato, **opcoes)
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)


def precisa_reduzir(caminho: str) -> bool:
    """Se a foto é maior que LADO_MAXIMO (False se não der para ler)."""
    try:
        with Image.open(_no_disco(caminho)) as imagem:
            if getattr(imagem, "is_animated", False):
                return False
            return max(imagem.size) > LADO_MAXIMO
    except Exception:
        return False


def otimizar(caminho: str, reduzir_original: bool = True) -> None:
    """Gera a miniatura e (no envio) limita o tamanho do original.

    Qualquer falha (formato que o Pillow não lê, arquivo corrompido) só
    deixa a foto sem miniatura: o site continua usando o original.
    """
    arquivo = _no_disco(caminho)
    try:
        with Image.open(arquivo) as original:
            if getattr(original, "is_animated", False):
                return  # GIF animado fica como veio
            formato = original.format
            # fotos de celular vêm "deitadas" com a rotação só no EXIF
            imagem = ImageOps.exif_transpose(original)

        if reduzir_original and max(imagem.size) > LADO_MAXIMO:
            grande = imagem.copy()
            grande.thumbnail((LADO_MAXIMO, LADO_MAXIMO), Image.Resampling.LANCZOS)
            opcoes = {}
            if formato == "JPEG":
                grande = grande.convert("RGB")
                opcoes = {"quality": 85, "optimize": True, "progressive": True}
            _salvar_atomico(grande, arquivo, formato, **opcoes)

        mini = imagem.copy()
        mini.thumbnail((LADO_MINIATURA, LADO_MINIATURA), Image.Resampling.LANCZOS)
        transparente = mini.mode in ("RGBA", "LA") or "transparency" in mini.info
        mini = mini.convert("RGBA" if transparente else "RGB")
        destino = _miniatura_no_disco(caminho)
        destino.parent.mkdir(parents=True, exist_ok=True)
        _salvar_atomico(mini, destino, "WEBP", quality=80, method=4)
    except Exception:
        log.warning("Não foi possível otimizar a foto %s", caminho, exc_info=True)


def gerar_faltando(caminhos: Iterable[str]) -> threading.Thread:
    """Miniaturas das fotos enviadas antes delas existirem (em segundo plano).

    O original não é alterado; só ganha a miniatura que faltava.
    """
    pendentes = [
        c
        for c in caminhos
        if c and c.startswith("images/") and not _miniatura_no_disco(c).exists()
    ]

    def trabalhar():
        for caminho in pendentes:
            if _no_disco(caminho).exists():
                otimizar(caminho, reduzir_original=False)

    tarefa = threading.Thread(target=trabalhar, name="miniaturas", daemon=True)
    tarefa.start()
    return tarefa
