"""Reservas (pedidos) e vendas, incluindo vendas presenciais."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlmodel import Session, select

from ..database import SessionDep
from ..dependencies import ActiveUser, Admin
from ..models import Cliente, Pagamento, Produto, Reserva, Vendedor
from ..schemas import PagamentoCreate, ReservaCreate, ReservaUpdate, ValorEfetivoUpdate
from ..services import clientes as svc_clientes
from ..services import reservas as svc
from ..services.atributos import carregar_atributos
from ..services.miniaturas import miniatura
from ..templating import templates, vendas_novas

router = APIRouter()

NOT_FOUND = {404: {"description": svc.RESERVE_NOT_FOUND}}


POR_PAGINA_PEDIDOS = 30


# página de pedidos do vendedor
def _status_validos(status: str) -> list[str]:
    """ "pendente,fiado" -> ["pendente", "fiado"]; ignora o que não existe."""
    pedidos = set(status.split(","))
    return [s for s in svc.STATUS_PEDIDO if s in pedidos]


def _dia(texto: str) -> date | None:
    """ "AAAA-MM-DD" -> date; vazio ou inválido -> None (sem limite)."""
    try:
        return date.fromisoformat(texto) if texto else None
    except ValueError:
        return None


@router.get("/orders")
def orders(
    request: Request,
    admin: Admin,
    session: SessionDep,
    status: str = "",
    de: str = "",
    ate: str = "",
):
    status = _status_validos(status)
    reservas, total = svc.pagina_visoes(
        session, "", 0, POR_PAGINA_PEDIDOS, status, _dia(de), _dia(ate)
    )
    # abriu Vendas: os pedidos novos do site aparecem destacados desta vez
    # e a bolinha do menu some
    svc.marcar_vistas(session)
    return templates.TemplateResponse(
        request=request,
        name="orders.html",
        context={
            "reservas": reservas,
            "total": total,
            "status": status,
            "de": _dia(de),
            "ate": _dia(ate),
            "hoje": date.today(),
            "clientes": session.exec(select(Cliente).order_by(Cliente.nome)).all(),
            # para a busca de produtos do modal de venda (sem o preço de custo)
            "produtos_busca": [
                {
                    "id": p.id,
                    "nome": p.nome,
                    "preco": p.preco,
                    "categoria": p.categoria,
                    "atributos": " ".join(pa.valor for pa in p.atributos),
                    "estoque": p.quantidade_em_estoque,
                    "imagem": f"/static/{miniatura(p.imagem)}" if p.imagem else None,
                }
                for p in session.exec(
                    select(Produto).order_by(Produto.nome).options(carregar_atributos())
                ).all()
            ],
        },
    )


# quantos pedidos do site ainda não foram vistos (a bolinha do menu se
# atualiza sozinha nas páginas do vendedor)
@router.get("/orders/novas")
def orders_novas(admin: Admin):
    return {"novas": vendas_novas()}


# linhas dos Pedidos em HTML: busca e carregamento ao rolar a página
@router.get("/orders/linhas")
def orders_linhas(
    admin: Admin,
    session: SessionDep,
    busca: str = "",
    inicio: Annotated[int, Query(ge=0)] = 0,
    status: str = "",
    de: str = "",
    ate: str = "",
):
    reservas, total = svc.pagina_visoes(
        session,
        busca,
        inicio,
        POR_PAGINA_PEDIDOS,
        _status_validos(status),
        _dia(de),
        _dia(ate),
    )
    html = templates.get_template("_orders_linhas.html").render(reservas=reservas)
    return {"html": html, "quantidade": len(reservas), "total": total}


def _cliente_da_venda(
    session: Session, dados: ReservaCreate | ReservaUpdate
) -> int | None:
    """O cliente_id informado ou, com "novo_cliente", o da ficha criada agora."""
    if dados.novo_cliente is None:
        return dados.cliente_id
    if dados.cliente_id is not None or (dados.nome_comprador or "").strip():
        raise HTTPException(
            400, "Cadastre um cliente novo ou escolha um comprador, não ambos."
        )
    cliente = Cliente(nome="")
    svc_clientes.preencher(cliente, dados.novo_cliente)
    session.add(cliente)
    session.flush()  # gera o id; tudo é desfeito se a venda falhar
    return cliente.id


# Cria uma reserva.
# - cliente: a reserva é sempre dele.
# - vendedor: informa "cliente_id" (cliente cadastrado) ou "nome_comprador"
#   (venda presencial, sem cadastro) ou "novo_cliente" (cria a ficha na
#   hora). Com "concluir": true a venda já é efetivada na hora, descontando
#   o estoque.
@router.post(
    "/reservas",
    responses={
        404: {"description": "Produto ou cliente não encontrado"},
        400: {"description": "Reserva inválida ou estoque insuficiente"},
        403: {"description": "Cliente não pode efetivar vendas"},
    },
)
def criar_reserva(dados: ReservaCreate, user: ActiveUser, session: SessionDep):
    reserva = Reserva()

    if isinstance(user, Vendedor):
        svc.definir_comprador(
            session,
            reserva,
            _cliente_da_venda(session, dados),
            dados.nome_comprador,
            obrigatorio=True,
        )
    else:
        if not dados.itens:
            raise HTTPException(400, "A reserva precisa ter ao menos um produto.")
        if dados.concluir:
            raise HTTPException(403, "Apenas vendedores podem efetivar vendas.")
        if dados.data is not None:
            raise HTTPException(403, "Apenas vendedores registram vendas passadas.")
        reserva.cliente_id = user.id
        reserva.do_site = True
        reserva.nova = True

    quando = svc.momento_retroativo(dados.data)
    if quando is not None:
        reserva.criada_em = quando

    # o vendedor pode registrar uma venda sem itens, informando só o valor
    if dados.itens:
        svc.definir_itens(session, reserva, dados.itens)
    else:
        svc.definir_sem_itens(session, reserva, dados.valor, dados.custo)

    if dados.concluir:
        svc.efetivar(session, reserva, dados.valor_efetivo, dados.valor_pago, quando)

    session.commit()
    session.refresh(reserva)
    if not isinstance(user, Vendedor):
        return reserva.model_dump(exclude={"custo"})  # custo é só do vendedor
    return reserva


@router.get("/reservas")
def listar_reservas(admin: Admin, session: SessionDep):
    return session.exec(select(Reserva)).all()


@router.get("/reservas/{reserva_id}", responses=NOT_FOUND)
def buscar_reserva(reserva_id: int, admin: Admin, session: SessionDep):
    return svc.buscar_reserva(session, reserva_id)


# edita uma reserva pendente: comprador (cliente ou presencial) e/ou itens
@router.put(
    "/reservas/{reserva_id}",
    responses={
        404: {"description": "Reserva, cliente ou produto não encontrado"},
        400: {"description": "Reserva já concluída ou inválida"},
    },
)
def editar_reserva(
    reserva_id: int, dados: ReservaUpdate, admin: Admin, session: SessionDep
):
    reserva = svc.buscar_reserva(session, reserva_id)

    if reserva.concluida:
        raise HTTPException(400, "Reserva já concluída não pode ser editada")

    svc.definir_comprador(
        session, reserva, _cliente_da_venda(session, dados), dados.nome_comprador
    )

    if dados.itens:
        svc.definir_itens(session, reserva, dados.itens)
    elif dados.itens is not None:
        svc.definir_sem_itens(session, reserva, dados.valor, dados.custo)

    session.add(reserva)
    session.commit()
    session.refresh(reserva)
    return reserva


@router.delete("/reservas/{reserva_id}", responses=NOT_FOUND)
def deletar_reserva(reserva_id: int, admin: Admin, session: SessionDep):
    svc.remover(session, svc.buscar_reserva(session, reserva_id))
    session.commit()
    return {"message": "Reserva removida"}


@router.put(
    "/reservas/{reserva_id}/completar",
    responses={
        404: {"description": "Reserva ou produto não encontrados"},
        400: {
            "description": "Reserva já concluída, valor efetivo inválido "
            "ou produto sem estoque suficiente"
        },
    },
)
def concluir_reserva(
    reserva_id: int,
    admin: Admin,
    session: SessionDep,
    dados: ValorEfetivoUpdate | None = None,
):
    reserva = svc.buscar_reserva(session, reserva_id)
    dados = dados or ValorEfetivoUpdate()
    svc.efetivar(session, reserva, dados.valor_efetivo, dados.valor_pago)

    session.commit()
    session.refresh(reserva)
    return reserva


# ajusta o valor efetivo de uma venda já concluída (ex.: desconto)
@router.put(
    "/reservas/{reserva_id}/valor-efetivo",
    responses={
        **NOT_FOUND,
        400: {"description": "Reserva não concluída ou valor/custo inválido"},
    },
)
def editar_valor_efetivo(
    reserva_id: int, dados: ValorEfetivoUpdate, admin: Admin, session: SessionDep
):
    if dados.valor_efetivo is None and dados.custo is None:
        raise HTTPException(400, "Informe o novo valor ou o novo custo.")

    if dados.valor_efetivo is not None:
        svc.validar_valor_efetivo(dados.valor_efetivo)

    reserva = svc.buscar_reserva(session, reserva_id)

    if not reserva.concluida:
        raise HTTPException(
            400, "A reserva precisa estar efetivada para ajustar o valor."
        )

    if dados.valor_efetivo is not None:
        svc.ajustar_valor_efetivo(session, reserva, dados.valor_efetivo)
    if dados.custo is not None:
        svc.ajustar_custo(session, reserva, dados.custo)
    session.commit()
    session.refresh(reserva)
    return reserva


# recebe um pagamento (parcial ou total) de uma venda concluída
@router.post(
    "/reservas/{reserva_id}/pagamentos",
    responses={
        **NOT_FOUND,
        400: {"description": "Venda pendente ou valor maior que o que falta"},
    },
)
def receber_pagamento(
    reserva_id: int, dados: PagamentoCreate, admin: Admin, session: SessionDep
):
    reserva = svc.buscar_reserva(session, reserva_id)
    pagamento = svc.registrar_pagamento(session, reserva, dados.valor, dados.data)
    session.commit()
    return {
        "id": pagamento.id,
        "valor_pago": reserva.valor_pago,
        "em_aberto": reserva.em_aberto,
    }


# desfaz um pagamento lançado por engano (o valor volta a ficar em aberto)
@router.delete(
    "/pagamentos/{pagamento_id}",
    responses={404: {"description": "Pagamento não encontrado"}},
)
def remover_pagamento(pagamento_id: int, admin: Admin, session: SessionDep):
    pagamento = session.get(Pagamento, pagamento_id)
    if pagamento is None:
        raise HTTPException(404, "Pagamento não encontrado")
    session.delete(pagamento)
    session.commit()
    return {"message": "Pagamento removido"}
