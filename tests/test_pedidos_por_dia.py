"""Lista de Pedidos: separada pelo dia em que o pedido foi feito e filtrável
pela situação (pendente, fiado, concluída)."""

import sqlite3
from datetime import date, datetime, timedelta

from openloja import database
from openloja.models import Reserva
from openloja.services.reservas import rotulo_dia

from helpers import criar_produto, sessao_db, vendedor_logado


def pedido(client, produto_id, nome, **extra):
    corpo = {
        "nome_comprador": nome,
        "itens": [{"produto_id": produto_id, "quantidade": 1}],
        **extra,
    }
    if "cliente_id" in extra:
        corpo.pop("nome_comprador")
    resposta = client.post("/reservas", json=corpo)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()["id"]


def mudar_criacao(reserva_id, quando):
    with sessao_db() as session:
        reserva = session.get(Reserva, reserva_id)
        reserva.criada_em = quando
        session.add(reserva)
        session.commit()


def test_pedido_guarda_quando_foi_feito(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, estoque=10)
    antes = datetime.now()
    reserva_id = pedido(client, produto_id, "Ana")

    with sessao_db() as session:
        criada = session.get(Reserva, reserva_id).criada_em
    assert antes - timedelta(seconds=1) <= criada <= datetime.now()


def test_pedidos_separados_por_dia(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, estoque=10)
    antigo = pedido(client, produto_id, "Bruno")
    mudar_criacao(antigo, datetime(2025, 3, 4, 10, 30))
    ontem = pedido(client, produto_id, "Carla")
    mudar_criacao(ontem, datetime.now() - timedelta(days=1))
    pedido(client, produto_id, "Davi")
    pedido(client, produto_id, "Eva")

    pagina = client.get("/orders").text
    assert pagina.count('class="dia-sep"') == 3
    assert pagina.index(">Hoje<") < pagina.index("Eva") < pagina.index("Davi")
    assert pagina.index("Davi") < pagina.index(">Ontem<") < pagina.index("Carla")
    assert "terça, 4 de março de 2025" in pagina
    assert "10:30" in pagina


def test_rotulo_do_dia():
    hoje = date(2026, 12, 15)
    assert rotulo_dia(hoje, hoje) == "Hoje"
    assert rotulo_dia(date(2026, 12, 14), hoje) == "Ontem"
    assert rotulo_dia(date(2026, 12, 10), hoje) == "quinta, 10 de dezembro"
    assert rotulo_dia(date(2025, 12, 10), hoje) == "quarta, 10 de dezembro de 2025"
    assert rotulo_dia(None, hoje) == "Sem data"


def test_filtro_por_situacao(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, estoque=10)
    cliente_id = client.post("/clientes", json={"nome": "Fiadeira"}).json()["id"]
    pedido(client, produto_id, "Pendente Pedro")
    pedido(client, produto_id, "Quitado Quim", concluir=True)
    pedido(client, produto_id, "", cliente_id=cliente_id, concluir=True, valor_pago=0)

    def nomes(status):
        dados = client.get("/orders/linhas", params={"status": status}).json()
        return dados["total"], dados["html"]

    total, html = nomes("pendente")
    assert total == 1 and "Pendente Pedro" in html
    total, html = nomes("fiado")
    assert total == 1 and "Fiadeira" in html and "Fiado · falta" in html
    total, html = nomes("concluida")
    assert total == 1 and "Quitado Quim" in html
    assert nomes("")[0] == 3
    assert nomes("qualquer")[0] == 3  # filtro desconhecido: mostra todos
    # várias tags marcadas: pedidos de qualquer uma delas
    total, html = nomes("pendente,fiado")
    assert total == 2 and "Quitado Quim" not in html
    assert nomes("pendente,fiado,concluida")[0] == 3

    pagina = client.get("/orders", params={"status": "fiado"}).text
    assert "Fiadeira" in pagina and "Pendente Pedro" not in pagina
    assert 'value="fiado" checked' in pagina
    assert 'value="pendente" checked' not in pagina
    # as tags dos pedidos filtram ao clicar
    assert 'data-filtro="fiado"' in pagina


