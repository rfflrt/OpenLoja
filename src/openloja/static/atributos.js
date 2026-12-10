// ---- Editor de atributos do produto (Estoque e página do produto) ----
// Uma linha por valor: "Cor | Azul", "Cor | Branco", "Material | Algodão".
// Os campos sugerem os atributos e valores já usados em outros produtos.

let contadorListasAtributo = 0;

function criarEditorAtributos(container) {
  let sugestoes = []; // [{nome, valores}] vindos de /atributos

  const lista = document.createElement("div");
  lista.className = "atributos-lista";

  const listaNomes = document.createElement("datalist");
  listaNomes.id = `atributos-nomes-${++contadorListasAtributo}`;

  const adicionar = document.createElement("button");
  adicionar.type = "button";
  adicionar.className = "secondary-btn atributos-adicionar";
  adicionar.textContent = "+ Adicionar atributo";
  adicionar.addEventListener("click", () => novaLinha().querySelector("input").focus());

  container.append(lista, adicionar, listaNomes);

  function valoresDe(nome) {
    const chave = nome.trim().toLowerCase();
    const atributo = sugestoes.find((s) => s.nome.toLowerCase() === chave);
    return atributo ? atributo.valores : [];
  }

  function preencherLista(datalist, opcoes) {
    datalist.replaceChildren(
      ...opcoes.map((texto) => {
        const opcao = document.createElement("option");
        opcao.value = texto;
        return opcao;
      }),
    );
  }

  function novaLinha(atributo = "", valor = "") {
    const linha = document.createElement("div");
    linha.className = "atributo-linha";

    const campoNome = document.createElement("input");
    campoNome.type = "text";
    campoNome.className = "atributo-nome";
    campoNome.placeholder = "Atributo (ex.: Cor)";
    campoNome.setAttribute("aria-label", "Atributo");
    campoNome.maxLength = 60;
    campoNome.setAttribute("list", listaNomes.id);
    campoNome.value = atributo;

    const listaValores = document.createElement("datalist");
    listaValores.id = `atributos-valores-${++contadorListasAtributo}`;

    const campoValor = document.createElement("input");
    campoValor.type = "text";
    campoValor.className = "atributo-valor";
    campoValor.placeholder = "Valor (ex.: Azul)";
    campoValor.setAttribute("aria-label", "Valor");
    campoValor.maxLength = 60;
    campoValor.setAttribute("list", listaValores.id);
    campoValor.value = valor;

    // os valores sugeridos são os do atributo digitado
    const atualizarValores = () => preencherLista(listaValores, valoresDe(campoNome.value));
    campoNome.addEventListener("input", atualizarValores);
    atualizarValores();

    const remover = document.createElement("button");
    remover.type = "button";
    remover.className = "atributo-remover";
    remover.title = "Remover atributo";
    remover.setAttribute("aria-label", "Remover atributo");
    remover.textContent = "×";
    remover.addEventListener("click", () => linha.remove());

    linha.append(campoNome, campoValor, remover, listaValores);
    lista.appendChild(linha);
    return linha;
  }

  fetch("/atributos")
    .then((resposta) => (resposta.ok ? resposta.json() : []))
    .then((dados) => {
      sugestoes = dados;
      preencherLista(listaNomes, sugestoes.map((s) => s.nome));
      lista.querySelectorAll(".atributo-nome").forEach((campo) => {
        campo.dispatchEvent(new Event("input"));
      });
    })
    .catch(() => {});

  return {
    // [{atributo, valor}]
    definir(pares) {
      lista.replaceChildren();
      (pares || []).forEach((p) => novaLinha(p.atributo, p.valor));
    },

    // [{atributo, valor}] das linhas preenchidas; linhas vazias são ignoradas.
    // Lança um erro se alguma linha tiver só o atributo ou só o valor.
    pares() {
      const pares = [];
      for (const linha of lista.querySelectorAll(".atributo-linha")) {
        const atributo = linha.querySelector(".atributo-nome").value.trim();
        const valor = linha.querySelector(".atributo-valor").value.trim();
        if (!atributo && !valor) continue;
        if (!atributo || !valor) {
          throw new Error("Preencha o atributo e o valor de cada linha (ou remova a linha).");
        }
        pares.push({ atributo, valor });
      }
      return pares;
    },
  };
}

async function salvarAtributos(produtoId, pares) {
  const resposta = await fetch(`/produtos/${produtoId}/atributos`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(pares),
  });
  if (!resposta.ok) {
    const erro = await resposta.json().catch(() => ({}));
    throw new Error(typeof erro.detail === "string" ? erro.detail : "Erro ao salvar os atributos.");
  }
}
