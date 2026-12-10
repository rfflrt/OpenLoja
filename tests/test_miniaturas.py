"""Miniaturas e limite de tamanho das fotos dos produtos."""

import io

from PIL import Image

from openloja.config import settings
from openloja.services import miniaturas

from helpers import criar_produto, vendedor_logado


def jpeg(largura, altura, orientacao=None):
    imagem = Image.new("RGB", (largura, altura), (200, 80, 40))
    exif = Image.Exif()
    if orientacao:
        exif[0x0112] = orientacao
    dados = io.BytesIO()
    imagem.save(dados, "JPEG", exif=exif)
    return dados.getvalue()


def enviar(client, produto_id, conteudo, nome="foto.jpg"):
    resposta = client.post(
        f"/produtos/{produto_id}/imagens",
        files=[("imagens", (nome, io.BytesIO(conteudo), "image/jpeg"))],
    )
    assert resposta.status_code == 200
    return resposta.json()[-1]


def no_disco(url):
    return settings.upload_dir / url.removeprefix("/static/images/")


def test_foto_grande_e_reduzida_e_ganha_miniatura(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)

    foto = enviar(client, produto_id, jpeg(4000, 3000))

    with Image.open(no_disco(foto["url"])) as original:
        assert original.size == (1600, 1200)
    assert foto["miniatura"].endswith(".webp")
    with Image.open(no_disco(foto["miniatura"])) as mini:
        assert mini.format == "WEBP"
        assert mini.size == (600, 450)


def test_foto_pequena_nao_e_ampliada(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)

    foto = enviar(client, produto_id, jpeg(400, 300))

    with Image.open(no_disco(foto["url"])) as original:
        assert original.size == (400, 300)
    with Image.open(no_disco(foto["miniatura"])) as mini:
        assert mini.size == (400, 300)


def test_rotacao_do_celular_e_aplicada(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)

    # orientação 6 = foto tirada com o celular em pé
    foto = enviar(client, produto_id, jpeg(4000, 3000, orientacao=6))

    with Image.open(no_disco(foto["url"])) as original:
        assert original.size == (1200, 1600)
    with Image.open(no_disco(foto["miniatura"])) as mini:
        assert mini.size == (450, 600)


def test_paginas_e_carrinho_usam_a_miniatura(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    foto = enviar(client, produto_id, jpeg(2000, 2000))

    assert foto["miniatura"] in client.get("/homeCliente").text
    assert foto["miniatura"] in client.get("/stock").text
    produto = client.get(f"/produtos/{produto_id}").json()
    assert produto["imagens"] == [foto["url"]]
    assert produto["imagens_miniaturas"] == [foto["miniatura"]]
    assert f"/static/{produto['imagem_miniatura']}" == foto["miniatura"]


def test_arquivo_que_o_pillow_nao_le_fica_sem_miniatura(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)

    foto = enviar(client, produto_id, b"nao-e-imagem", nome="x.png")
    assert foto["miniatura"] == foto["url"]  # usa o original


def test_remover_foto_apaga_a_miniatura(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    foto = enviar(client, produto_id, jpeg(1000, 1000))
    assert no_disco(foto["miniatura"]).exists()

    client.delete(f"/produtos/{produto_id}/imagens/{foto['id']}")
    assert not no_disco(foto["miniatura"]).exists()


def test_fotos_antigas_ganham_miniatura_sem_mexer_no_original(client):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    original = settings.upload_dir / "antiga.jpg"
    original.write_bytes(jpeg(3000, 3000))

    miniaturas.gerar_faltando(["images/antiga.jpg"]).join()

    assert miniaturas.miniatura("images/antiga.jpg") == "images/miniaturas/antiga.webp"
    with Image.open(original) as foto:
        assert foto.size == (3000, 3000)
