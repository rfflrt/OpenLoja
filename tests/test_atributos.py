"""Atributos dos produtos (Cor: Azul...) e filtros da vitrine."""

import re
import threading

from sqlmodel import select

from openloja import database
from openloja.models import Atributo, ProdutoAtributo

from helpers import criar_produto, criar_usuario, login, vendedor_logado


def _definir(client, produto_id, *pares):
    return client.put(
        f"/produtos/{produto_id}/atributos",
        json=[{"atributo": a, "valor": v} for a, v in pares],
    )


def test_produto_recebe_atributos_com_varios_valores(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, nome="Camiseta")

    resposta = _definir(
        client,
        produto_id,
        ("Cor", "Azul"),
        ("Material", "Algodão"),
        ("Cor", "Branco"),
    )
    assert resposta.status_code == 200
    esperado = [
        {"atributo": "Cor", "valor": "Azul"},
        {"atributo": "Cor", "valor": "Branco"},
        {"atributo": "Material", "valor": "Algodão"},
    ]
    assert resposta.json() == esperado
    assert client.get(f"/produtos/{produto_id}").json()["atributos"] == esperado


def test_atributos_e_valores_existentes_sao_reaproveitados(client):
    vendedor_logado(client)
    a = criar_produto(client, nome="A")
    b = criar_produto(client, nome="B")
    _definir(client, a, ("Cor", "Azul"))

    # mesma coisa escrita de outro jeito: vira o atributo e o valor já existentes
    resposta = _definir(
        client, b, ("  cor ", "AZUL"), ("COR", "azul"), ("Tamanho", "P")
    )
    assert resposta.json() == [
        {"atributo": "Cor", "valor": "Azul"},
        {"atributo": "Tamanho", "valor": "P"},
    ]

    assert client.get("/atributos").json() == [
        {"id": 1, "nome": "Cor", "valores": ["Azul"]},
        {"id": 2, "nome": "Tamanho", "valores": ["P"]},
    ]


def test_atributo_sem_produtos_some(client):
    vendedor_logado(client)
    a = criar_produto(client, nome="A")
    b = criar_produto(client, nome="B")
    _definir(client, a, ("Cor", "Azul"), ("Modelo", "Regata"))
    _definir(client, b, ("Modelo", "Polo"))

    _definir(client, a, ("Cor", "Verde"))
    assert [x["nome"] for x in client.get("/atributos").json()] == ["Cor", "Modelo"]

    client.delete(f"/produtos/{b}")
    assert client.get("/atributos").json() == [
        {"id": 1, "nome": "Cor", "valores": ["Verde"]}
    ]


