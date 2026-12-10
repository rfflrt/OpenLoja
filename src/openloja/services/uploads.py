"""Gravação das imagens enviadas pelo vendedor."""

import os
import shutil

from fastapi import HTTPException, UploadFile

from ..config import settings
from .miniaturas import apagar_miniatura

EXTENSOES_PERMITIDAS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif"}


def validar_imagem(arquivo: UploadFile) -> str:
    """Nome do arquivo enviado; 400 se não for uma extensão de imagem aceita."""
    nome = os.path.basename(arquivo.filename or "")
    extensao = os.path.splitext(nome)[1].lower()

    if not nome or extensao not in EXTENSOES_PERMITIDAS:
        raise HTTPException(
            400,
            "Formato de imagem não suportado. Use: "
            + ", ".join(sorted(EXTENSOES_PERMITIDAS)),
        )
    return nome


def salvar_imagem(arquivo: UploadFile, prefixo: str) -> str:
    """Salva o arquivo em UPLOAD_DIR e devolve o caminho relativo a /static."""
    nome = validar_imagem(arquivo)

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    nome_final = f"{prefixo}_{nome}"

    with open(settings.upload_dir / nome_final, "wb") as destino:
        shutil.copyfileobj(arquivo.file, destino)

    return f"images/{nome_final}"


def apagar_imagem(caminho: str | None) -> None:
    """Apaga do disco uma imagem salva por salvar_imagem ("images/<arquivo>")."""
    if not caminho or not caminho.startswith("images/"):
        return
    # só o nome do arquivo: um caminho adulterado não sai de UPLOAD_DIR
    (settings.upload_dir / os.path.basename(caminho)).unlink(missing_ok=True)
    apagar_miniatura(caminho)
