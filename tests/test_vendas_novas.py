"""Pedido feito no site: bolinha em "Vendas" até o vendedor abrir a página."""

from helpers import criar_produto, criar_usuario, login


def pedido_do_site(client, produto_id):
    client.post("/logout")
    criar_usuario(client, "joao")
    login(client, "joao")
    client.post("/carrinho/add", params={"produto_id": produto_id, "quantidade": 1})
    assert client.post("/checkout").status_code == 200
    client.post("/logout")
    login(client, "dono")


def test_pedido_do_site_acende_a_bolinha_ate_abrir_vendas(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Bolsa", estoque=10)
    # venda lançada pelo vendedor não acende a bolinha
    client.post(
        "/reservas",
        json={
            "nome_comprador": "Ana",
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
        },
    )
    assert client.get("/orders/novas").json() == {"novas": 0}

    pedido_do_site(client, produto_id)

    assert client.get("/orders/novas").json() == {"novas": 1}
    home = client.get("/home").text
    assert 'id="bolinha-novas"  title="Pedidos novos do site">1<' in home

    # ao abrir Vendas o pedido aparece destacado uma vez e a bolinha some
    vendas = client.get("/orders").text
    assert vendas.count('class="tag tag-novo"') == 1
    assert ">Site<" in vendas
    assert client.get("/orders/novas").json() == {"novas": 0}
    assert 'class="tag tag-novo"' not in client.get("/orders").text
    assert ">Site<" in client.get("/orders").text


def test_contagem_de_novas_exige_vendedor(client):
    assert client.get("/orders/novas").status_code == 401
