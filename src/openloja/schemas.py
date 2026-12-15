"""Modelos de entrada/saída da API (não são tabelas)."""

from datetime import date

from sqlmodel import Field, SQLModel


class Usuario(SQLModel):
    nome: str
    senha: str


class UsuarioPublico(SQLModel):
    id: int | None
    nome: str


class ReservaItemInput(SQLModel):
    produto_id: int
    quantidade: int = Field(default=1, ge=1)


class ClienteDados(SQLModel):
    """Ficha do cliente preenchida pelo vendedor."""

    nome: str = Field(max_length=120)
    telefone: str = Field(default="", max_length=40)
    observacoes: str = Field(default="", max_length=2000)


class ReservaCreate(SQLModel):
    # vendedor: informe cliente_id OU nome_comprador (venda presencial)
    cliente_id: int | None = None
    nome_comprador: str | None = None
    # vendedor: cadastra o comprador na hora (cria a ficha e liga a venda)
    novo_cliente: ClienteDados | None = None
    itens: list[ReservaItemInput] = []
    # efetiva a venda na hora (desconta estoque), comum em vendas presenciais
    concluir: bool = False
    valor_efetivo: float | None = None
    # com "concluir": quanto foi pago na hora (None = tudo; menos = fiado)
    valor_pago: float | None = None
    # valor da venda quando não há itens (só vendedor); ignorado com itens
    valor: float | None = None
    # custo dessa venda sem itens (opcional; o lucro desconta)
    custo: float | None = None
    # venda retroativa (só vendedor): o dia em que aconteceu. Vale para o
    # pedido e, com "concluir", para a conclusão e o pagamento feito na hora.
    data: date | None = None


class ReservaUpdate(SQLModel):
    cliente_id: int | None = None
    nome_comprador: str | None = None
    novo_cliente: ClienteDados | None = None
    itens: list[ReservaItemInput] | None = None
    # obrigatório ao deixar a reserva sem itens; ignorado com itens
    valor: float | None = None
    custo: float | None = None


class ValorEfetivoUpdate(SQLModel):
    valor_efetivo: float | None = None
    # "Ajustar venda": corrige o custo de uma venda concluída (o lucro muda)
    custo: float | None = None
    # ao concluir: quanto foi pago na hora (None = tudo; menos = fiado)
    valor_pago: float | None = None


class PagamentoCreate(SQLModel):
    valor: float
    # dia em que o dinheiro entrou (hoje se omitido)
    data: date | None = None


class MesclarClientes(SQLModel):
    # a outra ficha, que some depois de ter tudo passado para esta
    cliente_id: int


class VendasPresenciais(SQLModel):
    # nome digitado nas vendas presenciais que passam para a ficha
    nome_comprador: str


class AvaliacaoCreate(SQLModel):
    nota: int
    texto: str


class CarrinhoItem(SQLModel):
    produto_id: int
    quantidade: int = Field(default=1, ge=1)


class AtributoValor(SQLModel):
    """Um atributo do produto com um valor (ex.: Cor = Azul)."""

    atributo: str
    valor: str
