"""Catálogo (vitrine), estoque, CRUD de produtos e avaliações."""

import unicodedata
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from ..database import SessionDep
from ..dependencies import Admin, ClienteLogado, OptionalUser
from ..models import (
    Avaliacao,
    CarrinhoProdutoLink,
    Cliente,
    Loja,
    Produto,
    Reserva,
    ReservaProdutoLink,
    Vendedor,
)
from ..schemas import AvaliacaoCreate
from ..services.reservas import recalcular_valor
from ..services import imagens_produto as fotos
from ..services.miniaturas import miniatura
from ..templating import templates

router = APIRouter()

PRODUCT_NOT_FOUND = "Produto não encontrado"
NOT_FOUND = {404: {"description": PRODUCT_NOT_FOUND}}


# campos que só o vendedor pode ver
CAMPOS_PRIVADOS = {"preco_custo"}


def _visao_produto(produto: Produto, user) -> dict:
    """Produto como a API devolve: sem o preço de custo para quem não é vendedor."""
    if isinstance(user, Vendedor):
        return produto.model_dump()
    return produto.model_dump(exclude=CAMPOS_PRIVADOS)


def _produto_ou_404(session: Session, produto_id: int) -> Produto:
    produto = session.get(Produto, produto_id)
    if produto is None:
        raise HTTPException(404, PRODUCT_NOT_FOUND)
    return produto


# ---------------------------------------------------------------------
# Páginas
# ---------------------------------------------------------------------


# vitrine da loja (acessível sem login)
@router.get("/homeCliente")
def home_cliente(request: Request, user: OptionalUser, session: SessionDep):
    produtos = session.exec(select(Produto)).all()
    loja = session.exec(select(Loja)).first()

    # um botão de filtro por tag, sem repetir "presente" e "Presente"
    tags: dict[str, str] = {}
    for produto in produtos:
        for tag in (produto.tag or "").split(","):
            tag = tag.strip()
            if tag:
                tags.setdefault(tag.lower(), tag[:1].upper() + tag[1:])

    return templates.TemplateResponse(
        request=request,
        name="frontpage.html",
        context={
            "usuario": user,
            # só clientes têm carrinho no servidor; vendedores usam o local
            "usuario_cliente": isinstance(user, Cliente),
            "produtos": produtos,
            # [(valor do filtro, rótulo com a primeira letra maiúscula)]
            "tags": sorted(tags.items()),
            "loja": loja,
        },
    )


POR_PAGINA_ESTOQUE = 30


def _sem_acentos(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in decomposto if not unicodedata.combining(c)).lower()


def _pagina_estoque(
    session: Session, busca: str, inicio: int
) -> tuple[list[Produto], int]:
    """Uma página do Estoque, buscando em todos os produtos.

    A busca (nome, categoria ou tag) ignora maiúsculas e acentos, por isso
    filtra em Python: o lower() do SQLite não trata "É" nem "ç".
    """
    produtos = session.exec(select(Produto).order_by(col(Produto.id))).all()
    termos = _sem_acentos(busca).split()
    if termos:
        produtos = [
            p
            for p in produtos
            if all(t in _sem_acentos(f"{p.nome} {p.categoria} {p.tag}") for t in termos)
        ]
    return list(produtos[inicio : inicio + POR_PAGINA_ESTOQUE]), len(produtos)


@router.get("/stock")
def stock(request: Request, admin: Admin, session: SessionDep):
    produtos, total = _pagina_estoque(session, "", 0)
    return templates.TemplateResponse(
        request=request,
        name="stock.html",
        context={"produtos": produtos, "total": total, "busca": ""},
    )


# linhas do Estoque em HTML: busca e botão "Carregar mais"
@router.get("/stock/linhas")
def stock_linhas(
    admin: Admin,
    session: SessionDep,
    busca: str = "",
    inicio: Annotated[int, Query(ge=0)] = 0,
):
    produtos, total = _pagina_estoque(session, busca, inicio)
    html = templates.get_template("_stock_linhas.html").render(produtos=produtos)
    return {"html": html, "quantidade": len(produtos), "total": total}


