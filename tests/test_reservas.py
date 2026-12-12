"""Reservas, estoque e página de pedidos."""

from sqlmodel import delete

from openloja.models import Cliente, Produto

from helpers import criar_produto, criar_usuario, id_do_cliente, login, sessao_db


# ---------------------------------------------------------------------
# Reservas / estoque
# ---------------------------------------------------------------------


def test_cliente_cria_reserva_para_si_mesmo(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, estoque=5)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        "/reservas",
        json={"itens": [{"produto_id": produto_id, "quantidade": 2}]},
    )
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["valor"] == 200
    assert dados["concluida"] is False


def test_reserva_sem_itens_falha(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post("/reservas", json={"itens": []})
    assert resposta.status_code == 400


def test_concluir_reserva_reduz_estoque(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, estoque=5)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 3}],
        },
    )
    reserva_id = resposta.json()["id"]

    resposta = client.put(f"/reservas/{reserva_id}/completar", json={})
    assert resposta.status_code == 200
    assert resposta.json()["concluida"] is True

    resposta_produto = client.get(f"/produtos/{produto_id}")
    assert resposta_produto.json()["quantidade_em_estoque"] == 2


def test_reserva_sem_estoque_suficiente_falha(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, estoque=1)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 5}],
        },
    )
    assert resposta.status_code == 400
    assert client.get("/reservas").json() == []
    assert client.get(f"/produtos/{produto_id}").json()["quantidade_em_estoque"] == 1


def test_deletar_reserva_concluida_repoe_estoque(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, estoque=5)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 3}],
        },
    )
    reserva_id = resposta.json()["id"]
    client.put(f"/reservas/{reserva_id}/completar", json={})

    resposta = client.delete(f"/reservas/{reserva_id}")
    assert resposta.status_code == 200

    resposta_produto = client.get(f"/produtos/{produto_id}")
    assert resposta_produto.json()["quantidade_em_estoque"] == 5


# ---------------------------------------------------------------------
# GET /reservas/{id} — buscar_reserva
# ---------------------------------------------------------------------


def test_buscar_reserva_exige_login(client):
    resposta = client.get("/reservas/1")
    assert resposta.status_code == 401


def test_cliente_nao_busca_reserva_pela_rota_de_admin(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.get("/reservas/1")
    assert resposta.status_code == 403


def test_buscar_reserva_inexistente_retorna_404(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    resposta = client.get("/reservas/9999")
    assert resposta.status_code == 404


def test_buscar_reserva_com_sucesso(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 2}],
        },
    )
    reserva_id = resposta.json()["id"]

    resposta = client.get(f"/reservas/{reserva_id}")
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["id"] == reserva_id
    assert dados["cliente_id"] == cliente_id
    assert dados["valor"] == 40


# ---------------------------------------------------------------------
# PUT /reservas/{id} — editar_reserva
# ---------------------------------------------------------------------


def test_editar_reserva_exige_login(client):
    resposta = client.put("/reservas/1", json={})
    assert resposta.status_code == 401


def test_cliente_nao_edita_reserva(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.put("/reservas/1", json={})
    assert resposta.status_code == 403


def test_editar_reserva_inexistente_retorna_404(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    resposta = client.put("/reservas/9999", json={})
    assert resposta.status_code == 404


def test_editar_reserva_ja_concluida_falha(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )
    reserva_id = resposta.json()["id"]
    client.put(f"/reservas/{reserva_id}/completar", json={})

    resposta = client.put(
        f"/reservas/{reserva_id}",
        json={"itens": [{"produto_id": produto_id, "quantidade": 2}]},
    )
    assert resposta.status_code == 400


def test_editar_reserva_com_cliente_inexistente_falha(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )
    reserva_id = resposta.json()["id"]

    resposta = client.put(f"/reservas/{reserva_id}", json={"cliente_id": 9999})
    assert resposta.status_code == 404


def test_editar_reserva_troca_cliente_com_sucesso(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    criar_usuario(client, "maria")
    cliente_joao = id_do_cliente(client, "joao")
    cliente_maria = id_do_cliente(client, "maria")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_joao,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )
    reserva_id = resposta.json()["id"]

    resposta = client.put(f"/reservas/{reserva_id}", json={"cliente_id": cliente_maria})
    assert resposta.status_code == 200
    assert resposta.json()["cliente_id"] == cliente_maria


def test_editar_reserva_com_itens_vazios_falha(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )
    reserva_id = resposta.json()["id"]

    resposta = client.put(f"/reservas/{reserva_id}", json={"itens": []})
    assert resposta.status_code == 400


def test_editar_reserva_com_produto_inexistente_falha(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )
    reserva_id = resposta.json()["id"]

    resposta = client.put(
        f"/reservas/{reserva_id}",
        json={"itens": [{"produto_id": 9999, "quantidade": 1}]},
    )
    assert resposta.status_code == 404


def test_editar_reserva_substitui_itens_e_recalcula_valor(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_a = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    produto_b = criar_produto(client, nome="Copo", preco=15, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_a, "quantidade": 2}],
        },
    )
    reserva_id = resposta.json()["id"]
    assert resposta.json()["valor"] == 40

    resposta = client.put(
        f"/reservas/{reserva_id}",
        json={"itens": [{"produto_id": produto_b, "quantidade": 3}]},
    )
    assert resposta.status_code == 200
    assert resposta.json()["valor"] == 45


