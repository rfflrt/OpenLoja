"""Tabelas do banco de dados (SQLModel)."""

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, text
from sqlmodel import Field, Relationship, SQLModel

CLIENTE_ID_FK = "cliente.id"
PRODUTO_ID_FK = "produto.id"


class Vendedor(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    nome: str
    senha: str  # hash (ver security.py)


class Cliente(SQLModel, table=True):
    """Ficha do cliente. O login no site é opcional: o vendedor cadastra
    clientes sem conta, e quem cria conta no site também vira uma ficha.
    Duas fichas da mesma pessoa podem ser mescladas (ver services/clientes.py).
    """

    id: int | None = Field(default=None, primary_key=True)

    # nome mostrado nas telas (o vendedor pode mudar)
    nome: str
    # login no site; None = cliente cadastrado pelo vendedor, sem conta
    usuario: str | None = Field(default=None, unique=True)
    senha: str = Field(default="")  # hash (ver security.py); "" = sem conta

    telefone: str = Field(default="", sa_column_kwargs={"server_default": ""})
    # anotações do vendedor (o cliente não vê)
    observacoes: str = Field(default="", sa_column_kwargs={"server_default": ""})

    reservas: list["Reserva"] = Relationship(back_populates="cliente")
    avaliacoes: list["Avaliacao"] = Relationship(back_populates="cliente")
    carrinho: Optional["Carrinho"] = Relationship(back_populates="cliente")


class ReservaProdutoLink(SQLModel, table=True):
    reserva_id: int | None = Field(
        default=None, foreign_key="reserva.id", primary_key=True
    )
    produto_id: int | None = Field(
        default=None, foreign_key=PRODUTO_ID_FK, primary_key=True
    )

    quantidade: int = Field(default=1)


class Produto(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    quantidade_em_estoque: int
    nome: str
    preco: float
    # preço de custo: só o vendedor vê (nunca exposto à vitrine/clientes)
    preco_custo: float = Field(
        default=0.0, sa_column_kwargs={"server_default": text("0")}
    )

    descricao: str = Field(default="")
    categoria: str = Field(default="")
    # foto principal (a primeira de `imagens`), usada na vitrine e no carrinho
    imagem: str | None = Field(default=None)

    imagens: list["ProdutoImagem"] = Relationship(
        back_populates="produto",
        sa_relationship_kwargs={
            "order_by": "ProdutoImagem.ordem",
            "cascade": "all, delete-orphan",
        },
    )
    # atributos com valor (Cor: Azul, Material: Algodão), usados nos filtros
    # da vitrine. Um produto pode ter vários valores do mesmo atributo.
    atributos: list["ProdutoAtributo"] = Relationship(
        back_populates="produto",
        sa_relationship_kwargs={
            "order_by": "ProdutoAtributo.id",
            "cascade": "all, delete-orphan",
        },
    )
    avaliacoes: list["Avaliacao"] = Relationship(back_populates="produto")
    reservas: list["Reserva"] = Relationship(
        back_populates="produtos", link_model=ReservaProdutoLink
    )

    @property
    def lista_atributos(self) -> list[dict]:
        """[{"atributo": "Cor", "valor": "Azul"}, ...], por nome do atributo."""
        pares = sorted(self.atributos, key=lambda pa: pa.atributo.nome.casefold())
        return [{"atributo": pa.atributo.nome, "valor": pa.valor} for pa in pares]


class Atributo(SQLModel, table=True):
    """Característica reaproveitada entre produtos (Cor, Modelo, Material...).

    O nome não diferencia maiúsculas: "cor" e "Cor" são o mesmo atributo
    (ver services/atributos.py). Some quando nenhum produto o usa mais.
    """

    id: int | None = Field(default=None, primary_key=True)

    nome: str = Field(unique=True)


class ProdutoAtributo(SQLModel, table=True):
    """Um valor de um atributo em um produto (ex.: Cor = Azul)."""

    id: int | None = Field(default=None, primary_key=True)

    produto_id: int = Field(foreign_key=PRODUTO_ID_FK, index=True)
    atributo_id: int = Field(foreign_key="atributo.id", index=True)
    valor: str

    produto: "Produto" = Relationship(back_populates="atributos")
    atributo: "Atributo" = Relationship()


class ProdutoImagem(SQLModel, table=True):
    """Uma das fotos de um produto; a de menor `ordem` é a principal."""

    id: int | None = Field(default=None, primary_key=True)

    produto_id: int = Field(foreign_key=PRODUTO_ID_FK, index=True)
    caminho: str  # relativo a /static, ex.: images/produto3_ab12cd34_foto.jpg
    ordem: int = Field(default=0)

    produto: "Produto" = Relationship(back_populates="imagens")


class Reserva(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    # None em vendas presenciais (comprador sem cadastro)
    cliente_id: int | None = Field(default=None, foreign_key=CLIENTE_ID_FK)
    # nome informado pelo vendedor em vendas presenciais
    nome_comprador: str | None = Field(default=None)

    valor: float = Field(default=0.0)
    concluida: bool = Field(default=False)
    # True quando os itens já saíram do estoque. Reservas pendentes
    # descontam o estoque ao serem criadas, para que o mesmo item não seja
    # vendido duas vezes; pendentes de versões anteriores ficam False e só
    # descontam ao serem efetivadas.
    estoque_baixado: bool = Field(
        default=False, sa_column_kwargs={"server_default": text("0")}
    )
    valor_efetivo: float | None = Field(default=None)
    # custo total dos itens no momento em que a venda foi efetivada (só o
    # vendedor vê). Fica na reserva para sobreviver a mudanças no preço de
    # custo e à remoção do produto. None em vendas anteriores a este campo.
    custo: float | None = Field(default=None)
    # horário local, sem fuso (mesmo formato das versões anteriores)
    data_conclusao: datetime | None = Field(default=None, sa_type=DateTime)
    # pedido feito pelo cliente no site (não lançado pelo vendedor)
    do_site: bool = Field(default=False, sa_column_kwargs={"server_default": text("0")})
    # pedido do site que o vendedor ainda não viu (bolinha em "Vendas")
    nova: bool = Field(default=False, sa_column_kwargs={"server_default": text("0")})
    # quando o pedido foi feito (horário local). Pedidos anteriores a este
    # campo recebem a data de conclusão; pendentes antigos ficam sem data.
    criada_em: datetime | None = Field(default_factory=datetime.now, sa_type=DateTime)

    cliente: Optional["Cliente"] = Relationship(back_populates="reservas")
    produtos: list["Produto"] = Relationship(
        back_populates="reservas", link_model=ReservaProdutoLink
    )
    pagamentos: list["Pagamento"] = Relationship(
        back_populates="reserva",
        sa_relationship_kwargs={
            "order_by": "Pagamento.id",
            "cascade": "all, delete-orphan",
        },
    )

    @property
    def valor_pago(self) -> float:
        return round(sum(p.valor for p in self.pagamentos), 2)

    @property
    def em_aberto(self) -> float:
        """Quanto falta receber de uma venda concluída (0 se pendente)."""
        if not self.concluida:
            return 0.0
        return max(round(self.valor_final - self.valor_pago, 2), 0.0)

    @property
    def presencial(self) -> bool:
        return self.cliente_id is None

    @property
    def valor_final(self) -> float:
        """Valor que de fato entrou no caixa (efetivo, se ajustado)."""
        return self.valor_efetivo if self.valor_efetivo is not None else self.valor


class Pagamento(SQLModel, table=True):
    """Dinheiro recebido por uma venda concluída.

    Uma venda paga na hora tem um pagamento com a data da conclusão; no fiado,
    os pagamentos chegam depois. As estatísticas somam os pagamentos pela data
    em que foram recebidos.
    """

    id: int | None = Field(default=None, primary_key=True)

    reserva_id: int = Field(foreign_key="reserva.id", index=True)
    valor: float
    # horário local, sem fuso (como Reserva.data_conclusao). None só em
    # pagamentos criados para vendas antigas que não tinham data.
    data: datetime | None = Field(default=None, sa_type=DateTime)

    reserva: "Reserva" = Relationship(back_populates="pagamentos")


class Avaliacao(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    cliente_id: int | None = Field(default=None, foreign_key=CLIENTE_ID_FK)
    produto_id: int | None = Field(default=None, foreign_key=PRODUTO_ID_FK)

    nota: int
    texto: str
    dia: int
    mes: int
    ano: int
    horario: int  # HHMM

    produto: "Produto" = Relationship(back_populates="avaliacoes")
    cliente: "Cliente" = Relationship(back_populates="avaliacoes")


class CarrinhoProdutoLink(SQLModel, table=True):
    carrinho_id: int | None = Field(
        default=None, foreign_key="carrinho.id", primary_key=True
    )
    produto_id: int | None = Field(
        default=None, foreign_key=PRODUTO_ID_FK, primary_key=True
    )

    quantidade: int = Field(default=1)


class Carrinho(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    cliente_id: int | None = Field(default=None, foreign_key=CLIENTE_ID_FK)

    cliente: "Cliente" = Relationship(back_populates="carrinho")
    produtos: list["Produto"] = Relationship(link_model=CarrinhoProdutoLink)


class Loja(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    # Identidade
    nome: str = "Minha Loja"
    slogan: str = ""
    descricao: str = ""

    # Aparência
    logo: str | None = None
    banner: str | None = None

    cor_primaria: str = "#232978"
    cor_secundaria: str = "#0d6efd"
    cor_destaque: str = "#f59e0b"

    # Contato
    email: str = ""
    telefone: str = ""
    whatsapp: str = "5511999999999"
    endereco: str = ""

    # Redes sociais
    instagram: str = ""
    facebook: str = ""

    # Informações
    horario: str = ""
    trocas: str = ""
    devolucao: str = ""
    # aviso na página do produto (vazio: não mostra)
    aviso_foto: str = "O produto pode variar levemente da foto."