@router.get("/product/{produto_id}", responses=NOT_FOUND)
def product(request: Request, produto_id: int, user: OptionalUser, session: SessionDep):
    produto = _produto_ou_404(session, produto_id)
    avaliacoes = session.exec(
        select(Avaliacao).where(Avaliacao.produto_id == produto_id)
    ).all()
    galeria = fotos.visao(fotos.listar(session, produto_id))

    return templates.TemplateResponse(
        request=request,
        name="product.html",
        context={
            "produto": produto,
            "fotos": galeria,
            "avaliacoes": avaliacoes,
            "mostrar_custo": isinstance(user, Vendedor),
        },
    )


# ---------------------------------------------------------------------
# API de produtos
# ---------------------------------------------------------------------


def _validar_custo(preco_custo: float | None) -> None:
    if preco_custo is not None and preco_custo < 0:
        raise HTTPException(400, "O preço de custo não pode ser negativo.")


@router.post("/produtos")
def criar_produto(produto: Produto, admin: Admin, session: SessionDep):
    _validar_custo(produto.preco_custo)
    produto.id = None
    produto.imagem = None  # fotos entram por /produtos/{id}/imagens
    session.add(produto)
    session.commit()
    session.refresh(produto)
    return produto


@router.get("/produtos")
def listar_produtos(user: OptionalUser, session: SessionDep):
    return [_visao_produto(p, user) for p in session.exec(select(Produto)).all()]


@router.get("/produtos/{produto_id}", responses=NOT_FOUND)
def buscar_produto(produto_id: int, user: OptionalUser, session: SessionDep):
    produto = _produto_ou_404(session, produto_id)
    galeria = fotos.visao(fotos.listar(session, produto_id))
    return {
        **_visao_produto(produto, user),
        "imagens": [f["url"] for f in galeria],
        "imagens_miniaturas": [f["miniatura"] for f in galeria],
        "imagem_miniatura": miniatura(produto.imagem),
    }


@router.put("/produtos/{produto_id}", responses=NOT_FOUND)
def atualizar_produto(
    produto_id: int, dados: Produto, admin: Admin, session: SessionDep
):
    produto = _produto_ou_404(session, produto_id)
    novos = dados.model_dump(exclude_unset=True, exclude={"id", "imagem"})
    _validar_custo(novos.get("preco_custo"))
    produto.sqlmodel_update(novos)

    session.add(produto)
    session.commit()
    session.refresh(produto)
    return produto


# ---- fotos (várias por produto; a primeira é a principal) ----

FOTO_NOT_FOUND = {404: {"description": "Produto ou foto não encontrado"}}


@router.get("/produtos/{produto_id}/imagens", responses=NOT_FOUND)
def listar_imagens(produto_id: int, session: SessionDep):
    _produto_ou_404(session, produto_id)
    return fotos.visao(fotos.listar(session, produto_id))


@router.post(
    "/produtos/{produto_id}/imagens",
    responses={**NOT_FOUND, 400: {"description": "Formato inválido ou fotos demais"}},
)
def enviar_imagens(
    produto_id: int,
    admin: Admin,
    session: SessionDep,
    imagens: list[UploadFile] = File(...),
):
    produto = _produto_ou_404(session, produto_id)
    fotos.adicionar(session, produto, imagens)
    session.commit()
    return fotos.visao(fotos.listar(session, produto_id))


# compatibilidade: envia uma foto só (acrescentada às que já existem)
@router.post("/produtos/{produto_id}/imagem", responses=NOT_FOUND)
def enviar_imagem(
    produto_id: int,
    admin: Admin,
    session: SessionDep,
    imagem: UploadFile = File(...),
):
    fotos.adicionar(session, _produto_ou_404(session, produto_id), [imagem])
    session.commit()
    return {"ok": True}


