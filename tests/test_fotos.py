"""Várias fotos por produto."""

import io
import sqlite3

from openloja import database
from openloja.config import settings

from helpers import criar_produto, criar_usuario, login, vendedor_logado


def png(nome="foto.png"):
    return ("imagens", (nome, io.BytesIO(b"\x89PNG-fake"), "image/png"))


def enviar(client, produto_id, *nomes):
    return client.post(f"/produtos/{produto_id}/imagens", files=[png(n) for n in nomes])


def arquivo(url):
    return settings.upload_dir / url.rsplit("/", 1)[1]


def test_envia_varias_fotos_e_a_primeira_e_a_principal(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)

    resposta = enviar(client, produto_id, "a.png", "b.png", "c.png")
    assert resposta.status_code == 200
    fotos = resposta.json()
    assert len(fotos) == 3
    assert [f["principal"] for f in fotos] == [True, False, False]
    assert all(arquivo(f["url"]).exists() for f in fotos)

    produto = client.get(f"/produtos/{produto_id}").json()
    assert produto["imagens"] == [f["url"] for f in fotos]
    assert f"/static/{produto['imagem']}" == fotos[0]["url"]


def test_fotos_com_o_mesmo_nome_nao_se_sobrescrevem(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)

    fotos = enviar(client, produto_id, "image.jpg", "image.jpg").json()
    assert fotos[0]["url"] != fotos[1]["url"]


