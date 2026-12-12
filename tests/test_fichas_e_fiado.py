"""Fichas de cliente (sem conta, mescla) e vendas fiado com pagamentos."""

import sqlite3
from datetime import date, datetime, timedelta

import pytest
from sqlmodel import select

from openloja import database
from openloja.models import (
    Avaliacao,
    Carrinho,
    CarrinhoProdutoLink,
    Cliente,
    Pagamento,
    Reserva,
)

from helpers import (
    criar_produto,
    criar_usuario,
    id_do_cliente,
    login,
    mudar_data_da_venda,
    sessao_db,
    vendedor_logado,
)


@pytest.fixture
def loja(client):
    """Vendedor logado e um produto de R$ 100 (custo R$ 60) com estoque."""
    vendedor_logado(client)
    produto_id = criar_produto(client, nome="Bolsa", preco=100, estoque=50)
    client.put(
        f"/produtos/{produto_id}",
        json={
            "nome": "Bolsa",
            "preco": 100,
            "preco_custo": 60,
            "quantidade_em_estoque": 50,
        },
    )
    return client, produto_id


def nova_ficha(client, nome="Maria Silva", **extra):
    resposta = client.post("/clientes", json={"nome": nome, **extra})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()["id"]


def venda(client, produto_id, cliente_id, pago=None, quantidade=1):
    corpo = {
        "cliente_id": cliente_id,
        "itens": [{"produto_id": produto_id, "quantidade": quantidade}],
        "concluir": True,
    }
    if pago is not None:
        corpo["valor_pago"] = pago
    resposta = client.post("/reservas", json=corpo)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()["id"]


def em_aberto(reserva_id):
    with sessao_db() as session:
        return session.get(Reserva, reserva_id).em_aberto


# ---------------------------------------------------------------------
# Fichas
# ---------------------------------------------------------------------


def test_vendedor_cadastra_cliente_sem_conta(loja):
    client, _ = loja
    cliente_id = nova_ficha(
        client, telefone="11 99999-0000", observacoes="Prefere azul"
    )

    with sessao_db() as session:
        cliente = session.get(Cliente, cliente_id)
        assert cliente.usuario is None
        assert cliente.telefone == "11 99999-0000"

    pagina = client.get(f"/clientes/{cliente_id}").text
    assert "Maria Silva" in pagina and "Prefere azul" in pagina
    assert "Sem conta no site" in pagina
    assert "Maria Silva" in client.get("/clientes").text

    client.put(f"/clientes/{cliente_id}", json={"nome": "Maria S."})
    with sessao_db() as session:
        assert session.get(Cliente, cliente_id).nome == "Maria S."


def test_venda_cadastra_cliente_nao_cadastrado(loja):
    """ "Cadastrar este cliente" no card da venda: cria a ficha e liga a venda."""
    client, produto_id = loja
    resposta = client.post(
        "/reservas",
        json={
            "novo_cliente": {
                "nome": "  Carla Nova ",
                "telefone": "11 98888-0000",
                "observacoes": "Mora perto",
            },
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
            "concluir": True,
            "valor_pago": 30,
        },
    )
    assert resposta.status_code == 200, resposta.text
    reserva_id = resposta.json()["id"]

    with sessao_db() as session:
        reserva = session.get(Reserva, reserva_id)
        assert reserva.nome_comprador is None
        assert reserva.em_aberto == 70  # fiado liberado: agora tem ficha
        cliente = session.get(Cliente, reserva.cliente_id)
        assert cliente.nome == "Carla Nova"
        assert cliente.telefone == "11 98888-0000"
        assert cliente.observacoes == "Mora perto"
        assert cliente.usuario is None

    assert "Carla Nova" in client.get("/clientes").text


def test_venda_com_novo_cliente_invalida_nao_deixa_ficha(loja):
    client, produto_id = loja
    corpo = {
        "novo_cliente": {"nome": "Fantasma"},
        "itens": [{"produto_id": produto_id, "quantidade": 999}],
        "concluir": True,
    }
    assert client.post("/reservas", json=corpo).status_code == 400

    # nome em branco, ou junto com outro comprador, é recusado
    corpo["itens"][0]["quantidade"] = 1
    corpo["novo_cliente"] = {"nome": "  "}
    assert client.post("/reservas", json=corpo).status_code == 400
    corpo["novo_cliente"] = {"nome": "Fantasma"}
    corpo["nome_comprador"] = "Outro"
    assert client.post("/reservas", json=corpo).status_code == 400

    with sessao_db() as session:
        nomes = [c.nome for c in session.exec(select(Cliente)).all()]
    assert "Fantasma" not in nomes


