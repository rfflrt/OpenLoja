"""Fichas de cliente: cadastro pelo vendedor, mescla e saldo em aberto."""

from fastapi import HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from ..models import (
    Avaliacao,
    Carrinho,
    CarrinhoProdutoLink,
    Cliente,
    Reserva,
)
from ..schemas import ClienteDados
from .busca import sem_acentos
from .reservas import buscar_cliente


def preencher(cliente: Cliente, dados: ClienteDados) -> None:
    nome = dados.nome.strip()
    if not nome:
        raise HTTPException(400, "Informe o nome do cliente.")
    cliente.nome = nome
    cliente.telefone = dados.telefone.strip()
    cliente.observacoes = dados.observacoes.strip()


def resumo_clientes(session: Session) -> list[dict]:
    """Clientes com pedidos, total gasto e quanto falta pagar."""
    clientes = session.exec(select(Cliente)).all()
    resumo = {
        c.id: {
            "id": c.id,
            "nome": c.nome,
            "telefone": c.telefone,
            "tem_conta": c.usuario is not None,
            "pedidos": 0,
            "total_gasto": 0.0,
            "em_aberto": 0.0,
        }
        for c in clientes
    }
    for r in session.exec(
        select(Reserva)
        .where(col(Reserva.cliente_id).is_not(None))
        .options(selectinload(Reserva.pagamentos))
    ).all():
        dados = resumo.get(r.cliente_id)
        if dados is None:  # cliente removido
            continue
        dados["pedidos"] += 1
        if r.concluida:
            dados["total_gasto"] += r.valor_final
            dados["em_aberto"] = round(dados["em_aberto"] + r.em_aberto, 2)

    # quem deve aparece primeiro (mais devendo no topo), depois por nome
    return sorted(
        resumo.values(), key=lambda c: (-c["em_aberto"], c["nome"].casefold())
    )


def mesclar(session: Session, destino: Cliente, origem_id: int) -> None:
    """Passa tudo da ficha `origem` para `destino` e apaga a origem.

    Serve para ligar a conta que o cliente criou no site à ficha que o
    vendedor já tinha, ou para juntar duas fichas repetidas. O nome de
    `destino` fica; o login vem de quem tiver (as duas com login não dá).
    """
    if origem_id == destino.id:
        raise HTTPException(400, "Escolha outro cliente para mesclar.")
    origem = buscar_cliente(session, origem_id)

    if origem.usuario and destino.usuario:
        raise HTTPException(
            400,
            "Os dois clientes têm conta no site; não dá para juntar duas contas.",
        )

    for modelo in (Reserva, Avaliacao):
        for registro in session.exec(
            select(modelo).where(modelo.cliente_id == origem.id)
        ).all():
            registro.cliente_id = destino.id
            session.add(registro)

    _juntar_carrinhos(session, destino, origem)

    if not destino.telefone:
        destino.telefone = origem.telefone
    if origem.observacoes:
        destino.observacoes = "\n".join(
            o for o in (destino.observacoes, origem.observacoes) if o
        )
    if origem.usuario:
        usuario, senha = origem.usuario, origem.senha
        # libera o login antes de passar (usuario é único)
        origem.usuario = None
        session.add(origem)
        session.flush()
        destino.usuario, destino.senha = usuario, senha

    session.add(destino)
    session.flush()
    session.delete(origem)


def excluir(session: Session, cliente: Cliente) -> None:
    """Apaga o cliente (e a conta no site, se tiver) sem perder o histórico.

    As vendas e os pagamentos ficam, como vendas presenciais com o nome
    dele, e as avaliações ficam sem autor; assim estoque, estatísticas e o
    que falta receber não mudam. Só o carrinho vai embora.
    """
    for reserva in session.exec(
        select(Reserva).where(Reserva.cliente_id == cliente.id)
    ).all():
        reserva.cliente_id = None
        reserva.nome_comprador = cliente.nome
        session.add(reserva)
    for avaliacao in session.exec(
        select(Avaliacao).where(Avaliacao.cliente_id == cliente.id)
    ).all():
        avaliacao.cliente_id = None
        session.add(avaliacao)
    for carrinho in session.exec(
        select(Carrinho).where(Carrinho.cliente_id == cliente.id)
    ).all():
        session.delete(carrinho)  # os itens (carrinhoprodutolink) vão junto
    session.flush()
    session.expire(cliente)  # as listas de relação já não valem
    session.delete(cliente)


def _juntar_carrinhos(session: Session, destino: Cliente, origem: Cliente) -> None:
    do_origem = session.exec(
        select(Carrinho).where(Carrinho.cliente_id == origem.id)
    ).first()
    if do_origem is None:
        return
    do_destino = session.exec(
        select(Carrinho).where(Carrinho.cliente_id == destino.id)
    ).first()
    if do_destino is None:
        do_origem.cliente_id = destino.id
        session.add(do_origem)
        return

    links = {
        link.produto_id: link
        for link in session.exec(
            select(CarrinhoProdutoLink).where(
                CarrinhoProdutoLink.carrinho_id == do_destino.id
            )
        ).all()
    }
    for link in session.exec(
        select(CarrinhoProdutoLink).where(
            CarrinhoProdutoLink.carrinho_id == do_origem.id
        )
    ).all():
        if link.produto_id in links:
            links[link.produto_id].quantidade += link.quantidade
            session.add(links[link.produto_id])
        else:
            session.add(
                CarrinhoProdutoLink(
                    carrinho_id=do_destino.id,
                    produto_id=link.produto_id,
                    quantidade=link.quantidade,
                )
            )
        session.delete(link)
    session.flush()
    session.delete(do_origem)


def nomes_presenciais(session: Session, cliente: Cliente) -> list[dict]:
    """Nomes digitados em vendas presenciais, para trazer para a ficha.

    Os parecidos com o nome do cliente vêm primeiro.
    """
    grupos: dict[str, dict] = {}
    for r in session.exec(
        select(Reserva).where(col(Reserva.cliente_id).is_(None))
    ).all():
        if not r.nome_comprador:
            continue
        chave = sem_acentos(r.nome_comprador.strip())
        grupo = grupos.setdefault(
            chave, {"nome": r.nome_comprador.strip(), "vendas": 0, "total": 0.0}
        )
        grupo["vendas"] += 1
        grupo["total"] = round(grupo["total"] + r.valor_final, 2)

    palavras = set(sem_acentos(cliente.nome).split())

    def parecido(chave: str) -> bool:
        return bool(palavras & set(chave.split()))

    return [
        {**grupo, "parecido": parecido(chave)}
        for chave, grupo in sorted(
            grupos.items(), key=lambda item: (not parecido(item[0]), item[0])
        )
    ]


def trazer_vendas_presenciais(
    session: Session, cliente: Cliente, nome_comprador: str
) -> int:
    """Vendas presenciais com esse nome (sem acento/maiúscula) passam para a
    ficha do cliente. Devolve quantas foram."""
    chave = sem_acentos(nome_comprador.strip())
    if not chave:
        raise HTTPException(400, "Informe o nome usado nas vendas presenciais.")

    vendas = [
        r
        for r in session.exec(
            select(Reserva).where(col(Reserva.cliente_id).is_(None))
        ).all()
        if r.nome_comprador and sem_acentos(r.nome_comprador.strip()) == chave
    ]
    if not vendas:
        raise HTTPException(404, "Nenhuma venda presencial com esse nome.")
    for r in vendas:
        r.cliente_id = cliente.id
        r.nome_comprador = None
        session.add(r)
    return len(vendas)
