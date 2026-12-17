"""Regras de negócio de reservas/vendas, compartilhadas pelas rotas."""

import json
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from ..models import Cliente, Pagamento, Produto, Reserva, ReservaProdutoLink
from ..schemas import ReservaItemInput
from .busca import bate

RESERVE_NOT_FOUND = "Reserva não encontrada"
CLIENT_NOT_FOUND = "Cliente não encontrado"


def agrupar_itens(itens: Iterable[ReservaItemInput]) -> dict[int, int]:
    """{produto_id: quantidade}, somando produtos repetidos na lista."""
    quantidades: dict[int, int] = {}
    for item in itens:
        quantidades[item.produto_id] = (
            quantidades.get(item.produto_id, 0) + item.quantidade
        )
    return quantidades


def carregar_produtos(
    session: Session, produto_ids: Iterable[int]
) -> dict[int, Produto]:
    """Busca os produtos pedidos; 404 se algum não existir."""
    ids = set(produto_ids)
    produtos = session.exec(select(Produto).where(col(Produto.id).in_(ids))).all()
    por_id = {p.id: p for p in produtos}

    faltando = ids - por_id.keys()
    if faltando:
        raise HTTPException(404, f"Produto(s) não encontrado(s): {sorted(faltando)}")

    return por_id


def definir_itens(
    session: Session, reserva: Reserva, itens: Sequence[ReservaItemInput]
) -> None:
    """Substitui os itens da reserva, recalcula o valor e reserva o estoque.

    Os itens antigos (se já tinham saído do estoque) são devolvidos antes
    de conferir os novos, então editar uma reserva não "concorre" com ela
    mesma. Falta de estoque gera 400 e nada deve ser salvo.
    """
    if not itens:
        raise HTTPException(400, "A reserva precisa ter ao menos um produto.")
    reserva.custo = None  # vem dos produtos, ao efetivar

    quantidades = agrupar_itens(itens)
    produtos = carregar_produtos(session, quantidades)

    if reserva.id is None:
        session.add(reserva)
        session.flush()
    else:
        devolver_estoque(session, reserva)
        for link in links_da_reserva(session, reserva.id):
            session.delete(link)
        session.flush()

    # só baixa o estoque depois de conferir todos os itens
    for produto_id, quantidade in quantidades.items():
        _conferir_estoque(produtos[produto_id], quantidade)

    for produto_id, quantidade in quantidades.items():
        produtos[produto_id].quantidade_em_estoque -= quantidade
        session.add(produtos[produto_id])
        session.add(
            ReservaProdutoLink(
                reserva_id=reserva.id, produto_id=produto_id, quantidade=quantidade
            )
        )

    reserva.estoque_baixado = True
    # arredonda para não acumular erro de ponto flutuante (ex.: 3 × 0,10)
    reserva.valor = round(
        sum(produtos[pid].preco * qtd for pid, qtd in quantidades.items()), 2
    )


def definir_sem_itens(
    session: Session,
    reserva: Reserva,
    valor: float | None,
    custo: float | None = None,
) -> None:
    """Venda sem produtos do catálogo: valor (e custo, opcional) do vendedor.

    Itens que a reserva tinha voltam para o estoque. Sem custo informado,
    o lucro dessa venda é o valor inteiro.
    """
    if valor is None or valor <= 0:
        raise HTTPException(400, "Informe o valor da venda sem itens.")
    if custo is not None and custo < 0:
        raise HTTPException(400, "O custo não pode ser negativo.")

    if reserva.id is None:
        session.add(reserva)
        session.flush()
    else:
        devolver_estoque(session, reserva)
        for link in links_da_reserva(session, reserva.id):
            session.delete(link)
        session.flush()

    reserva.estoque_baixado = True  # nada a baixar
    reserva.valor = round(valor, 2)
    reserva.custo = round(custo, 2) if custo else None
    session.add(reserva)


def devolver_estoque(session: Session, reserva: Reserva) -> None:
    """Devolve ao estoque os itens da reserva, se já tinham saído dele."""
    if not reserva.estoque_baixado:
        return

    for link in links_da_reserva(session, reserva.id):
        produto = session.get(Produto, link.produto_id)
        if produto:
            produto.quantidade_em_estoque += link.quantidade
            session.add(produto)

    reserva.estoque_baixado = False
    session.add(reserva)


