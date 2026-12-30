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


def test_valores_dos_filtros_levam_suas_categorias(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    camiseta = criar_produto(client, nome="Camiseta")
    caneca = criar_produto(client, nome="Caneca")
    avulso = criar_produto(client, nome="Avulso")
    _categoria(client, camiseta, "Roupas")
    _categoria(client, caneca, "Cozinha")
    for produto_id, pares in [
        (camiseta, [("Cor", "Azul"), ("Material", "Algodão")]),
        (caneca, [("Cor", "azul"), ("Cor", "Branco")]),
        (avulso, [("Cor", "Verde")]),
    ]:
        resposta = client.put(
            f"/produtos/{produto_id}/atributos",
            json=[{"atributo": a, "valor": v} for a, v in pares],
        )
        assert resposta.status_code == 200

    pagina = client.get("/homeCliente").text
    opcoes = re.findall(
        r"data-categorias='([^']*)'>\s*<input [^>]*value=\"([^\"]+)\"", pagina
    )
    assert opcoes == [
        ('["cozinha", "roupas"]', "1:azul"),
        ('["cozinha"]', "1:branco"),
        # produto sem categoria: o valor só aparece em Todos
        ("[]", "1:verde"),
        ('["roupas"]', "2:algodão"),
    ]
