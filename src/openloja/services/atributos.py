"""Atributos dos produtos (Cor: Azul, Material: Algodão...).

Nomes e valores não diferenciam maiúsculas nem espaços sobrando: "cor" e
" Cor " são o mesmo atributo, e um valor que já existe em outro produto
("Azul") é reaproveitado com a mesma grafia, para a vitrine não mostrar
"Azul" e "azul" como filtros diferentes.
"""

from fastapi import HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from ..models import Atributo, Produto, ProdutoAtributo
from ..schemas import AtributoValor

TAMANHO_MAXIMO = 60


def limpar(texto: str) -> str:
    return " ".join((texto or "").split())


def chave(texto: str) -> str:
    return limpar(texto).casefold()


def carregar_atributos():
    """Opção de consulta que traz os atributos junto com os produtos."""
    return selectinload(Produto.atributos).selectinload(ProdutoAtributo.atributo)


def listar(session: Session) -> list[dict]:
    """Atributos em uso com os valores de cada um, em ordem alfabética.

    [{"id": 1, "nome": "Cor", "valores": ["Azul", "Branco"]}, ...]
    """
    usos = session.exec(
        select(ProdutoAtributo).options(selectinload(ProdutoAtributo.atributo))
    ).all()

    grupos: dict[int, dict] = {}
    for uso in usos:
        grupo = grupos.setdefault(
            uso.atributo_id,
            {"id": uso.atributo_id, "nome": uso.atributo.nome, "valores": {}},
        )
        grupo["valores"].setdefault(chave(uso.valor), uso.valor)

    resultado = sorted(grupos.values(), key=lambda g: g["nome"].casefold())
    for grupo in resultado:
        grupo["valores"] = sorted(grupo["valores"].values(), key=str.casefold)
    return resultado


def definir(session: Session, produto: Produto, pares: list[AtributoValor]) -> None:
    """Troca os atributos do produto pelos informados.

    Atributos novos são criados; os que ficarem sem nenhum produto somem.
    """
    atributos = {chave(a.nome): a for a in session.exec(select(Atributo)).all()}
    grafias = _grafias_em_outros_produtos(session, produto.id)

    novos: list[ProdutoAtributo] = []
    vistos: set[tuple[str, str]] = set()
    for par in pares:
        nome, valor = limpar(par.atributo), limpar(par.valor)
        if not nome or not valor:
            raise HTTPException(400, "Preencha o nome e o valor de cada atributo.")
        if len(nome) > TAMANHO_MAXIMO or len(valor) > TAMANHO_MAXIMO:
            raise HTTPException(
                400, f"Atributos e valores têm no máximo {TAMANHO_MAXIMO} letras."
            )

        par_chave = (chave(nome), chave(valor))
        if par_chave in vistos:
            continue
        vistos.add(par_chave)

        atributo = atributos.get(par_chave[0])
        if atributo is None:
            atributo = Atributo(nome=nome)
            session.add(atributo)
            atributos[par_chave[0]] = atributo

        uso = ProdutoAtributo(valor=grafias.get(par_chave, valor))
        uso.atributo = atributo
        novos.append(uso)

    produto.atributos = novos
    session.flush()
    remover_sem_uso(session)


def _grafias_em_outros_produtos(
    session: Session, produto_id: int | None
) -> dict[tuple[str, str], str]:
    usos = session.exec(
        select(ProdutoAtributo)
        .where(ProdutoAtributo.produto_id != produto_id)
        .options(selectinload(ProdutoAtributo.atributo))
    ).all()
    grafias: dict[tuple[str, str], str] = {}
    for uso in usos:
        grafias.setdefault((chave(uso.atributo.nome), chave(uso.valor)), uso.valor)
    return grafias


def remover_sem_uso(session: Session) -> None:
    em_uso = select(ProdutoAtributo.atributo_id)
    for atributo in session.exec(
        select(Atributo).where(col(Atributo.id).not_in(em_uso))
    ).all():
        session.delete(atributo)
