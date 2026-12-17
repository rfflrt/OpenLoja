"""Cálculos dos painéis do vendedor (home e estatísticas)."""

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from ..models import (
    Avaliacao,
    Cliente,
    Pagamento,
    Produto,
    Reserva,
    ReservaProdutoLink,
)

MESES_PT = {
    1: "Jan",
    2: "Fev",
    3: "Mar",
    4: "Abr",
    5: "Mai",
    6: "Jun",
    7: "Jul",
    8: "Ago",
    9: "Set",
    10: "Out",
    11: "Nov",
    12: "Dez",
}


def _mesmo_mes(data: datetime | None, referencia: datetime) -> bool:
    return data is not None and (data.year, data.month) == (
        referencia.year,
        referencia.month,
    )


def vendas_concluidas(session: Session) -> list[Reserva]:
    return list(
        session.exec(
            select(Reserva)
            .where(Reserva.concluida)
            .where(col(Reserva.data_conclusao).is_not(None))
        ).all()
    )


@dataclass
class Recebimento:
    """Um pagamento recebido, com a parte do lucro da venda que ele traz.

    As estatísticas contam o dinheiro no dia em que entrou: uma venda paga
    na hora tem um recebimento; no fiado, um por pagamento. O custo da
    venda é dividido na mesma proporção (recebeu metade, conta metade do
    lucro).
    """

    reserva: Reserva
    data: datetime
    valor: float
    custo: float

    @property
    def lucro(self) -> float:
        return self.valor - self.custo

    @property
    def presencial(self) -> bool:
        return self.reserva.presencial


def recebimentos(session: Session) -> list[Recebimento]:
    """Todos os pagamentos com data, em ordem de recebimento."""
    pagamentos = session.exec(
        select(Pagamento)
        .where(col(Pagamento.data).is_not(None))
        .options(selectinload(Pagamento.reserva))
        .order_by(col(Pagamento.data))
    ).all()
    vendas = {p.reserva.id: p.reserva for p in pagamentos}
    custos = custo_por_venda(session, list(vendas.values()))

    resultado = []
    for p in pagamentos:
        venda = p.reserva
        total = venda.valor_final
        parte = p.valor / total if total else 0.0
        resultado.append(
            Recebimento(
                reserva=venda,
                data=p.data,
                valor=p.valor,
                custo=custos.get(venda.id, 0.0) * parte,
            )
        )
    return resultado


def _vendas(recebidos: list[Recebimento]) -> list[Reserva]:
    """As vendas (sem repetir) dos recebimentos."""
    return list({r.reserva.id: r.reserva for r in recebidos}.values())


def unidades_vendidas(session: Session) -> dict[int, int]:
    """Unidades vendidas de cada produto (id -> quantidade).

    Só vendas efetivadas contam (reservas pendentes podem nunca ser pagas).
    """
    vendidas: dict[int, int] = {}
    for link in session.exec(
        select(ReservaProdutoLink)
        .join(Reserva, col(Reserva.id) == ReservaProdutoLink.reserva_id)
        .where(Reserva.concluida)
    ).all():
        if link.produto_id is not None:
            vendidas[link.produto_id] = (
                vendidas.get(link.produto_id, 0) + link.quantidade
            )
    return vendidas


def custo_por_venda(session: Session, vendas: list[Reserva]) -> dict[int, float]:
    """Custo dos itens de cada venda.

    Usa o custo gravado quando a venda foi efetivada; vendas anteriores ao
    preço de custo usam o custo atual dos produtos (numa única consulta).
    """
    custos = {r.id: r.custo for r in vendas if r.custo is not None}

    sem_custo = [r.id for r in vendas if r.custo is None]
    if sem_custo:
        for reserva_id, quantidade, preco_custo in session.exec(
            select(
                ReservaProdutoLink.reserva_id,
                ReservaProdutoLink.quantidade,
                Produto.preco_custo,
            )
            .join(Produto, col(Produto.id) == ReservaProdutoLink.produto_id)
            .where(col(ReservaProdutoLink.reserva_id).in_(sem_custo))
        ).all():
            custos[reserva_id] = custos.get(reserva_id, 0.0) + preco_custo * quantidade
    return custos


def _lucro(recebidos: list[Recebimento]) -> float:
    return sum(r.lucro for r in recebidos)


