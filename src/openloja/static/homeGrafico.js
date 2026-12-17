// Home do vendedor: gráfico de vendas por dia do mês atual
// (dados de /estatisticas/mes; gráfico de graficos.js).

(async () => {
  const hoje = new Date();
  const ano = hoje.getFullYear();
  const mes = hoje.getMonth() + 1;

  const nomeMes = hoje.toLocaleDateString("pt-BR", { month: "long" });
  document.getElementById("home-grafico-titulo").textContent = `Vendas por dia em ${nomeMes}`;

  let dados;
  try {
    const resposta = await fetch(`/estatisticas/mes/${ano}/${mes}`);
    if (!resposta.ok) return;
    dados = await resposta.json();
  } catch {
    return;
  }

  let metrica = "receita";

  function desenhar() {
    graficoLinha("home-days-chart", {
      labels: dados.dias.labels,
      valores: dados.dias[metrica],
      metrica,
      destaque: hoje.getDate() - 1, // hoje
      ate: hoje.getDate() - 1,
      // clicar num dia abre as Estatísticas
      aoClicar: () => {
        window.location.href = "/statistics";
      },
      titulos: (i) => {
        const data = new Date(ano, mes - 1, i + 1);
        const titulo = data.toLocaleDateString("pt-BR", {
          weekday: "short",
          day: "numeric",
          month: "short",
        });
        return `${titulo} · ${numero.format(dados.dias.vendas[i])} venda(s)`;
      },
    });
  }

  const seletor = document.querySelector('.segmented[data-grupo="metrica-home"]');
  seletor.addEventListener("click", (evento) => {
    const botao = evento.target.closest("button[data-valor]");
    if (!botao || botao.classList.contains("ativo")) return;
    seletor.querySelectorAll("button").forEach((b) => b.classList.toggle("ativo", b === botao));
    metrica = botao.dataset.valor;
    desenhar();
  });

  desenhar();
})();
