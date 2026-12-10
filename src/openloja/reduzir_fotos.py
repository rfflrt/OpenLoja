"""Reduz para 1600px as fotos de produtos enviadas antes do limite existir.

Fotos enviadas hoje já chegam reduzidas; as antigas continuam com o
tamanho original (fotos de celular têm ~4000px), o que deixa pesada a
foto grande da página do produto. Este comando roda uma vez e:

- reduz o arquivo original para no máximo 1600px (mesmo formato e nome,
  rotação do celular aplicada) e refaz a miniatura;
- não mexe em fotos que já são pequenas, nem em GIFs animados;
- pode ser rodado de novo sem problema (só pega o que ainda for grande).

Uso, no PC servidor (faz backup das imagens antes):
    scripts/reduzir_fotos.sh            # reduz
    scripts/reduzir_fotos.sh --simular  # só mostra o que seria reduzido
"""

import sys

from sqlmodel import select

from .config import settings
from .database import init_db, new_session
from .models import ProdutoImagem
from .services import miniaturas


def _mb(tamanho: int) -> str:
    if tamanho < 1024 * 1024:
        return f"{tamanho / 1024:.0f} KB"
    return f"{tamanho / 1024 / 1024:.1f} MB".replace(".", ",")


def reduzir(simular: bool = False) -> tuple[int, int, int]:
    """Devolve (fotos reduzidas, bytes antes, bytes depois)."""
    init_db()
    with new_session() as session:
        caminhos = sorted(set(session.exec(select(ProdutoImagem.caminho)).all()))

    reduzidas, antes, depois = 0, 0, 0
    for caminho in caminhos:
        arquivo = settings.upload_dir / caminho.removeprefix("images/")
        if not arquivo.exists() or not miniaturas.precisa_reduzir(caminho):
            continue

        tamanho = arquivo.stat().st_size
        antes += tamanho
        if simular:
            print(f"  reduziria {caminho} ({_mb(tamanho)})")
            depois += tamanho
        else:
            miniaturas.otimizar(caminho, reduzir_original=True)
            depois += arquivo.stat().st_size
            print(f"  {caminho}: {_mb(tamanho)} -> {_mb(arquivo.stat().st_size)}")
        reduzidas += 1

    return reduzidas, antes, depois


def main() -> None:
    simular = "--simular" in sys.argv[1:]
    reduzidas, antes, depois = reduzir(simular)

    if not reduzidas:
        print("Nenhuma foto maior que 1600px: nada a fazer.")
    elif simular:
        print(f"{reduzidas} foto(s) seriam reduzidas ({_mb(antes)} no total).")
    else:
        print(
            f"{reduzidas} foto(s) reduzidas: {_mb(antes)} -> {_mb(depois)} "
            f"(economia de {_mb(antes - depois)})."
        )


if __name__ == "__main__":
    main()
