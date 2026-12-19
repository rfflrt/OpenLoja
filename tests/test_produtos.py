"""Produtos, avaliações e páginas públicas."""

import re

from helpers import criar_produto, criar_usuario, login


# ---------------------------------------------------------------------
# Produtos
# ---------------------------------------------------------------------


def test_crud_produtos(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    produto_id = criar_produto(client, nome="Camiseta", preco=50, estoque=10)

    resposta = client.get(f"/produtos/{produto_id}")
    assert resposta.status_code == 200
    assert resposta.json()["nome"] == "Camiseta"

    resposta = client.put(f"/produtos/{produto_id}", json={"nome": "Camiseta Azul"})
    assert resposta.status_code == 200
    assert resposta.json()["nome"] == "Camiseta Azul"

    resposta = client.delete(f"/produtos/{produto_id}")
    assert resposta.status_code == 200

    resposta = client.get(f"/produtos/{produto_id}")
    assert resposta.status_code == 404


def test_criar_produto_sem_login_falha(client):
    resposta = client.post(
        "/produtos",
        json={"nome": "Camiseta", "preco": 50, "quantidade_em_estoque": 10},
    )
    assert resposta.status_code == 401


def test_buscar_produto_inexistente_retorna_404(client):
    resposta = client.get("/produtos/9999")
    assert resposta.status_code == 404


# ---------------------------------------------------------------------
# Avaliações
# ---------------------------------------------------------------------


def test_criar_avaliacao_com_nota_minima_valida(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        f"/produtos/{produto_id}/avaliacoes",
        json={"nota": 0, "texto": "Nota minima"},
    )
    assert resposta.status_code == 200
    assert resposta.json()["nota"] == 0


def test_criar_avaliacao_com_nota_maxima_valida(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        f"/produtos/{produto_id}/avaliacoes",
        json={"nota": 5, "texto": "Nota maxima"},
    )
    assert resposta.status_code == 200
    assert resposta.json()["nota"] == 5


# ---------------------------------------------------------------------
# Avaliações (continuação)
# ---------------------------------------------------------------------


def test_criar_avaliacao_sem_nota_falha_validacao(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        f"/produtos/{produto_id}/avaliacoes",
        json={"texto": "Faltou a nota"},
    )
    assert resposta.status_code == 422


def test_criar_avaliacao_sem_texto_falha_validacao(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        f"/produtos/{produto_id}/avaliacoes",
        json={"nota": 4},
    )
    assert resposta.status_code == 422


def test_criar_avaliacao_com_nota_nao_numerica_falha_validacao(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        f"/produtos/{produto_id}/avaliacoes",
        json={"nota": "cinco", "texto": "Nota invalida"},
    )
    assert resposta.status_code == 422


def test_avaliacoes_de_produtos_diferentes_nao_se_misturam(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_a = criar_produto(client, nome="Produto A", preco=10)
    produto_b = criar_produto(client, nome="Produto B", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")
    client.post(
        f"/produtos/{produto_a}/avaliacoes",
        json={"nota": 5, "texto": "Sobre o produto A"},
    )
    client.post(
        f"/produtos/{produto_b}/avaliacoes",
        json={"nota": 1, "texto": "Sobre o produto B"},
    )

    avaliacoes_a = client.get(f"/produtos/{produto_a}/avaliacoes").json()
    avaliacoes_b = client.get(f"/produtos/{produto_b}/avaliacoes").json()

    assert len(avaliacoes_a) == 1
    assert avaliacoes_a[0]["texto"] == "Sobre o produto A"

    assert len(avaliacoes_b) == 1
    assert avaliacoes_b[0]["texto"] == "Sobre o produto B"


def test_criar_avaliacao_registra_dia_mes_ano_horario(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        f"/produtos/{produto_id}/avaliacoes",
        json={"nota": 3, "texto": "Ok"},
    )
    dados = resposta.json()
    assert isinstance(dados["dia"], int)
    assert 1 <= dados["mes"] <= 12
    assert dados["ano"] >= 2024
    assert isinstance(dados["horario"], int)


# ---------------------------------------------------------------------
# get_optional_user (via /homeCliente e /product/{id})
# ---------------------------------------------------------------------


def test_home_cliente_acessivel_sem_login(client):
    resposta = client.get("/homeCliente")
    assert resposta.status_code == 200


def test_home_cliente_acessivel_logado_como_cliente(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.get("/homeCliente")
    assert resposta.status_code == 200


def test_home_cliente_acessivel_logado_como_vendedor(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    resposta = client.get("/homeCliente")
    assert resposta.status_code == 200


def test_pagina_produto_acessivel_sem_login(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    resposta = client.get(f"/product/{produto_id}")
    assert resposta.status_code == 200


def test_pagina_produto_acessivel_logado_como_cliente(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)
    client.post("/logout")

    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.get(f"/product/{produto_id}")
    assert resposta.status_code == 200


def test_pagina_produto_acessivel_logado_como_vendedor(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca", preco=20)

    resposta = client.get(f"/product/{produto_id}")
    assert resposta.status_code == 200


def test_pagina_produto_inexistente_retorna_404_mesmo_sem_login(client):
    resposta = client.get("/product/9999")
    assert resposta.status_code == 404


def test_pagina_produto_inexistente_retorna_404_mesmo_logado(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    resposta = client.get("/product/9999")
    assert resposta.status_code == 404


def test_preco_aceita_centavos(client):
    criar_usuario(client, "dono")
    login(client, "dono")

    produto_id = criar_produto(client, nome="Bala", preco=0.1, estoque=10)
    assert client.get(f"/produtos/{produto_id}").json()["preco"] == 0.1

    resposta = client.put(f"/produtos/{produto_id}", json={"preco": 10.5})
    assert resposta.status_code == 200
    assert resposta.json()["preco"] == 10.5
    assert "R$ 10,50" in client.get("/homeCliente").text
    assert "R$ 10,50" in client.get(f"/product/{produto_id}").text

    client.put(f"/produtos/{produto_id}", json={"preco": 0.1})
    resposta = client.post(
        "/reservas",
        json={
            "nome_comprador": "Ana",
            "itens": [{"produto_id": produto_id, "quantidade": 3}],
        },
    )
    assert resposta.json()["valor"] == 0.3  # sem 0.30000000000000004


def test_pagina_do_produto_esgotado_mostra_descricao(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Camiseta", estoque=0)
    client.put(
        f"/produtos/{produto_id}",
        json={"categoria": "Roupas", "descricao": "Algodão"},
    )

    pagina = client.get(f"/product/{produto_id}").text
    assert "Esgotado" in pagina
    assert "Algodão" in pagina
    assert "Roupas" in pagina


def test_estoque_mostra_situacao_de_cada_produto(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    # estoque baixo = 2 unidades ou menos
    for nome, estoque in (("A", 3), ("B", 2), ("C", 1), ("D", 0)):
        criar_produto(client, nome=nome, estoque=estoque)

    pagina = client.get("/stock").text
    assert pagina.count('class="status status-ok">Em estoque') == 1
    assert pagina.count('class="status status-baixo">Estoque baixo') == 2
    assert pagina.count('class="status status-esgotado">Esgotado') == 1

    produtos = {p["nome"]: p["id"] for p in client.get("/produtos").json()}
    assert "Em estoque" in client.get(f"/product/{produtos['A']}").text
    assert "Estoque baixo" in client.get(f"/product/{produtos['B']}").text


# ---------------------------------------------------------------------
# Estoque paginado
# ---------------------------------------------------------------------


def _vendedor_com_produtos(client, quantidade):
    criar_usuario(client, "dono")
    login(client, "dono")
    for i in range(quantidade):
        criar_produto(client, nome=f"Produto {i:02d}")


def test_estoque_mostra_a_primeira_pagina_e_carrega_o_resto(client):
    _vendedor_com_produtos(client, 35)

    # mais novos primeiro: a primeira página vai do 34 ao 05
    pagina = client.get("/stock").text
    assert pagina.count("data-custo=") == 30  # um por linha
    assert "30 de 35 produtos" in pagina
    assert pagina.index("Produto 34") < pagina.index("Produto 33")
    assert "Produto 05" in pagina and "Produto 04" not in pagina

    resto = client.get("/stock/linhas", params={"inicio": 30}).json()
    assert resto["quantidade"] == 5
    assert resto["total"] == 35
    assert "Produto 04" in resto["html"] and "Produto 00" in resto["html"]


def test_busca_do_estoque_procura_em_todos_os_produtos(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post(
        "/produtos",
        json={
            "nome": "Café Especial",
            "categoria": "Bebidas",
            "descricao": "Grãos torrados na fazenda",
            "preco": 30,
            "quantidade_em_estoque": 3,
        },
    )
    for i in range(35):
        criar_produto(client, nome=f"Produto {i:02d}")

    # o café é o mais antigo: fica fora da primeira página
    assert "Café Especial" not in client.get("/stock").text

    for busca in ("cafe", "CAFÉ", "bebidas", "cafe especial", "graos torrados"):
        dados = client.get("/stock/linhas", params={"busca": busca}).json()
        assert dados["total"] == 1, busca
        assert "Café Especial" in dados["html"]

    assert client.get("/stock/linhas", params={"busca": "xyz"}).json()["total"] == 0


def test_estoque_filtra_por_situacao(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    # estoque baixo = 2 unidades ou menos
    for nome, estoque in (("Alfa", 3), ("Beta", 2), ("Gama", 1), ("Delta", 0)):
        criar_produto(client, nome=nome, estoque=estoque)

    def nomes(**params):
        dados = client.get("/stock/linhas", params=params).json()
        return {n for n in ("Alfa", "Beta", "Gama", "Delta") if n in dados["html"]}

    assert nomes(situacao="esgotado") == {"Delta"}
    assert nomes(situacao="baixo") == {"Beta", "Gama"}
    assert nomes(situacao="disponivel") == {"Alfa"}
    assert nomes(situacao="outra") == {"Alfa", "Beta", "Gama", "Delta"}
    # combina com a busca
    assert nomes(situacao="baixo", busca="gama") == {"Gama"}

    # o filtro vem no endereço: a página já abre filtrada, com a tag marcada,
    # e o subtítulo continua contando todos os produtos
    pagina = client.get("/stock", params={"situacao": "baixo"}).text
    assert "2 de 2 produtos" in pagina
    assert "4 produtos" in pagina
    assert 'value="baixo" checked' in pagina
    assert "Alfa" not in pagina and "Delta" not in pagina


def test_linhas_do_estoque_exigem_vendedor(client):
    assert client.get("/stock/linhas").status_code == 401


def test_vitrine_em_ordem_alfabetica_e_carrega_o_resto(client):
    _vendedor_com_produtos(client, 30)
    client.post("/logout")

    pagina = client.get("/homeCliente").text
    assert pagina.count('class="product-card"') == 24
    assert 'data-total="30"' in pagina
    assert pagina.index("Produto 00") < pagina.index("Produto 01")
    assert "Produto 23" in pagina and "Produto 24" not in pagina

    resto = client.get("/vitrine/produtos", params={"inicio": 24}).json()
    assert resto["quantidade"] == 6
    assert resto["total"] == 30
    assert "Produto 24" in resto["html"] and "Produto 29" in resto["html"]


def test_vitrine_mostra_os_mais_vendidos_primeiro(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    ids = {
        nome: criar_produto(client, nome=nome, estoque=10)
        for nome in ("Bolsa", "Anel", "Colar", "Brinco", "Óculos")
    }

    def vender(nome, quantidade, concluir=True):
        client.post(
            "/reservas",
            json={
                "nome_comprador": "Maria",
                "itens": [{"produto_id": ids[nome], "quantidade": quantidade}],
                "concluir": concluir,
            },
        )

    vender("Colar", 3)
    vender("Brinco", 1)
    vender("Óculos", 1)
    vender("Anel", 5, concluir=False)  # pendente não conta

    html = client.get("/vitrine/produtos").json()["html"]
    nomes = re.findall(r'class="product-title">([^<]+)<', html)
    # vendas primeiro; empate e sem vendas em ordem alfabética (sem acento)
    assert nomes == ["Colar", "Brinco", "Óculos", "Anel", "Bolsa"]


def test_busca_da_vitrine_procura_em_todos_os_produtos(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    client.post(
        "/produtos",
        json={
            "nome": "Xícara",
            "descricao": "Feita à mão",
            "categoria": "Cozinha",
            "preco": 30,
            "quantidade_em_estoque": 3,
        },
    )
    for i in range(30):
        criar_produto(client, nome=f"Produto {i:02d}")
    client.post("/logout")

    # a xícara é a última em ordem alfabética: fica fora da primeira página
    assert "Xícara" not in client.get("/homeCliente").text

    for busca in ("xicara", "COZINHA", "feita a mao"):
        dados = client.get("/vitrine/produtos", params={"busca": busca}).json()
        assert dados["total"] == 1, busca
        assert "Xícara" in dados["html"]

    assert client.get("/vitrine/produtos", params={"busca": "xyz"}).json()["total"] == 0


def test_pagina_do_produto_usa_o_mesmo_modal_do_estoque(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca")

    pagina = client.get(f"/product/{produto_id}").text
    assert 'class="produto-form"' in pagina
    assert 'id="modal-fotos"' in pagina
    assert "produtoModal.js" in pagina


def test_produto_com_valores_invalidos_e_recusado(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    base = {"nome": "Caneca", "preco": 10, "quantidade_em_estoque": 1}

    for campo, valor in (
        ("nome", "   "),
        ("preco", -1),
        ("quantidade_em_estoque", -1),
        ("preco_custo", -1),
    ):
        resposta = client.post("/produtos", json={**base, campo: valor})
        assert resposta.status_code == 400, campo

    produto_id = criar_produto(client, nome="Caneca")
    for campo, valor in (("nome", ""), ("preco", -1), ("quantidade_em_estoque", -5)):
        resposta = client.put(f"/produtos/{produto_id}", json={campo: valor})
        assert resposta.status_code == 400, campo

    # nome com espaços sobrando é salvo sem eles
    resposta = client.put(f"/produtos/{produto_id}", json={"nome": "  Xícara  "})
    assert resposta.json()["nome"] == "Xícara"


def test_pagina_do_produto_so_mostra_acoes_para_o_vendedor(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Caneca")
    assert 'id="edit-product-btn"' in client.get(f"/product/{produto_id}").text

    client.post("/logout")
    pagina = client.get(f"/product/{produto_id}").text
    assert 'id="edit-product-btn"' not in pagina
    assert 'id="product-modal"' not in pagina
    assert "produtoModal.js" not in pagina
    assert 'href="/homeCliente"' in pagina


def test_vitrine_mostra_esgotados_no_fim_com_tag(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    ids = {
        nome: criar_produto(client, nome=nome, estoque=estoque)
        for nome, estoque in (("Anel", 0), ("Bolsa", 5), ("Colar", 3), ("Brinco", 0))
    }
    # o Colar vende e esgota: mesmo sendo o mais vendido, vai para o fim
    client.post(
        "/reservas",
        json={
            "nome_comprador": "Maria",
            "itens": [{"produto_id": ids["Colar"], "quantidade": 3}],
            "concluir": True,
        },
    )
    client.post("/logout")

    html = client.get("/vitrine/produtos").json()["html"]
    nomes = re.findall(r'class="product-title">([^<]+)<', html)
    assert nomes == ["Bolsa", "Colar", "Anel", "Brinco"]

    cards = re.findall(r'<article class="product-card( esgotado)?">', html)
    assert cards == ["", " esgotado", " esgotado", " esgotado"]
    assert html.count(">Esgotado</span>") == 3
    # esgotado não tem o botão de adicionar ao carrinho
    assert html.count('class="buy-btn"') == 1


def test_carrinho_recusa_produto_esgotado(client):
    criar_usuario(client, "dono")
    login(client, "dono")
    produto_id = criar_produto(client, nome="Anel", estoque=0)
    client.post("/logout")
    criar_usuario(client, "joao")
    login(client, "joao")

    resposta = client.post(
        "/carrinho/add", params={"produto_id": produto_id, "quantidade": 1}
    )
    assert resposta.status_code == 400
    assert client.get("/carrinho").json()["itens"] == []