def test_editar_reserva_cadastra_o_comprador(loja):
    client, produto_id = loja
    reserva_id = client.post(
        "/reservas",
        json={
            "nome_comprador": "Dona Rosa",
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    ).json()["id"]

    resposta = client.put(
        f"/reservas/{reserva_id}",
        json={"novo_cliente": {"nome": "Dona Rosa", "telefone": "1199"}},
    )
    assert resposta.status_code == 200, resposta.text
    with sessao_db() as session:
        reserva = session.get(Reserva, reserva_id)
        assert reserva.nome_comprador is None
        assert reserva.cliente.telefone == "1199"


def test_card_da_venda_tem_cadastro_de_cliente(loja):
    client, _ = loja
    pagina = client.get("/orders").text
    assert "Cliente não cadastrado" in pagina
    assert "modal-cadastrar" not in pagina  # o cadastro é obrigatório
    assert 'id="modal-nome-comprador"' in pagina
    assert 'id="modal-novo-telefone"' in pagina
    assert 'id="modal-novo-observacoes"' in pagina


def test_ficha_exige_nome_e_vendedor(loja):
    client, _ = loja
    assert client.post("/clientes", json={"nome": "  "}).status_code == 400
    client.post("/logout")
    assert client.post("/clientes", json={"nome": "Zé"}).status_code == 401


def test_ficha_sem_conta_nao_loga_nem_bloqueia_o_nome(loja):
    client, _ = loja
    nova_ficha(client, nome="maria")
    client.post("/logout")

    # sem senha não há login, nem com senha vazia
    assert client.post("/login", json={"nome": "maria", "senha": ""}).status_code == 404
    # o nome da ficha não é um login: alguém pode criar a conta "maria"
    criar_usuario(client, "maria", "segredo")
    assert login(client, "maria", "segredo").status_code == 200
    assert client.get("/cliente").status_code == 200


def test_cliente_renomeado_pelo_vendedor_continua_logando(loja):
    client, _ = loja
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")
    client.put(f"/clientes/{cliente_id}", json={"nome": "João Pereira"})
    client.post("/logout")

    assert login(client, "joao").status_code == 200
    assert "João Pereira" in client.get("/cliente").text


# ---------------------------------------------------------------------
# Excluir
# ---------------------------------------------------------------------


def test_excluir_cliente_mantem_vendas_e_estatisticas(loja):
    client, produto_id = loja
    criar_usuario(client, "bia")
    login(client, "bia")
    client.post("/carrinho/add", params={"produto_id": produto_id})
    client.post(f"/produtos/{produto_id}/avaliacoes", json={"nota": 4, "texto": "Boa"})
    client.post("/logout")
    login(client, "dono")
    bia = id_do_cliente(client, "bia")
    client.put(f"/clientes/{bia}", json={"nome": "Bia Souza"})
    paga = venda(client, produto_id, bia)
    fiado = venda(client, produto_id, bia, pago=40)
    antes = client.get("/estatisticas/meses").json()
    estoque_antes = client.get(f"/produtos/{produto_id}").json()

    resposta = client.delete(f"/clientes/{bia}")
    assert resposta.status_code == 200, resposta.text

    with sessao_db() as session:
        assert session.get(Cliente, bia) is None
        for reserva_id in (paga, fiado):
            reserva = session.get(Reserva, reserva_id)
            assert reserva.cliente_id is None
            assert reserva.nome_comprador == "Bia Souza"
        assert session.get(Reserva, fiado).em_aberto == 60
        assert len(session.exec(select(Pagamento)).all()) == 2
        assert session.exec(select(Carrinho)).all() == []
        assert session.exec(select(CarrinhoProdutoLink)).all() == []
        avaliacao = session.exec(select(Avaliacao)).one()
        assert avaliacao.cliente_id is None

    assert client.get("/estatisticas/meses").json() == antes
    assert client.get(f"/produtos/{produto_id}").json() == estoque_antes
    assert "Bia Souza" not in client.get("/clientes").text
    # o fiado continua para receber em Pedidos e na Home
    assert "R$ 60,00" in client.get("/home").text
    assert (
        client.post(f"/reservas/{fiado}/pagamentos", json={"valor": 60}).status_code
        == 200
    )

    # a conta no site foi junto: não entra mais, e o nome fica livre
    client.post("/logout")
    assert login(client, "bia").status_code != 200
    assert criar_usuario(client, "bia").status_code == 200


def test_excluir_cliente_exige_vendedor(loja):
    client, _ = loja
    ficha = nova_ficha(client)
    assert client.delete("/clientes/999999").status_code == 404
    client.post("/logout")
    assert client.delete(f"/clientes/{ficha}").status_code == 401
    with sessao_db() as session:
        assert session.get(Cliente, ficha) is not None


def test_ficha_tem_botao_de_excluir(loja):
    client, _ = loja
    pagina = client.get(f"/clientes/{nova_ficha(client)}").text
    assert 'id="excluir-cliente-btn"' in pagina


# ---------------------------------------------------------------------
# Mesclar
# ---------------------------------------------------------------------


def test_mesclar_liga_a_conta_do_site_a_ficha(loja):
    client, produto_id = loja
    ficha = nova_ficha(client, nome="Maria Silva", telefone="11 90000-0000")
    venda(client, produto_id, ficha, pago=30)  # fiado de R$ 70

    # Maria cria conta no site, põe algo no carrinho e avalia um produto
    client.post("/logout")
    criar_usuario(client, "maria.s")
    login(client, "maria.s")
    client.post("/carrinho/add", params={"produto_id": produto_id})
    client.post(
        f"/produtos/{produto_id}/avaliacoes", json={"nota": 5, "texto": "Linda"}
    )
    client.post("/logout")
    login(client, "dono")
    conta = id_do_cliente(client, "maria.s")
    venda(client, produto_id, conta)

    resposta = client.post(f"/clientes/{ficha}/mesclar", json={"cliente_id": conta})
    assert resposta.status_code == 200, resposta.text

    with sessao_db() as session:
        assert session.get(Cliente, conta) is None
        cliente = session.get(Cliente, ficha)
        assert cliente.nome == "Maria Silva"
        assert cliente.usuario == "maria.s"
        assert (
            len(session.exec(select(Reserva).where(Reserva.cliente_id == ficha)).all())
            == 2
        )
        assert session.exec(
            select(Avaliacao).where(Avaliacao.cliente_id == ficha)
        ).first()
        assert session.exec(
            select(Carrinho).where(Carrinho.cliente_id == ficha)
        ).first()

    # a cliente entra com o login dela e vê tudo, inclusive o que deve
    client.post("/logout")
    assert login(client, "maria.s").status_code == 200
    pagina = client.get("/cliente").text
    assert "Maria Silva" in pagina
    assert "R$ 70,00" in pagina


def test_nao_mescla_duas_contas_do_site(loja):
    client, _ = loja
    criar_usuario(client, "ana")
    criar_usuario(client, "bia")
    ana, bia = id_do_cliente(client, "ana"), id_do_cliente(client, "bia")
    assert (
        client.post(f"/clientes/{ana}/mesclar", json={"cliente_id": bia}).status_code
        == 400
    )
    assert (
        client.post(f"/clientes/{ana}/mesclar", json={"cliente_id": ana}).status_code
        == 400
    )


def test_mesclar_junta_carrinhos(loja):
    client, produto_id = loja
    outro = criar_produto(client, nome="Cinto", preco=20, estoque=10)
    criar_usuario(client, "ana")
    client.post("/logout")
    login(client, "ana")
    client.post("/carrinho/add", params={"produto_id": produto_id})
    client.post("/carrinho/add", params={"produto_id": outro})
    client.post("/logout")
    login(client, "dono")
    ficha = nova_ficha(client, nome="Ana")
    with sessao_db() as session:
        carrinho = Carrinho(cliente_id=ficha)
        session.add(carrinho)
        session.commit()
        from openloja.models import CarrinhoProdutoLink

        session.add(
            CarrinhoProdutoLink(
                carrinho_id=carrinho.id, produto_id=produto_id, quantidade=2
            )
        )
        session.commit()

    client.post(
        f"/clientes/{ficha}/mesclar", json={"cliente_id": id_do_cliente(client, "ana")}
    )

    client.post("/logout")
    login(client, "ana")
    itens = {i["id"]: i["quantidade"] for i in client.get("/carrinho").json()["itens"]}
    assert itens == {produto_id: 3, outro: 1}


def test_trazer_vendas_presenciais_para_a_ficha(loja):
    client, produto_id = loja
    for nome in ("Dona Rosa", "dona rosa ", "Seu Zé"):
        client.post(
            "/reservas",
            json={
                "nome_comprador": nome,
                "itens": [{"produto_id": produto_id}],
                "concluir": True,
            },
        )
    ficha = nova_ficha(client, nome="Rosa Lima")
    pagina = client.get(f"/clientes/{ficha}").text
    # o nome parecido vem primeiro na lista
    assert pagina.index("Dona Rosa —") < pagina.index("Seu Zé —")

    resposta = client.post(
        f"/clientes/{ficha}/vendas-presenciais", json={"nome_comprador": "Dona Rosa"}
    )
    assert resposta.json() == {"vendas": 2}
    with sessao_db() as session:
        vendas = session.exec(select(Reserva).where(Reserva.cliente_id == ficha)).all()
        assert len(vendas) == 2 and all(v.nome_comprador is None for v in vendas)

    assert (
        client.post(
            f"/clientes/{ficha}/vendas-presenciais", json={"nome_comprador": "Ninguém"}
        ).status_code
        == 404
    )


# ---------------------------------------------------------------------
# Fiado e pagamentos
# ---------------------------------------------------------------------


def test_venda_paga_na_hora_gera_um_pagamento(loja):
    client, produto_id = loja
    reserva_id = venda(client, produto_id, nova_ficha(client))
    with sessao_db() as session:
        reserva = session.get(Reserva, reserva_id)
        assert [p.valor for p in reserva.pagamentos] == [100]
        assert reserva.em_aberto == 0


def test_fiado_e_pagamentos_depois(loja):
    client, produto_id = loja
    cliente_id = nova_ficha(client)
    reserva_id = venda(client, produto_id, cliente_id, pago=20)
    assert em_aberto(reserva_id) == 80

    pagina = client.get("/clientes").text
    assert "R$ 80,00" in pagina

    ontem = (date.today() - timedelta(days=1)).isoformat()
    resposta = client.post(
        f"/reservas/{reserva_id}/pagamentos", json={"valor": 50, "data": ontem}
    )
    assert resposta.json()["em_aberto"] == 30

    # não passa do que falta, nem no futuro, nem zero
    pagar = lambda **c: client.post(f"/reservas/{reserva_id}/pagamentos", json=c)  # noqa: E731
    assert pagar(valor=31).status_code == 400
    assert pagar(valor=0).status_code == 400
    amanha = (date.today() + timedelta(days=1)).isoformat()
    assert pagar(valor=10, data=amanha).status_code == 400

    assert pagar(valor=30).status_code == 200
    assert em_aberto(reserva_id) == 0

    # pagamento lançado por engano volta a ficar em aberto
    with sessao_db() as session:
        ultimo = session.get(Reserva, reserva_id).pagamentos[-1].id
    assert client.delete(f"/pagamentos/{ultimo}").status_code == 200
    assert em_aberto(reserva_id) == 30


def test_fiado_so_para_cliente_cadastrado(loja):
    client, produto_id = loja
    resposta = client.post(
        "/reservas",
        json={
            "nome_comprador": "Zé",
            "itens": [{"produto_id": produto_id}],
            "concluir": True,
            "valor_pago": 10,
        },
    )
    assert resposta.status_code == 400
    with sessao_db() as session:
        assert session.exec(select(Reserva)).first() is None  # nada salvo


def test_valor_pago_maior_que_a_venda_e_recusado(loja):
    client, produto_id = loja
    cliente_id = nova_ficha(client)
    reserva_id = client.post(
        "/reservas",
        json={"cliente_id": cliente_id, "itens": [{"produto_id": produto_id}]},
    ).json()["id"]
    resposta = client.put(f"/reservas/{reserva_id}/completar", json={"valor_pago": 101})
    assert resposta.status_code == 400
    resposta = client.put(f"/reservas/{reserva_id}/completar", json={"valor_pago": 0})
    assert resposta.status_code == 200
    assert em_aberto(reserva_id) == 100


def test_pendente_nao_recebe_pagamento(loja):
    client, produto_id = loja
    reserva_id = client.post(
        "/reservas",
        json={"cliente_id": nova_ficha(client), "itens": [{"produto_id": produto_id}]},
    ).json()["id"]
    assert (
        client.post(
            f"/reservas/{reserva_id}/pagamentos", json={"valor": 10}
        ).status_code
        == 400
    )


def test_ajustar_valor_de_venda_quitada_ajusta_o_pagamento(loja):
    client, produto_id = loja
    reserva_id = venda(client, produto_id, nova_ficha(client))
    client.put(f"/reservas/{reserva_id}/valor-efetivo", json={"valor_efetivo": 90})
    with sessao_db() as session:
        reserva = session.get(Reserva, reserva_id)
        assert reserva.valor_pago == 90 and reserva.em_aberto == 0


def test_ajustar_valor_de_fiado_muda_o_que_falta(loja):
    client, produto_id = loja
    reserva_id = venda(client, produto_id, nova_ficha(client), pago=40)
    client.put(f"/reservas/{reserva_id}/valor-efetivo", json={"valor_efetivo": 70})
    assert em_aberto(reserva_id) == 30
    # abaixo do que já foi pago não dá
    resposta = client.put(
        f"/reservas/{reserva_id}/valor-efetivo", json={"valor_efetivo": 30}
    )
    assert resposta.status_code == 400


def test_remover_venda_remove_os_pagamentos(loja):
    client, produto_id = loja
    reserva_id = venda(client, produto_id, nova_ficha(client), pago=40)
    client.delete(f"/reservas/{reserva_id}")
    with sessao_db() as session:
        assert session.exec(select(Pagamento)).all() == []


# ---------------------------------------------------------------------
# Estatísticas pelo que foi recebido
# ---------------------------------------------------------------------


def test_estatisticas_contam_o_recebido_no_dia(loja):
    client, produto_id = loja
    cliente_id = nova_ficha(client)
    reserva_id = venda(client, produto_id, cliente_id, pago=40)  # hoje: R$ 40
    mudar_data_da_venda(reserva_id, datetime(2026, 3, 10, 15, 0))
    client.post(
        f"/reservas/{reserva_id}/pagamentos", json={"valor": 60, "data": "2026-04-02"}
    )

    marco = client.get("/estatisticas/mes/2026/3").json()["resumo"]
    assert marco["receita"] == 40
    # lucro proporcional: 40% do lucro de R$ 40
    assert marco["lucro"] == 16
    abril = client.get("/estatisticas/mes/2026/4").json()
    assert abril["resumo"]["receita"] == 60
    assert abril["resumo"]["lucro"] == 24
    assert abril["dias"]["receita"][1] == 60

    dia = client.get("/estatisticas/dia/2026-04-02").json()
    assert dia["vendas"][0]["valor"] == 60
    assert dia["vendas"][0]["parcial"] is True
    assert dia["vendas"][0]["valor_venda"] == 100

    meses = {m["chave"]: m["receita"] for m in client.get("/estatisticas/meses").json()}
    assert meses["2026-03"] == 40 and meses["2026-04"] == 60


def test_home_mostra_quanto_falta_receber(loja):
    client, produto_id = loja
    venda(client, produto_id, nova_ficha(client), pago=25)
    pagina = client.get("/home").text
    assert "A receber (fiado)" in pagina and "R$ 75,00" in pagina


# ---------------------------------------------------------------------
# Migração
# ---------------------------------------------------------------------


def test_banco_antigo_ganha_fichas_e_pagamentos(tmp_path):
    caminho = tmp_path / "antigo.db"
    with sqlite3.connect(caminho) as conn:
        conn.executescript(
            """
            CREATE TABLE cliente (id INTEGER PRIMARY KEY, nome VARCHAR NOT NULL,
                                  senha VARCHAR NOT NULL);
            CREATE TABLE reserva (
                id INTEGER NOT NULL PRIMARY KEY,
                cliente_id INTEGER REFERENCES cliente (id),
                nome_comprador VARCHAR,
                valor FLOAT NOT NULL,
                concluida BOOLEAN NOT NULL,
                estoque_baixado BOOLEAN NOT NULL DEFAULT 0,
                valor_efetivo FLOAT,
                custo FLOAT,
                data_conclusao DATETIME
            );
            INSERT INTO cliente VALUES (1, 'joao', '123');
            INSERT INTO reserva VALUES (1, 1, NULL, 50.0, 1, 1, 45.0, NULL, '2026-01-10 12:00:00');
            INSERT INTO reserva VALUES (2, 1, NULL, 30.0, 0, 1, NULL, NULL, NULL);
            """
        )

    original = database.engine
    try:
        database.configure_engine(f"sqlite:///{caminho}")
        database.init_db()
        # uma venda fiado depois da atualização não ganha pagamento ao reiniciar
        with database.new_session() as session:
            session.add(
                Reserva(
                    cliente_id=1,
                    valor=80,
                    concluida=True,
                    estoque_baixado=True,
                    data_conclusao=datetime.now(),
                )
            )
            session.commit()
        database.init_db()

        with database.new_session() as session:
            cliente = session.get(Cliente, 1)
            assert (cliente.nome, cliente.usuario, cliente.telefone) == (
                "joao",
                "joao",
                "",
            )
            pagamentos = session.exec(select(Pagamento)).all()
            assert [(p.reserva_id, p.valor, p.data) for p in pagamentos] == [
                (1, 45.0, datetime(2026, 1, 10, 12, 0))
            ]
    finally:
        database.engine.dispose()
        database.engine = original