def recalcular_valor(session: Session, reserva: Reserva) -> None:
    """Recalcula o valor a partir dos itens que ainda existem."""
    reserva.valor = round(
        sum(
            produto.preco * link.quantidade
            for link, produto in session.exec(
                select(ReservaProdutoLink, Produto)
                .join(Produto, col(Produto.id) == ReservaProdutoLink.produto_id)
                .where(ReservaProdutoLink.reserva_id == reserva.id)
            ).all()
        ),
        2,
    )
    session.add(reserva)


def links_da_reserva(session: Session, reserva_id: int) -> Sequence[ReservaProdutoLink]:
    return session.exec(
        select(ReservaProdutoLink).where(ReservaProdutoLink.reserva_id == reserva_id)
    ).all()


def buscar_reserva(session: Session, reserva_id: int) -> Reserva:
    reserva = session.get(Reserva, reserva_id)
    if reserva is None:
        raise HTTPException(404, RESERVE_NOT_FOUND)
    return reserva


def buscar_cliente(session: Session, cliente_id: int) -> Cliente:
    cliente = session.get(Cliente, cliente_id)
    if cliente is None:
        raise HTTPException(404, CLIENT_NOT_FOUND)
    return cliente


def definir_comprador(
    session: Session,
    reserva: Reserva,
    cliente_id: int | None,
    nome_comprador: str | None,
    obrigatorio: bool = False,
) -> None:
    """Associa a reserva a um cliente cadastrado ou a um comprador presencial.

    Um nome em branco é tratado como ausente, para que formulários que
    sempre enviam os dois campos funcionem ao escolher um cliente.
    """
    nome = (nome_comprador or "").strip() or None

    if cliente_id is not None and nome is not None:
        raise HTTPException(
            400, "Informe um cliente cadastrado ou o nome do comprador, não ambos."
        )

    if cliente_id is not None:
        reserva.cliente_id = buscar_cliente(session, cliente_id).id
        reserva.nome_comprador = None
    elif nome is not None:
        reserva.cliente_id = None
        reserva.nome_comprador = nome
    elif nome_comprador is not None:
        raise HTTPException(400, "Informe o nome do comprador.")
    elif obrigatorio:
        raise HTTPException(
            400,
            "Informe o cliente para quem a reserva será criada "
            "ou o nome do comprador (venda presencial).",
        )


def _conferir_estoque(produto: Produto, quantidade: int) -> None:
    if produto.quantidade_em_estoque < quantidade:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Estoque insuficiente para '{produto.nome}'. "
                f"Disponível: {produto.quantidade_em_estoque}, "
                f"Solicitado: {quantidade}"
            ),
        )


def verificar_estoque(
    session: Session, quantidades: Iterable[tuple[int, int]]
) -> list[tuple[Produto, int]]:
    """Garante que há estoque para cada (produto_id, quantidade)."""
    resultado = []
    for produto_id, quantidade in quantidades:
        produto = session.get(Produto, produto_id)
        if not produto:
            raise HTTPException(
                status_code=404,
                detail=f"Produto com ID {produto_id} não encontrado.",
            )
        _conferir_estoque(produto, quantidade)
        resultado.append((produto, quantidade))
    return resultado


def validar_valor_efetivo(valor: float | None) -> None:
    if valor is not None and valor < 0:
        raise HTTPException(400, "Valor efetivo não pode ser negativo")


