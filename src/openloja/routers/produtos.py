"""Catálogo (vitrine), estoque, CRUD de produtos e avaliações."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func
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
    ProdutoAtributo,
    Reserva,
    ReservaProdutoLink,
    Vendedor,
)
from ..schemas import AtributoValor, AvaliacaoCreate
from ..services import atributos as svc_atributos
from ..services.busca import sem_acentos as _sem_acentos
from ..services.reservas import recalcular_valor
from ..services import estatisticas
from ..services import imagens_produto as fotos
from ..services.miniaturas import miniatura
from ..templating import ESTOQUE_BAIXO, templates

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
    produtos, total = _pagina_vitrine(session, "", [], 0)
    loja = session.exec(select(Loja)).first()
    categorias = _categorias_vitrine(session)

    # Filtros agrupados por atributo. Cada valor vira uma chave
    # "id do atributo:valor em minúsculas", também listada em cada card.
    # Cada valor leva as categorias em que aparece, para a lista mostrar só
    # os da categoria escolhida.
    categorias_do_valor = _categorias_dos_valores(session)
    filtros = [
        {
            "id": a["id"],
            "nome": a["nome"],
            # rótulo com a primeira letra maiúscula, como o vendedor digitou o resto
            "valores": [
                (
                    _chave_filtro(a["id"], v),
                    v[:1].upper() + v[1:],
                    sorted(categorias_do_valor.get(_chave_filtro(a["id"], v), ())),
                )
                for v in a["valores"]
            ],
        }
        for a in svc_atributos.listar(session)
    ]

    return templates.TemplateResponse(
        request=request,
        name="frontpage.html",
        context={
            "usuario": user,
            # só clientes têm carrinho no servidor; vendedores usam o local
            "usuario_cliente": isinstance(user, Cliente),
            "produtos": produtos,
            "total": total,
            "filtros": filtros,
            # com uma categoria só, as abas não filtrariam nada
            "categorias": categorias if len(categorias) > 1 else [],
            "loja": loja,
        },
    )


def _chave_filtro(atributo_id: int, valor: str) -> str:
    return f"{atributo_id}:{svc_atributos.chave(valor)}"


def _categorias_dos_valores(session: Session) -> dict[str, set[str]]:
    """Chave de filtro -> chaves das categorias dos produtos com esse valor."""
    usos = session.exec(
        select(
            ProdutoAtributo.atributo_id, ProdutoAtributo.valor, Produto.categoria
        ).join(Produto)
    ).all()
    resultado: dict[str, set[str]] = {}
    for atributo_id, valor, categoria in usos:
        categorias = resultado.setdefault(_chave_filtro(atributo_id, valor), set())
        if svc_atributos.chave(categoria):
            categorias.add(svc_atributos.chave(categoria))
    return resultado


def _categorias_vitrine(session: Session) -> list[tuple[str, str]]:
    """As categorias dos produtos, (chave, rótulo), em ordem alfabética.

    "Roupas" e "roupas " são a mesma categoria; o rótulo é a primeira forma
    encontrada, com a primeira letra maiúscula.
    """
    categorias: dict[str, str] = {}
    for categoria in session.exec(select(Produto.categoria)).all():
        rotulo = svc_atributos.limpar(categoria)
        if rotulo:
            categorias.setdefault(
                svc_atributos.chave(rotulo), rotulo[:1].upper() + rotulo[1:]
            )
    return sorted(categorias.items(), key=lambda c: (_sem_acentos(c[1]), c[0]))


POR_PAGINA_VITRINE = 24


def _pagina_vitrine(
    session: Session, busca: str, filtros: list[str], inicio: int, categoria: str = ""
) -> tuple[list[Produto], int]:
    """Uma página da vitrine: mais vendidos primeiro e, entre eles, em ordem
    alfabética; os esgotados vão para o fim, na mesma ordem.

    A busca procura no nome, categoria, descrição e valores de atributo. Os
    filtros são chaves "id do atributo:valor": o produto precisa ter, em cada
    atributo com algum valor marcado, ao menos um dos valores marcados (Cor:
    Azul ou Vermelho; e Material: Algodão). A categoria, uma só, é a chave de
    _categorias_vitrine; vazia = todas.
    """
    produtos = session.exec(
        select(Produto).options(svc_atributos.carregar_atributos())
    ).all()
    vendidas = estatisticas.unidades_vendidas(session)
    # esgotados no fim; dentro de cada grupo, mais vendidos e depois alfabética
    produtos = sorted(
        produtos,
        key=lambda p: (
            p.quantidade_em_estoque <= 0,
            -vendidas.get(p.id, 0),
            _sem_acentos(p.nome),
            p.id,
        ),
    )

    termos = _sem_acentos(busca).split()
    grupos: dict[str, set[str]] = {}
    for filtro in filtros:
        grupos.setdefault(filtro.split(":", 1)[0], set()).add(filtro)

    categoria = svc_atributos.chave(categoria)

    def mostrar(produto: Produto) -> bool:
        if categoria and svc_atributos.chave(produto.categoria) != categoria:
            return False
        if termos:
            texto = _texto_busca(produto)
            if not all(t in texto for t in termos):
                return False
        chaves = {_chave_filtro(pa.atributo_id, pa.valor) for pa in produto.atributos}
        return all(chaves & grupo for grupo in grupos.values())

    produtos = [p for p in produtos if mostrar(p)]
    return produtos[inicio : inicio + POR_PAGINA_VITRINE], len(produtos)


# cards da vitrine em HTML: busca, filtros e carregamento ao rolar a página
@router.get("/vitrine/produtos")
def vitrine_produtos(
    session: SessionDep,
    busca: str = "",
    filtro: Annotated[list[str], Query()] = [],
    inicio: Annotated[int, Query(ge=0)] = 0,
    categoria: str = "",
):
    produtos, total = _pagina_vitrine(session, busca, filtro, inicio, categoria)
    html = templates.get_template("_vitrine_cards.html").render(produtos=produtos)
    return {"html": html, "quantidade": len(produtos), "total": total}


POR_PAGINA_ESTOQUE = 30

# situações do filtro do Estoque, as mesmas da coluna "Situação"
SITUACOES_ESTOQUE = {
    "esgotado": col(Produto.quantidade_em_estoque) <= 0,
    "baixo": col(Produto.quantidade_em_estoque).between(1, ESTOQUE_BAIXO),
    "disponivel": col(Produto.quantidade_em_estoque) > ESTOQUE_BAIXO,
}


def _situacao_valida(situacao: str) -> str:
    """Situação do filtro; vazia ou desconhecida -> "" (todas)."""
    return situacao if situacao in SITUACOES_ESTOQUE else ""


def _pagina_estoque(
    session: Session, busca: str, inicio: int, situacao: str = ""
) -> tuple[list[Produto], int]:
    """Uma página do Estoque, buscando em todos os produtos.

    A busca (nome, categoria, descrição ou valor de atributo) ignora maiúsculas e acentos, por isso
    filtra em Python: o lower() do SQLite não trata "É" nem "ç". A situação
    (esgotado, estoque baixo ou disponível) filtra no banco.
    """
    consulta = (
        select(Produto)
        .order_by(col(Produto.id).desc())  # mais novos primeiro
        .options(svc_atributos.carregar_atributos())
    )
    if situacao in SITUACOES_ESTOQUE:
        consulta = consulta.where(SITUACOES_ESTOQUE[situacao])
    produtos = session.exec(consulta).all()
    termos = _sem_acentos(busca).split()
    if termos:
        produtos = [p for p in produtos if all(t in _texto_busca(p) for t in termos)]
    return list(produtos[inicio : inicio + POR_PAGINA_ESTOQUE]), len(produtos)


def _texto_busca(produto: Produto) -> str:
    """Onde a busca procura, na vitrine e no Estoque."""
    valores = " ".join(pa.valor for pa in produto.atributos)
    return _sem_acentos(
        f"{produto.nome} {produto.categoria} {produto.descricao or ''} {valores}"
    )


@router.get("/stock")
def stock(request: Request, admin: Admin, session: SessionDep, situacao: str = ""):
    situacao = _situacao_valida(situacao)
    produtos, total = _pagina_estoque(session, "", 0, situacao)
    # o subtítulo conta todos os produtos, com ou sem filtro
    total_geral = (
        session.exec(select(func.count()).select_from(Produto)).one()
        if situacao
        else total
    )
    return templates.TemplateResponse(
        request=request,
        name="stock.html",
        context={
            "produtos": produtos,
            "total": total,
            "total_geral": total_geral,
            "busca": "",
            "situacao": situacao,
        },
    )


# linhas do Estoque em HTML: busca e carregamento ao rolar a página
@router.get("/stock/linhas")
def stock_linhas(
    admin: Admin,
    session: SessionDep,
    busca: str = "",
    inicio: Annotated[int, Query(ge=0)] = 0,
    situacao: str = "",
):
    produtos, total = _pagina_estoque(
        session, busca, inicio, _situacao_valida(situacao)
    )
    html = templates.get_template("_stock_linhas.html").render(produtos=produtos)
    return {"html": html, "quantidade": len(produtos), "total": total}


@router.get("/product/{produto_id}", responses=NOT_FOUND)
def product(request: Request, produto_id: int, user: OptionalUser, session: SessionDep):
    produto = _produto_ou_404(session, produto_id)
    avaliacoes = session.exec(
        select(Avaliacao)
        .where(Avaliacao.produto_id == produto_id)
        .options(selectinload(Avaliacao.cliente))
    ).all()
    galeria = fotos.visao(fotos.listar(session, produto_id))

    return templates.TemplateResponse(
        request=request,
        name="product.html",
        context={
            "usuario": user,
            "produto": produto,
            "fotos": galeria,
            "avaliacoes": avaliacoes,
            # editar/duplicar/remover e o preço de custo: só para o vendedor
            "vendedor": isinstance(user, Vendedor),
            "mostrar_custo": isinstance(user, Vendedor),
        },
    )


# ---------------------------------------------------------------------
# API de produtos
# ---------------------------------------------------------------------


def _validar_produto(dados: dict) -> None:
    """Confere os campos enviados (no PUT, só os que vieram).

    O Produto é uma tabela do SQLModel, que não valida a entrada sozinho.
    """
    if "nome" in dados and not str(dados["nome"] or "").strip():
        raise HTTPException(400, "Informe o nome do produto.")
    for campo, rotulo in (
        ("preco", "O preço"),
        ("preco_custo", "O preço de custo"),
        ("quantidade_em_estoque", "O estoque"),
    ):
        valor = dados.get(campo)
        if valor is not None and valor < 0:
            raise HTTPException(400, f"{rotulo} não pode ser negativo.")


@router.post("/produtos")
def criar_produto(produto: Produto, admin: Admin, session: SessionDep):
    dados = produto.model_dump()
    _validar_produto(dados)
    if dados["preco"] is None or dados["quantidade_em_estoque"] is None:
        raise HTTPException(400, "Informe o preço e o estoque do produto.")
    produto.nome = produto.nome.strip()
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
        "atributos": produto.lista_atributos,
    }


@router.put("/produtos/{produto_id}", responses=NOT_FOUND)
def atualizar_produto(
    produto_id: int, dados: Produto, admin: Admin, session: SessionDep
):
    produto = _produto_ou_404(session, produto_id)
    novos = dados.model_dump(exclude_unset=True, exclude={"id", "imagem"})
    _validar_produto(novos)
    if "nome" in novos:
        novos["nome"] = novos["nome"].strip()
    produto.sqlmodel_update(novos)

    session.add(produto)
    session.commit()
    session.refresh(produto)
    return produto


# cópia do produto (campos, atributos e fotos), para cadastrar variações
# (outra cor, outro tamanho) mudando só o que difere
@router.post("/produtos/{produto_id}/duplicar", responses=NOT_FOUND)
def duplicar_produto(produto_id: int, admin: Admin, session: SessionDep):
    origem = _produto_ou_404(session, produto_id)
    copia = Produto(
        **origem.model_dump(exclude={"id", "imagem", "nome"}),
        nome=f"{origem.nome} (cópia)",
    )
    session.add(copia)
    session.flush()

    for pa in origem.atributos:
        session.add(
            ProdutoAtributo(
                produto_id=copia.id, atributo_id=pa.atributo_id, valor=pa.valor
            )
        )
    arquivos = fotos.copiar(session, origem, copia)
    try:
        session.commit()
    except Exception:
        fotos.apagar_arquivos(arquivos)
        raise
    session.refresh(copia)
    return {**copia.model_dump(), "atributos": copia.lista_atributos}


# ---- atributos (Cor: Azul, Material: Algodão...) ----


# atributos já usados, com seus valores: sugestões do editor de produto
@router.get("/atributos")
def listar_atributos(admin: Admin, session: SessionDep):
    return svc_atributos.listar(session)


# troca todos os atributos do produto pelos enviados
@router.put(
    "/produtos/{produto_id}/atributos",
    responses={**NOT_FOUND, 400: {"description": "Atributo ou valor inválido"}},
)
def definir_atributos(
    produto_id: int, pares: list[AtributoValor], admin: Admin, session: SessionDep
):
    produto = _produto_ou_404(session, produto_id)
    svc_atributos.definir(session, produto, pares)
    session.commit()
    session.refresh(produto)
    return produto.lista_atributos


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

    session.delete(produto)  # as fotos e os atributos saem junto (cascade)
    session.flush()
    svc_atributos.remover_sem_uso(session)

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