def test_atributo_ou_valor_vazio_e_recusado(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    _definir(client, produto_id, ("Cor", "Azul"))

    assert _definir(client, produto_id, ("Cor", "  ")).status_code == 400
    assert _definir(client, produto_id, ("", "Azul")).status_code == 400
    assert _definir(client, produto_id, ("Cor", "x" * 61)).status_code == 400
    # nada mudou
    assert client.get(f"/produtos/{produto_id}").json()["atributos"] == [
        {"atributo": "Cor", "valor": "Azul"}
    ]


def test_so_o_vendedor_edita_atributos(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    client.post("/logout")

    assert _definir(client, produto_id, ("Cor", "Azul")).status_code == 401
    assert client.get("/atributos").status_code == 401

    criar_usuario(client, "cliente")
    login(client, "cliente")
    assert _definir(client, produto_id, ("Cor", "Azul")).status_code == 403


def test_produto_inexistente(client):
    vendedor_logado(client)
    assert _definir(client, 999, ("Cor", "Azul")).status_code == 404


def test_vitrine_filtra_por_atributo(client):
    vendedor_logado(client)
    a = criar_produto(client, nome="Camiseta Azul")
    b = criar_produto(client, nome="Camiseta Vermelha")
    _definir(client, a, ("Cor", "Azul"), ("Material", "Algodão"))
    _definir(client, b, ("Cor", "Vermelho"), ("Cor", "azul claro"))

    pagina = client.get("/homeCliente").text

    botoes = re.findall(r'aria-controls="filtro-(\d+)">\s*([^<]+?)\s*<', pagina)
    assert botoes == [("1", "Cor"), ("2", "Material")]
    opcoes = re.findall(
        r'<input type="checkbox" data-atributo="(\d+)" value="([^"]+)">\s*([^<]+?)\s*<',
        pagina,
    )
    assert opcoes == [
        ("1", "1:azul", "Azul"),
        ("1", "1:azul claro", "Azul claro"),
        ("1", "1:vermelho", "Vermelho"),
        ("2", "2:algodão", "Algodão"),
    ]

    def nomes(**params):
        html = client.get("/vitrine/produtos", params=params).json()["html"]
        return re.findall(r'class="product-title">([^<]+)<', html)

    # sem vendas: ordem alfabética
    assert nomes() == ["Camiseta Azul", "Camiseta Vermelha"]
    # um valor: só quem tem
    assert nomes(filtro=["1:azul"]) == ["Camiseta Azul"]
    # valores do mesmo atributo: um ou outro
    assert nomes(filtro=["1:azul", "1:vermelho"]) == [
        "Camiseta Azul",
        "Camiseta Vermelha",
    ]
    # atributos diferentes: os dois
    assert nomes(filtro=["1:vermelho", "2:algodão"]) == []
    # filtro junto com a busca (que também acha valores de atributo)
    assert nomes(filtro=["1:azul", "1:vermelho"], busca="algodao") == ["Camiseta Azul"]


def test_vitrine_sem_atributos_nao_mostra_filtros(client):
    vendedor_logado(client)
    criar_produto(client)
    assert "tag-filters" not in client.get("/homeCliente").text


def test_pagina_do_produto_mostra_atributos(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, nome="Camiseta")
    _definir(client, produto_id, ("Cor", "Azul"), ("Cor", "Branco"))

    pagina = client.get(f"/product/{produto_id}").text
    assert "<dt>Cor</dt><dd>Azul, Branco</dd>" in pagina


def test_busca_do_estoque_acha_valor_de_atributo(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, nome="Camiseta")
    criar_produto(client, nome="Caneca")
    _definir(client, produto_id, ("Material", "Algodão"))

    dados = client.get("/stock/linhas", params={"busca": "algodao"}).json()
    assert dados["total"] == 1
    assert "Camiseta" in dados["html"]


def test_salvamentos_simultaneos_nao_duplicam_atributos(client):
    """Duplo clique em "Salvar": vários PUTs iguais ao mesmo tempo."""
    vendedor_logado(client)
    produto_id = criar_produto(client)
    _definir(client, produto_id, ("Cor", "Azul"))

    pares = [{"atributo": "Cor", "valor": "Azul"}, {"atributo": "Estilo", "valor": "X"}]
    respostas = []

    def salvar():
        respostas.append(
            client.put(f"/produtos/{produto_id}/atributos", json=pares).status_code
        )

    for _ in range(5):
        threads = [threading.Thread(target=salvar) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    assert set(respostas) == {200}
    with database.new_session() as session:
        assert len(session.exec(select(ProdutoAtributo)).all()) == 2
        assert len(session.exec(select(Atributo)).all()) == 2


def test_duplicados_antigos_sao_juntados_ao_iniciar(client):
    vendedor_logado(client)
    a = criar_produto(client, nome="A")
    b = criar_produto(client, nome="B")
    with database.new_session() as session:
        cor, cor2 = Atributo(nome="Cor"), Atributo(nome="cor")
        session.add_all([cor, cor2])
        session.flush()
        session.add_all(
            [
                ProdutoAtributo(produto_id=a, atributo_id=cor.id, valor="Azul"),
                ProdutoAtributo(produto_id=a, atributo_id=cor.id, valor="Azul"),
                ProdutoAtributo(produto_id=a, atributo_id=cor2.id, valor="azul"),
                ProdutoAtributo(produto_id=b, atributo_id=cor2.id, valor="Verde"),
            ]
        )
        session.commit()

    database.init_db()

    assert client.get(f"/produtos/{a}").json()["atributos"] == [
        {"atributo": "Cor", "valor": "Azul"}
    ]
    assert client.get(f"/produtos/{b}").json()["atributos"] == [
        {"atributo": "Cor", "valor": "Verde"}
    ]
    assert [x["nome"] for x in client.get("/atributos").json()] == ["Cor"]


def test_vitrine_abre_com_os_filtros_da_url(client):
    vendedor_logado(client)
    a = criar_produto(client, nome="Camiseta Azul")
    b = criar_produto(client, nome="Camiseta Vermelha")
    _definir(client, a, ("Cor", "Azul"))
    _definir(client, b, ("Cor", "Vermelho"))

    pagina = client.get("/homeCliente", params={"filtro": ["1:azul"]}).text
    assert 'value="1:azul" checked' in pagina
    assert 'value="1:vermelho">' in pagina
    assert ">Camiseta Azul<" in pagina and ">Camiseta Vermelha<" not in pagina