def test_migracao_usa_a_data_de_conclusao(tmp_path):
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
            INSERT INTO reserva VALUES
                (1, NULL, 'Ana', 50.0, 1, 1, NULL, NULL, '2026-01-10 14:00:00.000000');
            INSERT INTO reserva VALUES (2, NULL, 'Bia', 30.0, 0, 1, NULL, NULL, NULL);
            """
        )

    original = database.engine
    try:
        engine = database.configure_engine(f"sqlite:///{caminho}")
        database.init_db()
        database.init_db()  # idempotente

        with engine.connect() as conn:
            linhas = conn.exec_driver_sql(
                "SELECT id, criada_em FROM reserva ORDER BY id"
            ).all()
        assert [tuple(linha) for linha in linhas] == [
            (1, "2026-01-10 14:00:00.000000"),
            (2, None),
        ]
        engine.dispose()
    finally:
        database.engine = original


def test_login_e_cadastro_enviam_com_enter():
    """Os campos ficam num <form> com botão submit: Enter envia, e o Tab
    depois da senha cai no botão principal (vem antes do outro no HTML)."""
    from pathlib import Path

    pasta = Path(__file__).parents[1] / "src/openloja/templates"
    for nome, acao in (
        ("login.html", "login()"),
        ("createAccount.html", "criarconta()"),
    ):
        html = (pasta / nome).read_text()
        assert f'onsubmit="event.preventDefault(); {acao}"' in html
        assert html.index('type="submit" id="enviar"') < html.index(
            'id="botao_criarconta"'
        )


def test_venda_retroativa_entra_no_dia_dela(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, estoque=10)
    dia = date.today() - timedelta(days=3)
    pedido(client, produto_id, "Hoje Henrique")
    reserva_id = pedido(
        client, produto_id, "Antes Ana", concluir=True, data=dia.isoformat()
    )

    with sessao_db() as session:
        reserva = session.get(Reserva, reserva_id)
        assert reserva.criada_em == datetime.combine(dia, datetime.min.time()).replace(
            hour=12
        )
        assert reserva.data_conclusao == reserva.criada_em
        assert [p.data for p in reserva.pagamentos] == [reserva.criada_em]

    # criada depois, mas aparece depois da de hoje, no dia em que aconteceu
    pagina = client.get("/orders").text
    assert pagina.index("Hoje Henrique") < pagina.index("Antes Ana")
    assert pagina.count('class="dia-sep"') == 2


def test_venda_retroativa_pendente_e_data_de_hoje(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, estoque=10)
    ontem = date.today() - timedelta(days=1)
    pendente = pedido(client, produto_id, "Ana", data=ontem.isoformat())
    hoje = pedido(client, produto_id, "Bia", data=date.today().isoformat())

    with sessao_db() as session:
        assert session.get(Reserva, pendente).criada_em.date() == ontem
        assert session.get(Reserva, pendente).data_conclusao is None
        # hoje: guarda o horário real, não meio-dia
        assert session.get(Reserva, hoje).criada_em.date() == date.today()


def test_venda_retroativa_nao_aceita_futuro(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, estoque=10)
    amanha = (date.today() + timedelta(days=1)).isoformat()
    resposta = client.post(
        "/reservas",
        json={
            "nome_comprador": "Ana",
            "itens": [{"produto_id": produto_id, "quantidade": 1}],
            "data": amanha,
        },
    )
    assert resposta.status_code == 400
    assert client.get("/orders/linhas").json()["total"] == 0


def test_filtro_por_periodo(client):
    vendedor_logado(client)
    produto_id = criar_produto(client, estoque=10)
    hoje = date.today()
    for nome, dias in (("Recente Rui", 0), ("Meio Mara", 5), ("Velho Vito", 20)):
        reserva_id = pedido(client, produto_id, nome)
        mudar_criacao(
            reserva_id,
            datetime.combine(hoje - timedelta(days=dias), datetime.min.time()).replace(
                hour=23, minute=59
            ),
        )

    def periodo(**params):
        dados = client.get("/orders/linhas", params=params).json()
        return dados["total"], dados["html"]

    total, html = periodo(de=(hoje - timedelta(days=7)).isoformat())
    assert total == 2 and "Velho Vito" not in html
    # "até" inclui o dia inteiro
    total, html = periodo(ate=(hoje - timedelta(days=5)).isoformat())
    assert total == 2 and "Recente Rui" not in html
    dia = (hoje - timedelta(days=5)).isoformat()
    total, html = periodo(de=dia, ate=dia)
    assert total == 1 and "Meio Mara" in html
    # combina com a situação e ignora datas inválidas
    assert periodo(de=dia, ate=dia, status="concluida")[0] == 0
    assert periodo(de="ontem")[0] == 3

    pagina = client.get("/orders", params={"de": dia, "ate": dia}).text
    assert "Meio Mara" in pagina and "Recente Rui" not in pagina
    assert f'value="{dia}"' in pagina
