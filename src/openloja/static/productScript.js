// ---- Fotos ----
const galeria = document.getElementById("galeria-produto");
montarGaleria(
  galeria,
  JSON.parse(galeria.dataset.fotos),
  galeria.dataset.nome,
  JSON.parse(galeria.dataset.miniaturas),
);