def _margem(lucro: float, custo: float) -> float | None:
    """Lucro como porcentagem do custo (lucro / custo * 100).

    None quando não há custo (nada vendido ou custo não cadastrado): a
    porcentagem não existe, e a tela a omite.
    """
    return round(lucro / custo * 100, 1) if custo else None


def resumo_estoque(produtos) -> dict:
    """Quanto o estoque atual vale a preço de venda e a preço de custo."""
    valor = sum(p.preco * p.quantidade_em_estoque for p in produtos)
    custo = sum(p.preco_custo * p.quantidade_em_estoque for p in produtos)
    return {
        "itens": sum(p.quantidade_em_estoque for p in produtos),
        "valor": valor,
        "custo": custo,
        "lucro_potencial": valor - custo,
        "margem_potencial": _margem(valor - custo, custo),
    }


def resumo_home(session: Session, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now()

    produtos = session.exec(select(Produto)).all()
    recebidos = recebimentos(session)
    do_mes = [r for r in recebidos if _mesmo_mes(r.data, agora)]
    de_hoje = [r for r in do_mes if r.data.date() == agora.date()]
    # o mês anterior até o mesmo dia, para comparar o mês corrente de forma justa
    ano, mes = _mes_anterior(agora.year, agora.month)
    ate_dia = min(agora.day, calendar.monthrange(ano, mes)[1])
    mes_anterior = [
        r
        for r in recebidos
        if (r.data.year, r.data.month) == (ano, mes) and r.data.day <= ate_dia
    ]

    return {
        "receita_mensal": round(sum(r.valor for r in do_mes), 2),
        "receita_mes_anterior": round(sum(r.valor for r in mes_anterior), 2),
        "vendas_mes": len(_vendas(do_mes)),
        "receita_hoje": round(sum(r.valor for r in de_hoje), 2),
        "vendas_hoje": len(_vendas(de_hoje)),
        "a_receber": a_receber(session),
        "estoque": resumo_estoque(produtos),
    }


def a_receber(session: Session) -> float:
    """Quanto falta receber das vendas fiado."""
    return round(
        sum(
            r.em_aberto
            for r in session.exec(
                select(Reserva)
                .where(Reserva.concluida)
                .options(selectinload(Reserva.pagamentos))
            ).all()
        ),
        2,
    )


def receita_por_mes(session: Session) -> dict:
    agrupado: dict[tuple[int, int], float] = {}
    for r in recebimentos(session):
        chave = (r.data.year, r.data.month)
        agrupado[chave] = agrupado.get(chave, 0.0) + r.valor

    chaves = sorted(agrupado)
    return {
        "labels": [f"{MESES_PT[mes]}/{ano}" for ano, mes in chaves],
        "valores": [round(agrupado[c], 2) for c in chaves],
    }


def painel_estatisticas(session: Session) -> dict:
    """Partes da página de estatísticas renderizadas no servidor.

    Os números do mês (receita, lucro, vendas etc.) vêm de /estatisticas/*.
    """
    produtos = session.exec(select(Produto)).all()

    vendas_por_produto = unidades_vendidas(session)

    top_produtos = sorted(
        ({"nome": p.nome, "vendas": vendas_por_produto.get(p.id, 0)} for p in produtos),
        key=lambda item: item["vendas"],
        reverse=True,
    )[:5]

    produto_ids = [p.id for p in produtos]
    avaliacoes = (
        session.exec(
            select(Avaliacao).where(col(Avaliacao.produto_id).in_(produto_ids))
        ).all()
        if produto_ids
        else []
    )

    nota_media = (
        round(sum(a.nota for a in avaliacoes) / len(avaliacoes), 1) if avaliacoes else 0
    )

    avaliacoes_recentes = sorted(
        avaliacoes, key=lambda a: (a.ano, a.mes, a.dia, a.horario), reverse=True
    )[:5]

    return {
        "estoque": resumo_estoque(produtos),
        "nota_media": nota_media,
        "top_produtos": top_produtos,
        "avaliacoes_recentes": avaliacoes_recentes,
    }


# ---------------------------------------------------------------------
# Visualizações detalhadas (mês, dia, padrões de venda)
# ---------------------------------------------------------------------

DIAS_SEMANA_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def _chave_mes(ano: int, mes: int) -> str:
    return f"{ano:04d}-{mes:02d}"


def _mes_anterior(ano: int, mes: int) -> tuple[int, int]:
    return (ano - 1, 12) if mes == 1 else (ano, mes - 1)


def _proximo_mes(ano: int, mes: int) -> tuple[int, int]:
    return (ano + 1, 1) if mes == 12 else (ano, mes + 1)


def _itens_por_venda(session: Session, vendas: list[Reserva]) -> dict[int, list[dict]]:
    """Itens (nome e quantidade) de cada venda, numa única consulta."""
    ids = [r.id for r in vendas]
    if not ids:
        return {}

    itens: dict[int, list[dict]] = {}
    for link, nome in session.exec(
        select(ReservaProdutoLink, Produto.nome)
        .join(Produto, col(Produto.id) == ReservaProdutoLink.produto_id)
        .where(col(ReservaProdutoLink.reserva_id).in_(ids))
    ).all():
        itens.setdefault(link.reserva_id, []).append(
            {"nome": nome, "quantidade": link.quantidade}
        )
    return itens


def _resumo(recebidos: list[Recebimento], itens: dict[int, list[dict]]) -> dict:
    """Totais de um período. Receita e lucro são do que foi recebido nele;
    vendas, itens e clientes contam as vendas que tiveram recebimento."""
    receita = sum(r.valor for r in recebidos)
    lucro = _lucro(recebidos)
    vendas = _vendas(recebidos)
    online = [r for r in recebidos if not r.presencial]
    presencial = [r for r in recebidos if r.presencial]
    return {
        "receita": round(receita, 2),
        "lucro": round(lucro, 2),
        "margem": _margem(lucro, receita - lucro),
        "vendas": len(vendas),
        "ticket_medio": round(receita / len(vendas), 2) if vendas else 0,
        "itens": sum(i["quantidade"] for v in vendas for i in itens.get(v.id, [])),
        "clientes": len({v.cliente_id for v in vendas if not v.presencial}),
        "online": {
            "vendas": len(_vendas(online)),
            "receita": round(sum(r.valor for r in online), 2),
        },
        "presencial": {
            "vendas": len(_vendas(presencial)),
            "receita": round(sum(r.valor for r in presencial), 2),
        },
    }


def resumo_meses(session: Session, agora: datetime | None = None) -> list[dict]:
    """Um item por mês, do primeiro mês com recebimento até o mês atual (sem
    lacunas)."""
    agora = agora or datetime.now()

    agrupado: dict[tuple[int, int], list[Recebimento]] = {}
    for r in recebimentos(session):
        agrupado.setdefault((r.data.year, r.data.month), []).append(r)

    atual = (agora.year, agora.month)
    inicio = min([*agrupado, atual])
    fim = max([*agrupado, atual])

    meses = []
    ano, mes = inicio
    while (ano, mes) <= fim:
        do_mes = agrupado.get((ano, mes), [])
        receita = sum(r.valor for r in do_mes)
        vendas = len(_vendas(do_mes))
        meses.append(
            {
                "chave": _chave_mes(ano, mes),
                "label": f"{MESES_PT[mes]}/{ano}",
                "receita": round(receita, 2),
                "lucro": round(_lucro(do_mes), 2),
                "vendas": vendas,
                "ticket_medio": round(receita / vendas, 2) if vendas else 0,
            }
        )
        ano, mes = _proximo_mes(ano, mes)
    return meses


def detalhe_mes(
    session: Session, ano: int, mes: int, agora: datetime | None = None
) -> dict:
    agora = agora or datetime.now()
    recebidos = recebimentos(session)
    do_mes = [r for r in recebidos if (r.data.year, r.data.month) == (ano, mes)]
    anterior = _mes_anterior(ano, mes)
    label_anterior = f"{MESES_PT[anterior[1]]}/{anterior[0]}"
    do_anterior = [r for r in recebidos if (r.data.year, r.data.month) == anterior]
    # mês em andamento: compara com o mesmo intervalo de dias do mês anterior,
    # senão meio mês sempre pareceria uma queda
    parcial = (ano, mes) == (agora.year, agora.month)
    if parcial:
        do_anterior = [r for r in do_anterior if r.data.day <= agora.day]
        label_anterior = f"1–{agora.day} {label_anterior}"
    itens = _itens_por_venda(session, _vendas(do_mes + do_anterior))

    total_dias = calendar.monthrange(ano, mes)[1]
    receita_dia = [0.0] * total_dias
    lucro_dia = [0.0] * total_dias
    vendas_por_dia: list[set[int]] = [set() for _ in range(total_dias)]
    for r in do_mes:
        receita_dia[r.data.day - 1] += r.valor
        lucro_dia[r.data.day - 1] += r.lucro
        vendas_por_dia[r.data.day - 1].add(r.reserva.id)
    vendas_dia = [len(v) for v in vendas_por_dia]

    por_produto: dict[str, int] = {}
    for v in _vendas(do_mes):
        for item in itens.get(v.id, []):
            por_produto[item["nome"]] = (
                por_produto.get(item["nome"], 0) + item["quantidade"]
            )
    top_produtos = sorted(por_produto.items(), key=lambda p: p[1], reverse=True)[:5]

    melhor_dia = None
    if do_mes:
        indice = max(range(total_dias), key=lambda i: receita_dia[i])
        melhor_dia = {"dia": indice + 1, "receita": round(receita_dia[indice], 2)}

    return {
        "chave": _chave_mes(ano, mes),
        "label": f"{MESES_PT[mes]}/{ano}",
        "resumo": _resumo(do_mes, itens),
        "parcial": parcial,
        "anterior": {"label": label_anterior, **_resumo(do_anterior, itens)},
        "dias": {
            "labels": list(range(1, total_dias + 1)),
            "receita": [round(v, 2) for v in receita_dia],
            "lucro": [round(v, 2) for v in lucro_dia],
            "vendas": vendas_dia,
        },
        "melhor_dia": melhor_dia,
        "top_produtos": [{"nome": n, "quantidade": q} for n, q in top_produtos],
    }


def vendas_do_dia(session: Session, dia: date) -> dict:
    """O que foi recebido no dia: um item por pagamento."""
    do_dia = [r for r in recebimentos(session) if r.data.date() == dia]
    itens = _itens_por_venda(session, _vendas(do_dia))

    nomes_clientes = {}
    ids_clientes = {
        r.reserva.cliente_id for r in do_dia if r.reserva.cliente_id is not None
    }
    if ids_clientes:
        nomes_clientes = dict(
            session.exec(
                select(Cliente.id, Cliente.nome).where(
                    col(Cliente.id).in_(ids_clientes)
                )
            ).all()
        )

    return {
        "data": dia.isoformat(),
        "resumo": _resumo(do_dia, itens),
        "vendas": [
            {
                "id": r.reserva.id,
                "hora": r.data.strftime("%H:%M"),
                "comprador": (
                    (r.reserva.nome_comprador or "Venda presencial")
                    if r.presencial
                    else nomes_clientes.get(r.reserva.cliente_id, "Cliente removido")
                ),
                "presencial": r.presencial,
                "valor": round(r.valor, 2),
                "lucro": round(r.lucro, 2),
                # recebimento de parte de uma venda (fiado)
                "parcial": round(r.valor, 2) < round(r.reserva.valor_final, 2),
                "valor_venda": round(r.reserva.valor_final, 2),
                "itens": itens.get(r.reserva.id, []),
            }
            for r in do_dia
        ],
    }


def padroes_de_venda(session: Session, ultimos_dias: int | None = None) -> dict:
    """Distribuição dos recebimentos por dia da semana e por hora do dia."""
    recebidos = recebimentos(session)
    if ultimos_dias:
        limite = datetime.now() - timedelta(days=ultimos_dias)
        recebidos = [r for r in recebidos if r.data >= limite]

    semana_receita = [0.0] * 7
    semana_lucro = [0.0] * 7
    semana_vendas = [0] * 7
    hora_receita = [0.0] * 24
    hora_lucro = [0.0] * 24
    hora_vendas = [0] * 24
    for r in recebidos:
        dia_semana = r.data.weekday()
        hora = r.data.hour
        semana_receita[dia_semana] += r.valor
        semana_lucro[dia_semana] += r.lucro
        semana_vendas[dia_semana] += 1
        hora_receita[hora] += r.valor
        hora_lucro[hora] += r.lucro
        hora_vendas[hora] += 1

    return {
        "dias_semana": {
            "labels": DIAS_SEMANA_PT,
            "receita": [round(v, 2) for v in semana_receita],
            "lucro": [round(v, 2) for v in semana_lucro],
            "vendas": semana_vendas,
        },
        "horas": {
            "labels": [f"{h:02d}h" for h in range(24)],
            "receita": [round(v, 2) for v in hora_receita],
            "lucro": [round(v, 2) for v in hora_lucro],
            "vendas": hora_vendas,
        },
    }
