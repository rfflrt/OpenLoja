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
// "ate": último índice com dado (ex.: hoje no mês corrente); a linha para ali
// em vez de cair a zero nos dias que ainda não chegaram.
function graficoLinha(id, { labels, valores, metrica, destaque = -1, aoClicar, titulos, ate }) {
  const canvas = document.getElementById(id);
  if (!canvas || typeof Chart === "undefined") return;
  if (ate !== undefined && ate >= 0) valores = valores.map((v, i) => (i > ate ? null : v));

  const primaria = cssVar("--cor-primaria", "#232978");
  const texto = cssVar("--ink-3", "#6b7280");
  const linhas = cssVar("--line", "#eceef6");
  const fundo = cssVar("--surface", "#ffffff");

  // área em degradê da cor da loja até transparente
  const area = (contexto) => {
    const { ctx, chartArea } = contexto.chart;
    if (!chartArea) return comAlpha(primaria, 0.1);
    const degrade = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
    degrade.addColorStop(0, comAlpha(primaria, 0.2));
    degrade.addColorStop(1, comAlpha(primaria, 0));
    return degrade;
  };

  const dados = {
    labels,
    datasets: [
      {
        label: NOMES_METRICA[metrica],
        data: valores,
        borderColor: primaria,
        borderWidth: 2,
        backgroundColor: area,
        // área até o zero (o lucro pode ficar negativo)
        fill: "origin",
        // curva que não passa dos pontos: suaviza sem inventar picos
        cubicInterpolationMode: "monotone",
        pointRadius: valores.map((_, i) => (i === destaque ? 5 : 0)),
        pointHoverRadius: 5,
        pointBackgroundColor: valores.map((_, i) => (i === destaque ? fundo : primaria)),
        pointBorderColor: valores.map((_, i) => (i === destaque ? cssVar("--ink", "#111") : fundo)),
        pointBorderWidth: 2,
        pointHitRadius: 16,
      },
    ],
  };

  if (graficos[id]) {
    graficos[id].data = dados;
    graficos[id].$metrica = metrica;
    graficos[id].update();
    return;
  }

  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 12.5;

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
          backgroundColor: cssVar("--ink", "#111"),
          titleColor: fundo,
          bodyColor: fundo,
          padding: 10,
          cornerRadius: 7,
          titleFont: { weight: "500" },
          bodyFont: { weight: "600" },
          callbacks: {
            title: (itens) => (titulos ? titulos(itens[0].dataIndex) : itens[0].label),
            label: (item) =>
              `${NOMES_METRICA[graficos[id].$metrica]}: ${formatar(graficos[id].$metrica, item.parsed.y)}`,
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          border: { color: linhas },
          ticks: { color: texto, autoSkip: true, maxRotation: 0, autoSkipPadding: 14 },
        },
        y: {
          beginAtZero: true,
          border: { display: false },
          grid: { color: linhas },
          ticks: {
            color: texto,
            precision: 0,
            maxTicksLimit: 5,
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
