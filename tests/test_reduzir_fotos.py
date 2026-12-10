"""Redução única das fotos antigas (python -m openloja.reduzir_fotos)."""

import io

from PIL import Image

from openloja import reduzir_fotos
from openloja.config import settings
from openloja.database import new_session
from openloja.models import ProdutoImagem
from openloja.services import miniaturas

from helpers import criar_produto, vendedor_logado


def foto_antiga(nome, largura, altura):
    """Simula uma foto enviada antes do limite: grava sem reduzir."""
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    dados = io.BytesIO()
    Image.new("RGB", (largura, altura), (10, 120, 200)).save(dados, "JPEG")
    (settings.upload_dir / nome).write_bytes(dados.getvalue())
    return f"images/{nome}"


def test_reduz_so_as_fotos_grandes(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    grande = foto_antiga("grande.jpg", 4000, 3000)
    pequena = foto_antiga("pequena.jpg", 800, 600)
    with new_session() as session:
        for ordem, caminho in enumerate((grande, pequena)):
            session.add(
                ProdutoImagem(produto_id=produto_id, caminho=caminho, ordem=ordem)
            )
        session.commit()

    # simular não altera nada
    assert reduzir_fotos.reduzir(simular=True)[0] == 1
    with Image.open(settings.upload_dir / "grande.jpg") as imagem:
        assert imagem.size == (4000, 3000)

    reduzidas, antes, depois = reduzir_fotos.reduzir()
    assert reduzidas == 1
    assert depois < antes
    with Image.open(settings.upload_dir / "grande.jpg") as imagem:
        assert imagem.size == (1600, 1200)
    with Image.open(settings.upload_dir / "pequena.jpg") as imagem:
        assert imagem.size == (800, 600)
    assert miniaturas.miniatura(grande) == "images/miniaturas/grande.webp"

    # rodar de novo não faz nada
    assert reduzir_fotos.reduzir()[0] == 0


def test_foto_que_sumiu_do_disco_e_ignorada(client):
    vendedor_logado(client)
    produto_id = criar_produto(client)
    with new_session() as session:
        session.add(ProdutoImagem(produto_id=produto_id, caminho="images/sumiu.jpg"))
        session.commit()

    assert reduzir_fotos.reduzir()[0] == 0
