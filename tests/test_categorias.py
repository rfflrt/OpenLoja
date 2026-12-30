"""Abas de categoria da vitrine."""

import re

from helpers import criar_produto, criar_usuario, login


def _categoria(client, produto_id, categoria):
    resposta = client.put(f"/produtos/{produto_id}", json={"categoria": categoria})
    assert resposta.status_code == 200


def _nomes(client, **params):
    html = client.get("/vitrine/produtos", params=params).json()["html"]
    return re.findall(r'class="product-title">([^<]+)<', html)


def test_vitrine_filtra_por_categoria(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    camiseta = criar_produto(client, nome="Camiseta")
    calca = criar_produto(client, nome="Calça")
    caneca = criar_produto(client, nome="Caneca")
    criar_produto(client, nome="Sem categoria")
    _categoria(client, camiseta, "roupas")
    _categoria(client, calca, " Roupas ")
    _categoria(client, caneca, "Cozinha")

    pagina = client.get("/homeCliente").text
    abas = re.findall(
        r'class="categoria-aba" data-categoria="([^"]*)" aria-pressed="\w+">([^<]+)<',
        pagina,
    )
    # "roupas" e " Roupas " são a mesma; em ordem alfabética, depois de Todos
    assert abas == [("", "Todos"), ("cozinha", "Cozinha"), ("roupas", "Roupas")]

    assert _nomes(client, categoria="roupas") == ["Calça", "Camiseta"]
    assert _nomes(client, categoria="Cozinha") == ["Caneca"]
    assert len(_nomes(client)) == 4
    # junto com a busca
    assert _nomes(client, categoria="roupas", busca="cam") == ["Camiseta"]


def test_uma_categoria_so_nao_mostra_abas(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    _categoria(client, criar_produto(client), "Roupas")
    criar_produto(client, nome="Outro")
    assert "categoria-aba" not in client.get("/homeCliente").text