def test_editar_reserva_sem_alteracoes_retorna_reserva_inalterada(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    resposta = client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )
    reserva_id = resposta.json()["id"]

    resposta = client.put(f"/reservas/{reserva_id}", json={})
    assert resposta.status_code == 200
    assert resposta.json()["valor"] == 20
    assert resposta.json()["cliente_id"] == cliente_id


# ---------------------------------------------------------------------
# GET /orders
# ---------------------------------------------------------------------


def test_orders_exige_login(client):
    resposta = client.get("/orders")
    assert resposta.status_code == 401


def test_cliente_nao_acessa_orders(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.get("/orders")
    assert resposta.status_code == 403


def test_orders_sem_reservas_retorna_pagina_vazia(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    resposta = client.get("/orders")
    assert resposta.status_code == 200


def test_orders_retorna_itens_da_reserva(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca Especial", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 2}],
        },
    )

    resposta = client.get("/orders")
    assert resposta.status_code == 200
    assert "Caneca Especial" in resposta.text
    assert "joao" in resposta.text


def test_orders_ignora_item_cujo_produto_foi_removido(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )

    with sessao_db() as session:
        session.exec(delete(Produto).where(Produto.id == produto_id))
        session.commit()

    resposta = client.get("/orders")
    assert resposta.status_code == 200
    assert "Caneca" not in resposta.text


def test_orders_mostra_traco_quando_cliente_foi_removido(client):
    # cobre o branch "r.cliente.nome if r.cliente else '—'"
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    criar_usuario(client, "joao")
    cliente_id = id_do_cliente(client, "joao")

    client.post(
        "/reservas",
        json={
            "cliente_id": cliente_id,
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )

    with sessao_db() as session:
        session.exec(delete(Cliente).where(Cliente.id == cliente_id))
        session.commit()

    resposta = client.get("/orders")
    assert resposta.status_code == 200
    assert "—" in resposta.text


# ---------------------------------------------------------------------
# Venda sem itens
# ---------------------------------------------------------------------


def test_vendedor_registra_venda_sem_itens(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    resposta = client.post(
        "/reservas",
        json={"nome_comprador": "Ana", "itens": [], "valor": 25.5, "concluir": True},
    )
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["valor"] == 25.5
    assert dados["valor_efetivo"] == 25.5
    assert dados["concluida"] is True

    # sem custo conhecido, o lucro é o valor inteiro
    dia = client.get(f"/estatisticas/dia/{dados['data_conclusao'][:10]}").json()
    assert dia["vendas"][0]["itens"] == []
    assert dia["vendas"][0]["lucro"] == 25.5


def test_venda_sem_itens_pendente_e_efetivada_depois(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    reserva_id = client.post(
        "/reservas", json={"nome_comprador": "Ana", "valor": 40}
    ).json()["id"]
    resposta = client.put(f"/reservas/{reserva_id}/completar", json={})
    assert resposta.status_code == 200
    assert resposta.json()["valor_efetivo"] == 40


def test_venda_sem_itens_exige_valor(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    for corpo in (
        {"nome_comprador": "Ana", "itens": []},
        {"nome_comprador": "Ana", "itens": [], "valor": 0},
        {"nome_comprador": "Ana", "itens": [], "valor": -5},
    ):
        assert client.post("/reservas", json=corpo).status_code == 400


def test_venda_sem_itens_com_custo_desconta_do_lucro(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    resposta = client.post(
        "/reservas",
        json={"nome_comprador": "Ana", "valor": 25, "custo": 10, "concluir": True},
    )
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["custo"] == 10

    dia = client.get(f"/estatisticas/dia/{dados['data_conclusao'][:10]}").json()
    assert dia["vendas"][0]["lucro"] == 15
    mes = client.get(
        f"/estatisticas/mes/{dados['data_conclusao'][:4]}/"
        f"{int(dados['data_conclusao'][5:7])}"
    ).json()
    assert mes["resumo"]["lucro"] == 15


def test_custo_da_venda_sem_itens_fica_ate_efetivar(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    reserva_id = client.post(
        "/reservas", json={"nome_comprador": "Ana", "valor": 40, "custo": 12.5}
    ).json()["id"]
    # aparece no pedido, para o modal de edição
    assert 'data-custo="12.5"' in client.get("/orders").text

    # editar mudando o custo, e depois efetivar pelo botão
    client.put(f"/reservas/{reserva_id}", json={"itens": [], "valor": 40, "custo": 15})
    resposta = client.put(f"/reservas/{reserva_id}/completar", json={})
    assert resposta.status_code == 200
    assert resposta.json()["custo"] == 15


def test_custo_da_venda_sem_itens_e_trocado_pelo_dos_produtos(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)
    client.put(
        f"/produtos/{produto_id}",
        json={
            "nome": "Caneca",
            "preco": 20,
            "preco_custo": 8,
            "quantidade_em_estoque": 10,
        },
    )

    reserva_id = client.post(
        "/reservas", json={"nome_comprador": "Ana", "valor": 40, "custo": 30}
    ).json()["id"]
    client.put(
        f"/reservas/{reserva_id}",
        json={"itens": [{"produto_id": produto_id, "quantidade": 2}]},
    )
    resposta = client.put(f"/reservas/{reserva_id}/completar", json={})
    assert resposta.json()["custo"] == 16


def test_ajustar_custo_de_venda_concluida(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    dados = client.post(
        "/reservas",
        json={"nome_comprador": "Ana", "valor": 50, "custo": 10, "concluir": True},
    ).json()
    reserva_id, dia = dados["id"], dados["data_conclusao"][:10]
    assert 'data-valor-final="50.0"' in client.get("/orders").text

    # só o custo
    resposta = client.put(f"/reservas/{reserva_id}/valor-efetivo", json={"custo": 20})
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["custo"] == 20
    assert resposta.json()["valor_efetivo"] == 50
    assert client.get(f"/estatisticas/dia/{dia}").json()["vendas"][0]["lucro"] == 30

    # valor e custo juntos
    client.put(
        f"/reservas/{reserva_id}/valor-efetivo",
        json={"valor_efetivo": 45, "custo": 5},
    )
    venda = client.get(f"/estatisticas/dia/{dia}").json()["vendas"][0]
    assert venda["valor"] == 45 and venda["lucro"] == 40


def test_ajustar_venda_valida_custo(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    reserva_id = client.post(
        "/reservas", json={"nome_comprador": "Ana", "valor": 50}
    ).json()["id"]
    url = f"/reservas/{reserva_id}/valor-efetivo"
    # pendente não ajusta; nada informado ou custo negativo também não
    assert client.put(url, json={"custo": 5}).status_code == 400
    client.put(f"/reservas/{reserva_id}/completar", json={})
    assert client.put(url, json={}).status_code == 400
    assert client.put(url, json={"custo": -1}).status_code == 400
    assert client.put(url, json={"custo": 0}).status_code == 200


def test_custo_negativo_e_recusado(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    corpo = {"nome_comprador": "Ana", "valor": 10, "custo": -1}
    assert client.post("/reservas", json=corpo).status_code == 400


def test_cliente_nao_cria_reserva_sem_itens_mesmo_com_valor(client):
    criar_usuario(client, "dono")
    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post("/reservas", json={"itens": [], "valor": 10})
    assert resposta.status_code == 400


def test_editar_reserva_para_sem_itens_devolve_estoque(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20, estoque=10)

    reserva_id = client.post(
        "/reservas",
        json={
            "nome_comprador": "Ana",
            "itens": [{"produto_id": produto_id, "quantidade": 3}],
        },
    ).json()["id"]
    assert client.get(f"/produtos/{produto_id}").json()["quantidade_em_estoque"] == 7

    resposta = client.put(f"/reservas/{reserva_id}", json={"itens": [], "valor": 15})
    assert resposta.status_code == 200
    assert resposta.json()["valor"] == 15
    assert client.get(f"/produtos/{produto_id}").json()["quantidade_em_estoque"] == 10


def test_pagina_de_pedidos_tem_busca_de_produtos_sem_custo(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post(
        "/produtos",
        json={
            "nome": "Café </script>",
            "preco": 12,
            "preco_custo": 7,
            "quantidade_em_estoque": 4,
        },
    )

    pagina = client.get("/orders").text
    assert 'id="modal-produto-busca"' in pagina
    assert 'id="produtos-data"' in pagina
    assert "preco_custo" not in pagina
    # nome com </script> não fecha a tag do JSON
    assert "Café </script>" not in pagina