def efetivar(
    session: Session,
    reserva: Reserva,
    valor_efetivo: float | None,
    valor_pago: float | None = None,
    quando: datetime | None = None,
) -> None:
    """Conclui a venda e registra valor, data e o que foi pago na hora.

    quando: data da conclusão (venda retroativa); agora se omitido.

    valor_pago None = pago por inteiro; menos que o valor da venda = fiado,
    só para clientes cadastrados (o resto fica em aberto na ficha).

    O estoque normalmente já foi baixado quando a reserva foi criada; só
    reservas pendentes de versões anteriores descontam aqui.
    """
    if reserva.concluida:
        raise HTTPException(400, "Reserva já está concluída")

    validar_valor_efetivo(valor_efetivo)
    if valor_pago is not None and valor_pago < 0:
        raise HTTPException(400, "O valor pago não pode ser negativo.")

    if not reserva.estoque_baixado:
        links = links_da_reserva(session, reserva.id)
        itens = verificar_estoque(
            session, ((link.produto_id, link.quantidade) for link in links)
        )

        # só reduz o estoque depois de validar todos os itens
        for produto, quantidade in itens:
            produto.quantidade_em_estoque -= quantidade
            session.add(produto)
        reserva.estoque_baixado = True

    # guarda o custo no momento da venda, para que mudar o preço de custo
    # (ou remover o produto) depois não altere o lucro de vendas passadas
    # (venda sem itens: o custo informado pelo vendedor, se houver)
    if links_da_reserva(session, reserva.id):
        reserva.custo = custo_atual(session, reserva.id)
    else:
        reserva.custo = reserva.custo or 0.0

    reserva.concluida = True
    reserva.valor_efetivo = (
        valor_efetivo if valor_efetivo is not None else reserva.valor
    )
    reserva.data_conclusao = quando or datetime.now()

    total = round(reserva.valor_final, 2)
    pago = total if valor_pago is None else round(valor_pago, 2)
    if pago > total:
        raise HTTPException(400, "O valor pago é maior que o valor da venda.")
    if pago < total and reserva.cliente_id is None:
        raise HTTPException(
            400,
            "Venda fiado só para cliente cadastrado: cadastre o cliente "
            "ou registre o pagamento completo.",
        )
    if pago > 0:
        reserva.pagamentos.append(Pagamento(valor=pago, data=reserva.data_conclusao))
    session.add(reserva)


def momento_retroativo(dia: date | None) -> datetime | None:
    """Horário guardado para algo que aconteceu em `dia`: None se for hoje
    (fica o horário real), meio-dia de um dia passado; futuro é recusado."""
    hoje = date.today()
    if dia is None or dia == hoje:
        return None
    if dia > hoje:
        raise HTTPException(400, "A data da venda não pode estar no futuro.")
    return datetime.combine(dia, time(12, 0))


def registrar_pagamento(
    session: Session, reserva: Reserva, valor: float, dia: date | None = None
) -> Pagamento:
    """Recebe parte (ou todo) o valor em aberto de uma venda concluída.

    dia: quando o dinheiro entrou (hoje se omitido); nas estatísticas o
    pagamento conta nesse dia.
    """
    if not reserva.concluida:
        raise HTTPException(400, "Conclua a venda antes de registrar pagamentos.")
    valor = round(valor, 2)
    if valor <= 0:
        raise HTTPException(400, "Informe um valor maior que zero.")
    if valor > reserva.em_aberto:
        raise HTTPException(
            400, f"O valor passa do que falta pagar (R$ {reserva.em_aberto:.2f})."
        )

    agora = datetime.now()
    if dia is None or dia == agora.date():
        quando = agora
    elif dia > agora.date():
        raise HTTPException(400, "A data do pagamento não pode estar no futuro.")
    else:
        quando = datetime.combine(dia, time(12, 0))

    pagamento = Pagamento(valor=valor, data=quando)
    reserva.pagamentos.append(pagamento)
    session.add(reserva)
    return pagamento


def ajustar_valor_efetivo(session: Session, reserva: Reserva, novo: float) -> None:
    """Muda o valor de uma venda concluída.

    Venda já quitada continua quitada: o último pagamento acompanha a
    diferença (ex.: desconto dado depois). No fiado só muda o que falta,
    e o valor não pode ficar abaixo do que já foi pago.
    """
    validar_valor_efetivo(novo)
    novo = round(novo, 2)
    pago = reserva.valor_pago
    quitada = reserva.pagamentos and pago >= round(reserva.valor_final, 2)

    if quitada:
        ultimo = reserva.pagamentos[-1]
        ultimo.valor = round(ultimo.valor + novo - reserva.valor_final, 2)
        if ultimo.valor < 0:
            raise HTTPException(
                400,
                "O novo valor é menor que os pagamentos já recebidos: "
                "remova algum pagamento antes.",
            )
        if ultimo.valor == 0:
            reserva.pagamentos.remove(ultimo)
    elif novo < pago:
        raise HTTPException(
            400, f"O valor não pode ficar abaixo do que já foi pago (R$ {pago:.2f})."
        )

    reserva.valor_efetivo = novo
    session.add(reserva)