@router.put(
    "/produtos/{produto_id}/imagens/{imagem_id}/principal", responses=FOTO_NOT_FOUND
)
def tornar_principal(
    produto_id: int, imagem_id: int, admin: Admin, session: SessionDep
):
    fotos.tornar_principal(session, _produto_ou_404(session, produto_id), imagem_id)
    session.commit()
    return fotos.visao(fotos.listar(session, produto_id))


@router.delete("/produtos/{produto_id}/imagens/{imagem_id}", responses=FOTO_NOT_FOUND)
def remover_imagem(produto_id: int, imagem_id: int, admin: Admin, session: SessionDep):
    caminho = fotos.remover(session, _produto_ou_404(session, produto_id), imagem_id)
    session.commit()
    # o arquivo só sai do disco depois que o banco confirmou a remoção
    fotos.apagar_arquivos([caminho])
    return fotos.visao(fotos.listar(session, produto_id))


@router.delete("/produtos/{produto_id}", responses=NOT_FOUND)
def deletar_produto(produto_id: int, admin: Admin, session: SessionDep):
    produto = _produto_ou_404(session, produto_id)

    # reservas pendentes com o produto perdem o item e precisam ter o
    # valor recalculado (as já concluídas mantêm o valor da venda)
    pendentes = session.exec(
        select(Reserva)
        .join(ReservaProdutoLink, ReservaProdutoLink.reserva_id == Reserva.id)
        .where(ReservaProdutoLink.produto_id == produto_id)
        .where(col(Reserva.concluida).is_(False))
    ).all()

    # o produto também sai dos carrinhos, senão o checkout falharia
    for link in session.exec(
        select(CarrinhoProdutoLink).where(CarrinhoProdutoLink.produto_id == produto_id)
    ).all():
        session.delete(link)

    caminhos = [f.caminho for f in fotos.listar(session, produto_id)]

    session.delete(produto)  # as fotos saem junto (cascade)
    session.flush()

    for reserva in pendentes:
        recalcular_valor(session, reserva)

    session.commit()
    fotos.apagar_arquivos(caminhos)
    return {"message": "Produto removido"}


# ---------------------------------------------------------------------
# Avaliações
# ---------------------------------------------------------------------


@router.get("/produtos/{produto_id}/avaliacoes")
def listar_avaliacoes(produto_id: int, session: SessionDep):
    avaliacoes = session.exec(
        select(Avaliacao)
        .where(Avaliacao.produto_id == produto_id)
        .options(selectinload(Avaliacao.cliente))
        .order_by(col(Avaliacao.id).desc())
    ).all()

    return [
        {
            "id": a.id,
            "nota": a.nota,
            "texto": a.texto,
            "dia": a.dia,
            "mes": a.mes,
            "ano": a.ano,
            "horario": a.horario,
            "cliente": a.cliente.nome if a.cliente else "Cliente",
        }
        for a in avaliacoes
    ]


@router.post(
    "/produtos/{produto_id}/avaliacoes",
    responses={**NOT_FOUND, 400: {"description": "A nota deve estar entre 0 e 5."}},
)
def criar_avaliacao(
    produto_id: int, dados: AvaliacaoCreate, user: ClienteLogado, session: SessionDep
):
    _produto_ou_404(session, produto_id)

    if not 0 <= dados.nota <= 5:
        raise HTTPException(status_code=400, detail="A nota deve estar entre 0 e 5.")

    agora = datetime.now()
    avaliacao = Avaliacao(
        cliente_id=user.id,
        produto_id=produto_id,
        nota=dados.nota,
        texto=dados.texto,
        dia=agora.day,
        mes=agora.month,
        ano=agora.year,
        horario=agora.hour * 100 + agora.minute,
    )

    session.add(avaliacao)
    session.commit()
    session.refresh(avaliacao)
    return avaliacao
