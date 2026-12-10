"""Preço de custo dos produtos e lucro nas estatísticas."""

import sqlite3
from datetime import datetime

import pytest
from sqlalchemy import inspect

from openloja import database
from openloja.models import Reserva
from openloja.services.estatisticas import (
    custo_por_venda,
    resumo_home,
    vendas_concluidas,
)

from helpers import criar_usuario, login, sessao_db, vendedor_logado


def criar_produto_com_custo(client, preco=100, custo=60, estoque=50):
    resposta = client.post(
        "/produtos",
        json={
            "nome": "Mochila",
            "preco": preco,
            "preco_custo": custo,
            "quantidade_em_estoque": estoque,
        },
    )
    assert resposta.status_code == 200
    return resposta.json()["id"]


def vender(client, produto_id, quantidade=1, valor_efetivo=None):
    corpo = {
        "nome_comprador": "Maria",
        "itens": [{"produto_id": produto_id, "quantidade": quantidade}],
        "concluir": True,
    }
    if valor_efetivo is not None:
        corpo["valor_efetivo"] = valor_efetivo
    resposta = client.post("/reservas", json=corpo)
    assert resposta.status_code == 200
    return resposta.json()["id"]


@pytest.fixture
def vendedor(client):
    vendedor_logado(client)
    return client


# ---------------------------------------------------------------------
# Privacidade do preço de custo
# ---------------------------------------------------------------------


def test_vendedor_ve_o_preco_de_custo(vendedor):
    produto_id = criar_produto_com_custo(vendedor)

    assert vendedor.get(f"/produtos/{produto_id}").json()["preco_custo"] == 60
    assert vendedor.get("/produtos").json()[0]["preco_custo"] == 60


def test_preco_de_custo_nao_aparece_para_clientes(vendedor):
    produto_id = criar_produto_com_custo(vendedor)
    vendedor.post("/logout")

    # visitante sem login
    assert "preco_custo" not in vendedor.get(f"/produtos/{produto_id}").json()
    assert "preco_custo" not in vendedor.get("/produtos").json()[0]
    assert 'id="modal-custo"' not in vendedor.get(f"/product/{produto_id}").text

    # cliente logado
    criar_usuario(vendedor, "joao")
    login(vendedor, "joao")
    assert "preco_custo" not in vendedor.get(f"/produtos/{produto_id}").json()
    assert "preco_custo" not in vendedor.get("/produtos").json()[0]
    assert 'id="modal-custo"' not in vendedor.get(f"/product/{produto_id}").text


def test_pagina_do_produto_mostra_custo_ao_vendedor(vendedor):
    produto_id = criar_produto_com_custo(vendedor)
    assert 'id="modal-custo"' in vendedor.get(f"/product/{produto_id}").text


def test_preco_de_custo_negativo_e_rejeitado(vendedor):
    resposta = vendedor.post(
        "/produtos",
        json={"nome": "X", "preco": 10, "preco_custo": -1, "quantidade_em_estoque": 1},
    )
    assert resposta.status_code == 400

    produto_id = criar_produto_com_custo(vendedor)
    resposta = vendedor.put(f"/produtos/{produto_id}", json={"preco_custo": -5})
    assert resposta.status_code == 400


def test_editar_sem_informar_custo_mantem_o_custo(vendedor):
    produto_id = criar_produto_com_custo(vendedor)
    vendedor.put(f"/produtos/{produto_id}", json={"nome": "Mochila Azul"})
    assert vendedor.get(f"/produtos/{produto_id}").json()["preco_custo"] == 60


# ---------------------------------------------------------------------
# Lucro
# ---------------------------------------------------------------------


def test_lucro_usa_o_valor_efetivo_e_o_custo(vendedor):
    produto_id = criar_produto_com_custo(vendedor, preco=100, custo=60)
    vender(vendedor, produto_id, quantidade=2)  # 200 - 120 = 80
    vender(vendedor, produto_id, valor_efetivo=90)  # desconto: 90 - 60 = 30

    agora = datetime.now()
    mes = vendedor.get(f"/estatisticas/mes/{agora.year}/{agora.month}").json()
    assert mes["resumo"]["receita"] == 290
    assert mes["resumo"]["lucro"] == 110
    # lucro sobre o custo: 110 / (60 * 3) = 61,1%
    assert mes["resumo"]["margem"] == pytest.approx(61.1)
    assert mes["dias"]["lucro"][agora.day - 1] == 110

    meses = vendedor.get("/estatisticas/meses").json()
    assert meses[-1]["lucro"] == 110

    dia = vendedor.get(f"/estatisticas/dia/{agora.date().isoformat()}").json()
    assert sorted(v["lucro"] for v in dia["vendas"]) == [30, 80]

    padroes = vendedor.get("/estatisticas/padroes").json()
    assert sum(padroes["dias_semana"]["lucro"]) == 110
    assert sum(padroes["horas"]["lucro"]) == 110


def test_mudar_o_custo_nao_altera_vendas_passadas(vendedor):
    produto_id = criar_produto_com_custo(vendedor, preco=100, custo=60)
    vender(vendedor, produto_id)

    vendedor.put(f"/produtos/{produto_id}", json={"preco_custo": 90})
    vender(vendedor, produto_id)

    agora = datetime.now()
    mes = vendedor.get(f"/estatisticas/mes/{agora.year}/{agora.month}").json()
    assert mes["resumo"]["lucro"] == 40 + 10


