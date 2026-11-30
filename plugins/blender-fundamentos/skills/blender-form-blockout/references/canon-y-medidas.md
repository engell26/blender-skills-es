# Canon, medidas y etapas de la cabeza

Léela al fijar tamaños reales o proporciones. Orígenes en `fuentes.md`.

## Medidas de referencia (metros)

| Objeto | Medida | Rango | Origen |
|---|---|---|---|
| Puerta interior EE. UU. | 80 in × 32 in | 2.03 × 0.81 | `[fuente: bobvila]` |
| Puerta interior Australia | alto × ancho | 2.04 × 0.82 | `[fuente: A&D AU]` |
| Asiento (alto) | 400–450 mm | 0.40–0.45 | `[fuente: studiomatrx]` |
| Asiento (profundidad) | 400–450 mm | 0.40–0.45 | `[fuente: studiomatrx]` |
| Mesa o escritorio (alto) | 720–750 mm | 0.72–0.75 | `[fuente: studiomatrx]` |
| Encimera (alto) | 850–920 mm | 0.85–0.92 | `[fuente: studiomatrx]` |

`dims_check.py --expect door|seat|table|counter` usa los rangos de alto (y ancho de la puerta). La profundidad del asiento no se comprueba porque el lado "profundidad" depende de la orientación del objeto.

## Canon humano

| Dato | Valor | Origen |
|---|---|---|
| Altura idealizada | 8 cabezas | `[fuente: Loomis/Richer via Proko]` |
| Altura promedio | ~7.5 cabezas | `[fuente: Loomis/Richer via Proko]` |
| Ancho de hombros | ≈ 2⅓ cabezas | `[fuente: Loomis/Richer via Proko]` |
| Ancho de cadera | ≈ 1.5 cabezas | `[fuente: Loomis/Richer via Proko]` |
| Cartoon 2–4 cabezas | sin fuente | `[consenso]`: mide en la referencia |

`dims_check.py --expect person --head-obj Head` avisa fuera de 7.1–8.4 cabezas (umbral nuestro, `[consenso]`; es el canon ±0.4 alrededor de 7.5–8).

## Cabeza por etapas

1. **Etapa 0:** huevo o casco. `[fuente: anatomy4sculptors]`
2. **Etapa 1:** quita el sexto superior (coronilla → línea del pelo). El resto va en tercios: pelo→ceja, ceja→base de la nariz, nariz→mentón. El tercio inferior se divide en 3. Los ojos caen en la línea media. Fija las estructuras grandes. `[fuente: anatomy4sculptors]`
3. **Etapa 2:** refina párpados, alas nasales, labios y orejas. `[fuente: anatomy4sculptors]`

## Jerarquía de lectura

- Primario: silueta y proporción general. Secundario: paneles y recortes medianos. Terciario: detalles que no cambian la forma (tornillos, biseles). `[fuente: Packt]`
- Big-Medium-Small = Primary-Secondary-Tertiary = primera, segunda y tercera lectura. `[fuente: Proko/Creativelive big-medium-small]`
- Los repartos 70/20/10 y 80/20 circulan sin cifras verificadas: no los uses como regla.

## Umbrales que son nuestros

- 15 % por fila y IoU 0.85: heurísticas de `blender-box-modeling` (regla 33), no vienen de una fuente externa. `[consenso]`
