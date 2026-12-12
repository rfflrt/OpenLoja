// Formatação e gráfico de linha (Chart.js), usados nas Estatísticas e na home.

const moeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const numero = new Intl.NumberFormat("pt-BR");
const NOMES_METRICA = {
  receita: "Receita",
  lucro: "Lucro",
  vendas: "Vendas",
  ticket_medio: "Ticket médio",
};
const graficos = {};

function cssVar(nome, padrao) {
  const valor = getComputedStyle(document.documentElement).getPropertyValue(nome).trim();
  return valor || padrao;
}

function comAlpha(cor, alpha) {
  // aceita #rgb / #rrggbb; outras notações ficam sem transparência
  const hex = cor.replace("#", "");
  if (!/^[0-9a-f]{3}([0-9a-f]{3})?$/i.test(hex)) return cor;
  const cheio = hex.length === 3 ? hex.split("").map((c) => c + c).join("") : hex;
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(cheio.slice(i, i + 2), 16));
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function formatar(metrica, valor) {
  return metrica === "vendas" || metrica === "itens" || metrica === "clientes"
    ? numero.format(valor)
    : moeda.format(valor);
}

// gráfico de linha de uma série só; destaque opcional de um ponto
function graficoLinha(id, { labels, valores, metrica, destaque = -1, aoClicar, titulos }) {
  const canvas = document.getElementById(id);
  if (!canvas || typeof Chart === "undefined") return;

  const primaria = cssVar("--cor-primaria", "#232978");
  const tamanhoPonto = valores.map((_, i) => (i === destaque ? 7 : 4));

  const dados = {
    labels,
    datasets: [
      {
        label: NOMES_METRICA[metrica],
        data: valores,
        borderColor: primaria,
        borderWidth: 2,
        // área suave sob a linha, até o zero (o lucro pode ficar negativo)
        backgroundColor: comAlpha(primaria, 0.08),
        fill: "origin",
        // retas entre os pontos: curvas suavizadas exageram os picos
        tension: 0,
        pointRadius: tamanhoPonto,
        pointHoverRadius: valores.map((_, i) => (i === destaque ? 8 : 6)),
        pointBackgroundColor: valores.map((_, i) => (i === destaque ? primaria : "#ffffff")),
        pointBorderColor: primaria,
        pointBorderWidth: 2,
        pointHitRadius: 14,
      },
    ],
  };

  if (graficos[id]) {
    graficos[id].data = dados;
    graficos[id].$metrica = metrica;
    graficos[id].update();
    return;
  }

  graficos[id] = new Chart(canvas, {
    type: "line",
    data: dados,
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      onClick: (_evento, elementos) => {
        if (aoClicar && elementos.length) aoClicar(elementos[0].index);
      },
      onHover: (evento, elementos) => {
        if (aoClicar) evento.native.target.style.cursor = elementos.length ? "pointer" : "default";
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          displayColors: false,
          callbacks: {
            title: (itens) => (titulos ? titulos(itens[0].dataIndex) : itens[0].label),
            label: (item) =>
              ` ${NOMES_METRICA[graficos[id].$metrica]}: ${formatar(graficos[id].$metrica, item.parsed.y)}`,
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#6b7280", autoSkip: true, maxRotation: 0 } },
        y: {
          beginAtZero: true,
          border: { display: false },
          grid: { color: "#eceef6" },
          ticks: {
            color: "#6b7280",
            precision: 0,
            callback: (v) =>
              graficos[id]?.$metrica === "vendas"
                ? numero.format(v)
                : moeda.format(v).replace(/,00$/, ""),
          },
        },
      },
    },
  });
  graficos[id].$metrica = metrica;
}
