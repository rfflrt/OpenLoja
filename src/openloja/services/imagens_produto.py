"""Fotos dos produtos: várias por produto, a primeira é a principal."""

import os
import secrets
import shutil
from collections.abc import Sequence

from fastapi import HTTPException, UploadFile
from sqlmodel import Session, col, select

from ..models import Produto, ProdutoImagem
from ..config import settings
from .miniaturas import PASTA, miniatura, otimizar
from .uploads import apagar_imagem, salvar_imagem, validar_imagem

MAX_FOTOS = 10


def listar(session: Session, produto_id: int) -> Sequence[ProdutoImagem]:
    return session.exec(
        select(ProdutoImagem)
        .where(ProdutoImagem.produto_id == produto_id)
        .order_by(col(ProdutoImagem.ordem), col(ProdutoImagem.id))
    ).all()


def _renumerar(session: Session, produto: Produto, fotos: list[ProdutoImagem]):
    """Grava a ordem da lista (0, 1, 2...) e a foto principal do produto."""
    for ordem, foto in enumerate(fotos):
        foto.ordem = ordem
        session.add(foto)
    produto.imagem = fotos[0].caminho if fotos else None
    session.add(produto)


def adicionar(
    session: Session, produto: Produto, arquivos: list[UploadFile]
) -> list[ProdutoImagem]:
    """Acrescenta fotos no fim da lista (a primeira do produto vira a principal)."""
    fotos = list(listar(session, produto.id))
    if len(fotos) + len(arquivos) > MAX_FOTOS:
        raise HTTPException(
            400,
            f"Cada produto pode ter até {MAX_FOTOS} fotos "
            f"(este já tem {len(fotos)}).",
        )

    # confere todos antes de salvar qualquer um
    for arquivo in arquivos:
        validar_imagem(arquivo)

    novas = []
    for arquivo in arquivos:
        # sufixo aleatório: fotos com o mesmo nome (ex.: "image.jpg" do
        # celular) não se sobrescrevem
        prefixo = f"produto{produto.id}_{secrets.token_hex(4)}"
        caminho = salvar_imagem(arquivo, prefixo)
        otimizar(caminho)
        foto = ProdutoImagem(produto_id=produto.id, caminho=caminho)
        session.add(foto)
        novas.append(foto)

    _renumerar(session, produto, fotos + novas)
    return novas


def _foto_ou_404(session: Session, produto: Produto, imagem_id: int):
    foto = session.get(ProdutoImagem, imagem_id)
    if foto is None or foto.produto_id != produto.id:
        raise HTTPException(404, "Foto não encontrada")
    return foto


def remover(session: Session, produto: Produto, imagem_id: int) -> str:
    """Tira a foto do produto; devolve o caminho para apagar após o commit."""
    foto = _foto_ou_404(session, produto, imagem_id)
    restantes = [f for f in listar(session, produto.id) if f.id != foto.id]
    session.delete(foto)
    _renumerar(session, produto, restantes)
    return foto.caminho


def tornar_principal(session: Session, produto: Produto, imagem_id: int) -> None:
    foto = _foto_ou_404(session, produto, imagem_id)
    outras = [f for f in listar(session, produto.id) if f.id != foto.id]
    _renumerar(session, produto, [foto, *outras])


def copiar(session: Session, origem: Produto, destino: Produto) -> list[str]:
    """Copia as fotos de `origem` para `destino`, cada uma num arquivo próprio.

    Arquivos separados: apagar a foto de um produto não pode tirar a do
    outro. Devolve os caminhos criados (para apagar se o commit falhar).
    """
    copias = []
    novas = []
    for foto in listar(session, origem.id):
        caminho = foto.caminho
        if caminho.startswith("images/"):
            nome = os.path.basename(caminho)
            original = settings.upload_dir / nome
            if not original.exists():
                continue
            extensao = os.path.splitext(nome)[1]
            novo_nome = f"produto{destino.id}_{secrets.token_hex(4)}{extensao}"
            shutil.copyfile(original, settings.upload_dir / novo_nome)
            caminho = f"images/{novo_nome}"
            copias.append(caminho)
            mini = settings.upload_dir / PASTA / (os.path.splitext(nome)[0] + ".webp")
            if mini.exists():
                shutil.copyfile(
                    mini,
                    settings.upload_dir
                    / PASTA
                    / (os.path.splitext(novo_nome)[0] + ".webp"),
                )
        nova = ProdutoImagem(produto_id=destino.id, caminho=caminho)
        session.add(nova)
        novas.append(nova)
    _renumerar(session, destino, novas)
    return copias


def apagar_arquivos(caminhos: list[str]) -> None:
    for caminho in caminhos:
        apagar_imagem(caminho)


def visao(fotos: Sequence[ProdutoImagem]) -> list[dict]:
    return [
        {
            "id": f.id,
            "url": f"/static/{f.caminho}",
            "miniatura": f"/static/{miniatura(f.caminho)}",
            "principal": i == 0,
        }
        for i, f in enumerate(fotos)
    ]