def ajustar_custo(session: Session, reserva: Reserva, custo: float) -> None:
    """Corrige o custo guardado de uma venda concluída (muda o lucro)."""
    if custo < 0:
        raise HTTPException(400, "O custo não pode ser negativo.")
    reserva.custo = round(custo, 2)
    session.add(reserva)


def custo_atual(session: Session, reserva_id: int) -> float:
    """Custo dos itens da reserva pelo preço de custo atual dos produtos."""
    return float(
        sum(
            preco_custo * quantidade
            for quantidade, preco_custo in session.exec(
                select(ReservaProdutoLink.quantidade, Produto.preco_custo)
                .join(Produto, col(Produto.id) == ReservaProdutoLink.produto_id)
                .where(ReservaProdutoLink.reserva_id == reserva_id)
            ).all()
        )
    )


def remover(session: Session, reserva: Reserva) -> None:
    """Remove a reserva (pendente ou efetivada), devolvendo os itens ao estoque."""
    devolver_estoque(session, reserva)

    for link in links_da_reserva(session, reserva.id):
        session.delete(link)
    session.flush()

    session.delete(reserva)


# ---------------------------------------------------------------------
# Visões para os templates
# ---------------------------------------------------------------------


def itens_por_reserva(
    session: Session, reserva_ids: Iterable[int]
) -> dict[int, list[dict]]:
    """Itens de cada reserva (ignora produtos que já foram removidos)."""
    ids = list(reserva_ids)
    if not ids:
        return {}

    linhas = session.exec(
        select(ReservaProdutoLink, Produto)
        .join(Produto, col(Produto.id) == ReservaProdutoLink.produto_id)
        .where(col(ReservaProdutoLink.reserva_id).in_(ids))
    ).all()

    resultado: dict[int, list[dict]] = {}
    for link, produto in linhas:
        resultado.setdefault(link.reserva_id, []).append(
            {
                "produto_id": produto.id,
                "nome": produto.nome,
                "quantidade": link.quantidade,
                "preco": produto.preco,
            }
        )
    return resultado


def nome_do_comprador(reserva: Reserva) -> str:
    if reserva.cliente is not None:
        return reserva.cliente.nome
    if reserva.nome_comprador:
        return reserva.nome_comprador
    return "—"  # cliente removido


DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MESES = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]


def rotulo_dia(dia: date | None, hoje: date | None = None) -> str:
    """ "Hoje", "Ontem" ou "segunda, 14 de dezembro" (com o ano, se outro)."""
    if dia is None:
        return "Sem data"
    hoje = hoje or date.today()
    diferenca = (hoje - dia).days
    if diferenca == 0:
        return "Hoje"
    if diferenca == 1:
        return "Ontem"
    texto = f"{DIAS_SEMANA[dia.weekday()]}, {dia.day} de {MESES[dia.month - 1]}"
    if dia.year != hoje.year:
        texto += f" de {dia.year}"
    return texto


# filtros da lista de Pedidos
STATUS_PEDIDO = ("pendente", "fiado", "concluida")


def situacao(reserva: Reserva) -> str:
    """pendente, fiado (concluída com saldo em aberto) ou concluida (quitada)."""
    if not reserva.concluida:
        return "pendente"
    return "fiado" if reserva.em_aberto > 0 else "concluida"


def visao_reserva(reserva: Reserva, itens: list[dict]) -> dict:
    dia = reserva.criada_em.date() if reserva.criada_em else None
    return {
        "id": reserva.id,
        "criada_em": reserva.criada_em,
        "dia": dia.isoformat() if dia else "",
        "dia_rotulo": rotulo_dia(dia),
        "cliente_id": reserva.cliente_id,
        "cliente_nome": nome_do_comprador(reserva),
        "nome_comprador": reserva.nome_comprador,
        "presencial": reserva.presencial,
        "do_site": reserva.do_site,
        "nova": reserva.nova,
        "valor": reserva.valor,
        "custo": reserva.custo,
        "concluida": reserva.concluida,
        "valor_efetivo": reserva.valor_efetivo,
        "valor_final": reserva.valor_final,
        "data_conclusao": reserva.data_conclusao,
        "valor_pago": reserva.valor_pago,
        "em_aberto": reserva.em_aberto,
        "pagamentos": [
            {"id": p.id, "valor": p.valor, "data": p.data} for p in reserva.pagamentos
        ],
        "itens": itens,
        "itens_json": json.dumps(itens),
    }