def test_trocar_a_principal(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    a, b, c = enviar(client, produto_id, "a.png", "b.png", "c.png").json()

    fotos = client.put(f"/produtos/{produto_id}/imagens/{c['id']}/principal").json()
    assert [f["id"] for f in fotos] == [c["id"], a["id"], b["id"]]
    assert (
        f"/static/{client.get(f'/produtos/{produto_id}').json()['imagem']}"
        == (c["url"])
    )


def test_remover_foto_apaga_o_arquivo_e_atualiza_a_principal(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    a, b = enviar(client, produto_id, "a.png", "b.png").json()

    fotos = client.delete(f"/produtos/{produto_id}/imagens/{a['id']}").json()
    assert [f["id"] for f in fotos] == [b["id"]]
    assert not arquivo(a["url"]).exists()
    assert client.get(f"/produtos/{produto_id}").json()["imagem"] in b["url"]

    client.delete(f"/produtos/{produto_id}/imagens/{b['id']}")
    assert client.get(f"/produtos/{produto_id}").json()["imagem"] is None


def test_foto_de_outro_produto_retorna_404(client):
    vendedor_logado(client)
    p1 = criar_produto(client, nome="A")
    p2 = criar_produto(client, nome="B")
    (foto,) = enviar(client, p1, "a.png").json()

    assert client.delete(f"/produtos/{p2}/imagens/{foto['id']}").status_code == 404
    assert (
        client.put(f"/produtos/{p2}/imagens/{foto['id']}/principal").status_code == 404
    )


def test_limite_de_fotos(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    enviar(client, produto_id, *[f"{i}.png" for i in range(8)])

    resposta = enviar(client, produto_id, "x.png", "y.png", "z.png")
    assert resposta.status_code == 400
    assert len(client.get(f"/produtos/{produto_id}/imagens").json()) == 8


def test_formato_invalido_nao_salva_nenhuma(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)

    resposta = client.post(
        f"/produtos/{produto_id}/imagens",
        files=[png("ok.png"), ("imagens", ("x.html", io.BytesIO(b"<"), "text/html"))],
    )
    assert resposta.status_code == 400
    assert client.get(f"/produtos/{produto_id}/imagens").json() == []


def test_so_vendedor_gerencia_fotos(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    (foto,) = enviar(client, produto_id, "a.png").json()
    client.post("/logout")
    criar_usuario(client, "joao")
    login(client, "joao")

    assert enviar(client, produto_id, "b.png").status_code == 403
    assert (
        client.delete(f"/produtos/{produto_id}/imagens/{foto['id']}").status_code == 403
    )
    # ver as fotos é público
    assert len(client.get(f"/produtos/{produto_id}/imagens").json()) == 1


def test_remover_produto_apaga_as_fotos(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    fotos = enviar(client, produto_id, "a.png", "b.png").json()

    client.delete(f"/produtos/{produto_id}")
    assert not any(arquivo(f["url"]).exists() for f in fotos)


def test_rota_antiga_de_uma_foto_acrescenta(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    enviar(client, produto_id, "a.png")

    resposta = client.post(
        f"/produtos/{produto_id}/imagem",
        files={"imagem": ("b.png", io.BytesIO(b"x"), "image/png")},
    )
    assert resposta.status_code == 200
    assert len(client.get(f"/produtos/{produto_id}/imagens").json()) == 2


def test_editar_produto_nao_mexe_na_foto_principal(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    (foto,) = enviar(client, produto_id, "a.png").json()

    client.put(f"/produtos/{produto_id}", json={"imagem": "images/outra.png"})
    assert client.get(f"/produtos/{produto_id}").json()["imagem"] in foto["url"]


def test_paginas_mostram_a_galeria(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, nome="Caneca")
    a, b = enviar(client, produto_id, "a.png", "b.png").json()

    pagina = client.get(f"/product/{produto_id}").text
    assert 'id="galeria-produto"' in pagina
    assert a["url"] in pagina and b["url"] in pagina
    # vitrine: o card usa a principal
    assert a["url"] in client.get("/homeCliente").text


def test_banco_antigo_a_foto_unica_vira_a_primeira(tmp_path):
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
            INSERT INTO produto VALUES (1, 3, 'Caneca', 20, '', '', '', 'images/1_c.jpg');
            INSERT INTO produto VALUES (2, 3, 'Copo', 20, '', '', '', NULL);
            """
        )

    original = database.engine
    try:
        engine = database.configure_engine(f"sqlite:///{caminho}")
        database.init_db()
        database.init_db()  # idempotente

        with engine.connect() as conn:
            linhas = conn.exec_driver_sql(
                "SELECT produto_id, caminho, ordem FROM produtoimagem"
            ).all()
        assert [tuple(linha) for linha in linhas] == [(1, "images/1_c.jpg", 0)]
        engine.dispose()
    finally:
        database.engine = original


def test_estoque_mostra_a_foto_principal(client):
    vendedor_logado(client)
    com_foto = criar_produto(client, nome="Com foto")
    criar_produto(client, nome="Sem foto")
    a, _ = enviar(client, com_foto, "a.png", "b.png").json()

    pagina = client.get("/stock").text
    assert f'class="stock-thumb" src="{a["url"]}"' in pagina
    assert "stock-thumb-vazia" in pagina


def test_duplicar_copia_campos_atributos_e_fotos(client):
    vendedor_logado(client)
    origem = criar_produto(client, nome="Camiseta")
    client.put(
        f"/produtos/{origem}",
        json={"categoria": "Roupas", "descricao": "Algodão", "preco_custo": 10},
    )
    client.put(
        f"/produtos/{origem}/atributos",
        json=[
            {"atributo": "Cor", "valor": "Azul"},
            {"atributo": "Tamanho", "valor": "M"},
        ],
    )
    fotos_origem = enviar(client, origem, "a.png", "b.png").json()

    resposta = client.post(f"/produtos/{origem}/duplicar")
    assert resposta.status_code == 200
    copia = resposta.json()
    assert copia["id"] != origem
    assert copia["nome"] == "Camiseta (cópia)"
    assert copia["categoria"] == "Roupas"
    assert copia["descricao"] == "Algodão"
    assert copia["preco_custo"] == 10
    assert copia["atributos"] == [
        {"atributo": "Cor", "valor": "Azul"},
        {"atributo": "Tamanho", "valor": "M"},
    ]

    # fotos em arquivos próprios, na mesma ordem
    fotos_copia = client.get(f"/produtos/{copia['id']}/imagens").json()
    assert len(fotos_copia) == 2
    assert fotos_copia[0]["principal"]
    assert {f["url"] for f in fotos_copia}.isdisjoint(f["url"] for f in fotos_origem)
    assert [arquivo(f["url"]).read_bytes() for f in fotos_copia] == [
        arquivo(f["url"]).read_bytes() for f in fotos_origem
    ]

    # mudar a cópia (ex.: outra cor) não mexe no original
    client.put(
        f"/produtos/{copia['id']}/atributos",
        json=[
            {"atributo": "Cor", "valor": "Vermelho"},
            {"atributo": "Tamanho", "valor": "M"},
        ],
    )
    client.delete(f"/produtos/{copia['id']}")
    original = client.get(f"/produtos/{origem}").json()
    assert {"atributo": "Cor", "valor": "Azul"} in original["atributos"]
    assert all(arquivo(f["url"]).exists() for f in fotos_origem)


def test_duplicar_exige_vendedor_e_produto_existente(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    assert client.post("/produtos/999/duplicar").status_code == 404

    client.cookies.clear()
    assert client.post(f"/produtos/{produto_id}/duplicar").status_code in (401, 403)


def test_aviso_da_foto_vem_das_configuracoes(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    padrao = "O produto pode variar levemente da foto."

    # sem foto não há o que comparar
    assert padrao not in client.get(f"/product/{produto_id}").text

    enviar(client, produto_id, "a.png")
    assert padrao in client.get(f"/product/{produto_id}").text

    client.put("/loja", json={"aviso_foto": "Cores podem mudar na tela."})
    assert "Cores podem mudar na tela." in client.get(f"/product/{produto_id}").text
    assert "Cores podem mudar na tela." in client.get("/homeCliente").text

    client.put("/loja", json={"aviso_foto": ""})
    assert "product-detail-aviso" not in client.get(f"/product/{produto_id}").text
