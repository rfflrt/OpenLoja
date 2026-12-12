"""Página do cliente e gestão de clientes pelo vendedor."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import select

from ..database import SessionDep
from ..dependencies import ActiveUser, Admin
from ..models import Cliente, Vendedor
from ..schemas import ClienteDados, MesclarClientes, VendasPresenciais
from ..services import clientes as svc_clientes
from ..services import reservas as svc
from ..templating import templates

router = APIRouter()

NOT_FOUND = {404: {"description": svc.CLIENT_NOT_FOUND}}


# página "Minha Conta" do cliente (vendedores voltam para o painel)
@router.get("/cliente", response_class=HTMLResponse, responses=NOT_FOUND)
def cliente_page(request: Request, user: ActiveUser, session: SessionDep):
    if isinstance(user, Vendedor):
        return RedirectResponse(url="/home", status_code=303)

    cliente = svc.buscar_cliente(session, user.id)

    return templates.TemplateResponse(
        request=request,
        name="clientPage.html",
        context={"cliente": cliente, **svc.historico_cliente(session, cliente.id)},
    )


@router.get("/clientes", response_class=HTMLResponse)
def listar_clientes_page(request: Request, admin: Admin, session: SessionDep):
    clientes = svc_clientes.resumo_clientes(session)
    return templates.TemplateResponse(
        request=request,
        name="clientsList.html",
        context={
            "clientes": clientes,
            "total_em_aberto": round(sum(c["em_aberto"] for c in clientes), 2),
        },
    )


# o vendedor cadastra um cliente (sem conta no site)
@router.post("/clientes")
def criar_cliente(dados: ClienteDados, admin: Admin, session: SessionDep):
    cliente = Cliente(nome="")
    svc_clientes.preencher(cliente, dados)
    session.add(cliente)
    session.commit()
    return {"id": cliente.id, "nome": cliente.nome}


@router.put("/clientes/{cliente_id}", responses=NOT_FOUND)
def editar_cliente(
    cliente_id: int, dados: ClienteDados, admin: Admin, session: SessionDep
):
    cliente = svc.buscar_cliente(session, cliente_id)
    svc_clientes.preencher(cliente, dados)
    session.add(cliente)
    session.commit()
    return {"id": cliente.id, "nome": cliente.nome}


# apaga o cliente; as vendas dele ficam como presenciais (estatísticas mantidas)
@router.delete("/clientes/{cliente_id}", responses=NOT_FOUND)
def excluir_cliente(cliente_id: int, admin: Admin, session: SessionDep):
    cliente = svc.buscar_cliente(session, cliente_id)
    svc_clientes.excluir(session, cliente)
    session.commit()
    return {"ok": True}


# junta outra ficha a esta (ex.: a conta que o cliente criou no site)
@router.post("/clientes/{cliente_id}/mesclar", responses=NOT_FOUND)
def mesclar_clientes(
    cliente_id: int, dados: MesclarClientes, admin: Admin, session: SessionDep
):
    cliente = svc.buscar_cliente(session, cliente_id)
    svc_clientes.mesclar(session, cliente, dados.cliente_id)
    session.commit()
    return {"id": cliente.id, "nome": cliente.nome}


# vendas presenciais lançadas só com o nome passam para a ficha
@router.post("/clientes/{cliente_id}/vendas-presenciais", responses=NOT_FOUND)
def trazer_vendas_presenciais(
    cliente_id: int, dados: VendasPresenciais, admin: Admin, session: SessionDep
):
    cliente = svc.buscar_cliente(session, cliente_id)
    quantidade = svc_clientes.trazer_vendas_presenciais(
        session, cliente, dados.nome_comprador
    )
    session.commit()
    return {"vendas": quantidade}


@router.get("/clientes/{cliente_id}", response_class=HTMLResponse, responses=NOT_FOUND)
def perfil_cliente_page(
    request: Request, cliente_id: int, admin: Admin, session: SessionDep
):
    cliente = svc.buscar_cliente(session, cliente_id)

    return templates.TemplateResponse(
        request=request,
        name="clientProfile.html",
        context={
            "cliente": cliente,
            **svc.historico_cliente(session, cliente_id),
            "outros_clientes": session.exec(
                select(Cliente).where(Cliente.id != cliente_id).order_by(Cliente.nome)
            ).all(),
            "nomes_presenciais": svc_clientes.nomes_presenciais(session, cliente),
        },
    )