# mais recentes primeiro pela data do pedido (uma venda retroativa entra no
# seu dia); os sem data, de versões antigas, vão para o fim
ORDEM_PEDIDOS = (
    col(Reserva.criada_em).desc().nulls_last(),
    col(Reserva.id).desc(),
)


def listar_visoes(session: Session, cliente_id: int | None = None) -> list[dict]:
    """Reservas (mais recentes primeiro) prontas para os templates."""
    consulta = select(Reserva).options(
        selectinload(Reserva.cliente), selectinload(Reserva.pagamentos)
    )
    if cliente_id is not None:
        consulta = consulta.where(Reserva.cliente_id == cliente_id)

    reservas = session.exec(consulta.order_by(*ORDEM_PEDIDOS)).all()
    itens = itens_por_reserva(session, (r.id for r in reservas))

    return [visao_reserva(r, itens.get(r.id, [])) for r in reservas]


def pagina_visoes(
    session: Session,
    busca: str,
    inicio: int,
    por_pagina: int,
    status: Iterable[str] = (),
    de: date | None = None,
    ate: date | None = None,
) -> tuple[list[dict], int]:
    """Uma página dos pedidos (mais recentes primeiro), buscando pelo nome do
    cliente ou comprador em todos eles; com status, só os dessas situações;
    com de/até, só os feitos nesses dias (inclusive)."""
    status = set(status)
    consulta = select(Reserva)
    if de is not None:
        consulta = consulta.where(
            col(Reserva.criada_em) >= datetime.combine(de, time.min)
        )
    if ate is not None:
        consulta = consulta.where(
            col(Reserva.criada_em) < datetime.combine(ate + timedelta(days=1), time.min)
        )
    reservas = session.exec(
        consulta.options(
            selectinload(Reserva.cliente), selectinload(Reserva.pagamentos)
        ).order_by(*ORDEM_PEDIDOS)
    ).all()
    reservas = [
        r
        for r in reservas
        if bate(busca, nome_do_comprador(r)) and (not status or situacao(r) in status)
    ]
    pagina = reservas[inicio : inicio + por_pagina]
    itens = itens_por_reserva(session, (r.id for r in pagina))
    return [visao_reserva(r, itens.get(r.id, [])) for r in pagina], len(reservas)


def visoes_recentes(
    session: Session, limite: int, so_novas: bool = False
) -> list[dict]:
    """As últimas vendas (ou só os pedidos do site ainda não vistos)."""
    consulta = select(Reserva).options(
        selectinload(Reserva.cliente), selectinload(Reserva.pagamentos)
    )
    if so_novas:
        consulta = consulta.where(col(Reserva.nova))
    reservas = session.exec(consulta.order_by(*ORDEM_PEDIDOS).limit(limite)).all()
    itens = itens_por_reserva(session, (r.id for r in reservas))
    return [visao_reserva(r, itens.get(r.id, [])) for r in reservas]


def marcar_vistas(session: Session) -> None:
    for reserva in session.exec(select(Reserva).where(col(Reserva.nova))).all():
        reserva.nova = False
        session.add(reserva)
    session.commit()


def historico_cliente(session: Session, cliente_id: int) -> dict:
    """Pedidos e resumo de um cliente (página "Minha Conta" e perfil)."""
    reservas = listar_visoes(session, cliente_id)

    return {
        "reservas": reservas,
        "total_pedidos": len(reservas),
        "total_pendentes": sum(1 for r in reservas if not r["concluida"]),
        "total_gasto": sum(r["valor_final"] for r in reservas if r["concluida"]),
        "em_aberto": round(sum(r["em_aberto"] for r in reservas), 2),
    }
