# Fuentes de blender-form-blockout

`[leído]` = página abierta y leída. `[snippet]` = solo resultado de búsqueda, sin abrir; trátalo como más débil. Donde no hay URL completa, se dice. No se inventan URLs.

## Silueta y jerarquía
- **Riot Clarity** `[leído]` — https://www.leagueoflegends.com/en-us/news/dev/clarity-in-league/
  - Silueta primaria, secundaria y terciaria. El rasgo primario nunca se quita ni se altera mucho. La silueta debe indicar hacia dónde mira el personaje.
- **Disney T&T** `[leído]` — https://www.waltdisney.org/sites/default/files/2020-05/T%26T_Silhouette-final2.pdf
  - Test de silueta (rellenar en negro). Debe verse dónde empieza y termina cada forma. Demasiadas formas complicadas pierden el foco. Las acciones delante del cuerpo se pierden. Recomienda la vista 3/4.
- **Packt** `[snippet]` — "refining the block out" (sin URL guardada). Primario = silueta y proporción general; secundario = paneles y recortes medianos; terciario = detalles que no cambian la forma.
- **Proko / Creativelive big-medium-small** `[snippet]` — sin URL guardada. Big-Medium-Small = Primary-Secondary-Tertiary.
- **anatomy4sculptors** `[leído]` — https://anatomy4sculptors.com/blog/forming-the-head-simple-to-complex/
  - Etapas 0–2 de la cabeza: sexto superior, tercios, ojos en la línea media.

## Unidades y escala
- **blenderartists 1513177** `[snippet]` — blenderartists.org/t/…/1513177 (URL completa no conservada). 1 BU = 1 m con Unit Scale 1.0; combinaciones usuales 0.01 + Centimeters y 0.001 + Millimeters; pies = 0.3048.

## Referencias y perspectiva
- **PMC4114730** `[snippet]` — artículo PMC4114730 (URL no abierta). Con focal corta la cara se ve más redonda; con focal larga, más plana.
- **keyshot** `[snippet]` — sin URL guardada. Un gran angular cerca deforma; se elige primero la distancia y luego la focal.

## Canon y medidas
- **Loomis/Richer via Proko** `[snippet]` — resúmenes de Proko, sin URL guardada. 8 cabezas idealizado, ~7.5 promedio, hombros ≈ 2⅓, cadera ≈ 1.5.
- **bobvila** `[snippet]` — bobvila.com (URL de la página no conservada). Puerta EE. UU.: 80 in (2.03 m) × 32 in (0.81 m).
- **A&D AU** `[snippet]` — sin URL guardada. Puerta Australia: 2.04 × 0.82 m.
- **studiomatrx** `[leído parcial]` — studiomatrx.org, "human dimensions" (URL de la página no conservada). Asiento 400–450 mm de alto y de profundidad; mesa o escritorio 720–750 mm; encimera 850–920 mm.

## Sin fuente (no citar como regla)
- Reparto 70/20/10 o 80/20 de tamaños, ratios de tamaño por nivel.
- Umbrales de IoU (0.85) y de 15 % por fila: son nuestros, vienen de la experiencia de `blender-box-modeling`.
- Cartoon de 2–4 cabezas.
- Rangos de cabezas de `dims_check.py --expect person` (7.1–8.4): umbral nuestro alrededor del canon.