def test_lucro_continua_apos_remover_o_produto(vendedor):
    produto_id = criar_produto_com_custo(vendedor, preco=100, custo=60)
    vender(vendedor, produto_id)
    vendedor.delete(f"/produtos/{produto_id}")

    agora = datetime.now()
    mes = vendedor.get(f"/estatisticas/mes/{agora.year}/{agora.month}").json()
    assert mes["resumo"]["lucro"] == 40


def test_venda_antiga_sem_custo_gravado_usa_o_custo_atual(vendedor):
    produto_id = criar_produto_com_custo(vendedor, preco=100, custo=60)
    reserva_id = vender(vendedor, produto_id)

    with sessao_db() as session:
        reserva = session.get(Reserva, reserva_id)
        reserva.custo = None
        session.add(reserva)
        session.commit()

        assert custo_por_venda(session, vendas_concluidas(session)) == {reserva_id: 60}


def test_reserva_do_cliente_nao_expoe_custo(vendedor):
    produto_id = criar_produto_com_custo(vendedor)
    vendedor.post("/logout")
    criar_usuario(vendedor, "joao")
    login(vendedor, "joao")

    resposta = vendedor.post(
        "/reservas", json={"itens": [{"produto_id": produto_id, "quantidade": 1}]}
    )
    assert resposta.status_code == 200
    assert "custo" not in resposta.json()


# ---------------------------------------------------------------------
# Migração
# ---------------------------------------------------------------------


def test_banco_antigo_ganha_colunas_de_custo(tmp_path):
    caminho = tmp_path / "antigo.db"
    with sqlite3.connect(caminho) as conn:
        conn.executescript(
            """
            CREATE TABLE produto (
                id INTEGER PRIMARY KEY, quantidade_em_estoque INTEGER NOT NULL,
                nome VARCHAR NOT NULL, preco INTEGER NOT NULL,
                descricao VARCHAR NOT NULL, categoria VARCHAR NOT NULL,
                tag VARCHAR NOT NULL, imagem VARCHAR
            );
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
                data_conclusao DATETIME
            );
            INSERT INTO produto VALUES (1, 3, 'Caneca', 20, '', '', '', NULL);
            """
        )

    original = database.engine
    try:
        engine = database.configure_engine(f"sqlite:///{caminho}")
        database.init_db()
        database.init_db()  # idempotente

        inspetor = inspect(engine)
        assert "preco_custo" in {c["name"] for c in inspetor.get_columns("produto")}
        assert "custo" in {c["name"] for c in inspetor.get_columns("reserva")}
        with engine.connect() as conn:
            custo = conn.exec_driver_sql("SELECT preco_custo FROM produto").scalar_one()
        assert custo == 0
        engine.dispose()
    finally:
        database.engine = original


def test_home_mostra_lucro_de_hoje_e_do_mes(vendedor):
    produto_id = criar_produto_com_custo(vendedor, preco=100, custo=60)
    vender(vendedor, produto_id)  # hoje: 100 - 60 = 40
    ontem = vender(vendedor, produto_id, quantidade=2)  # 200 - 120 = 80

    agora = datetime.now()
    with sessao_db() as session:
        reserva = session.get(Reserva, ontem)
        # outro dia do mesmo mês (ou o próprio dia 1, se hoje for dia 1)
        reserva.data_conclusao = agora.replace(day=1 if agora.day > 1 else 2)
        session.add(reserva)
        session.commit()

    with sessao_db() as session:
        resumo = resumo_home(session, agora)
    assert resumo["lucro_hoje"] == 40
    assert resumo["lucro_mensal"] == 120

    pagina = vendedor.get("/home").text
    assert "Lucro de Hoje" in pagina
    assert "Lucro do Mês" in pagina
    assert "R$ 120,00" in pagina


def test_custo_do_estoque_na_home_e_nas_estatisticas(vendedor):
    criar_produto_com_custo(vendedor, preco=100, custo=60, estoque=3)
    criar_produto_com_custo(vendedor, preco=50.5, custo=20.25, estoque=2)
    # valor: 300 + 101 = 401; custo: 180 + 40,50 = 220,50; lucro: 180,50

    home = vendedor.get("/home").text
    assert "Custo do Estoque" in home
    assert "R$ 220,50" in home
    assert "Lucro potencial de R$ 180,50" in home

    estatisticas = vendedor.get("/statistics").text
    assert "Custo do estoque" in estatisticas
    assert "R$ 401,00" in estatisticas
    assert "R$ 220,50" in estatisticas
    # lucro sobre o custo: 180,50 / 220,50 = 81,9%
    assert "R$ 180,50 · 81,9% sobre o custo" in estatisticas


def test_sem_custo_cadastrado_nao_ha_porcentagem(vendedor):
    produto_id = criar_produto_com_custo(vendedor, preco=100, custo=0, estoque=5)
    vender(vendedor, produto_id)

    agora = datetime.now()
    mes = vendedor.get(f"/estatisticas/mes/{agora.year}/{agora.month}").json()
    assert mes["resumo"]["lucro"] == 100
    assert mes["resumo"]["margem"] is None
    assert "sobre o custo" not in vendedor.get("/statistics").text
