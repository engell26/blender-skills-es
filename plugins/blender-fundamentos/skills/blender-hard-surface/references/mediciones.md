# Mediciones del laboratorio (Blender 5.3.0)

Copiadas de `lab/results/RESULTS.md` (E4 y E7, generadas por `lab/subd_lab.py`). Léelas al elegir segmentos de un cilindro o el ancho de un bevel.

## E4: error de silueta de un cilindro de N lados (radio 1)

Sagita s = 1 − cos(π/N). Error en píxeles = s·H/2 con un diámetro de H px. `ss2_*` = anillo medio tras Subsurf nivel 2 sobre el cilindro crudo (ondulación radial = (r_max − r_min)/r_medio).

| N | ángulo de faceta (°) | sagita | sagita (% radio) | err px H=100 | H=500 | H=1000 | H=2000 | ss2 radio medio | ss2 ondulación |
|---|---|---|---|---|---|---|---|---|---|
| 6 | 60 | 0.13397 | 13.39746 | 6.69873 | 33.49365 | 66.9873 | 133.9746 | 0.77276 | 0.01478 |
| 8 | 45 | 0.07612 | 7.61205 | 3.80602 | 19.03012 | 38.06023 | 76.12047 | 0.84229 | 0.01478 |
| 12 | 30 | 0.03407 | 3.40742 | 1.70371 | 8.51854 | 17.03709 | 34.07417 | 0.8953 | 0.01552 |
| 16 | 22.5 | 0.01921 | 1.92147 | 0.96074 | 4.80368 | 9.60736 | 19.21472 | 0.91454 | 0.01589 |
| 24 | 15 | 0.00856 | 0.85551 | 0.42776 | 2.13878 | 4.27757 | 8.55514 | 0.92851 | 0.01618 |
| 32 | 11.25 | 0.00482 | 0.48153 | 0.24076 | 1.20382 | 2.40764 | 4.81527 | 0.93344 | 0.01628 |
| 48 | 7.5 | 0.00214 | 0.21411 | 0.10705 | 0.53527 | 1.07054 | 2.14108 | 0.93698 | 0.01636 |
| 64 | 5.625 | 0.0012 | 0.12045 | 0.06023 | 0.30114 | 0.60227 | 1.20454 | 0.93822 | 0.01639 |
| 96 | 3.75 | 0.00054 | 0.05354 | 0.02677 | 0.13385 | 0.26771 | 0.53541 | 0.9391 | 0.0164 |

- **N mínimo para < 1 px de error:** `{"H100": 16, "H500": 36, "H1000": 50, "H2000": 71}`.
- **Fórmula:** N_min = ⌊π / acos(1 − 2/H)⌋ + 1, que sale de (1 − cos(π/N))·H/2 < 1.
- `scripts/cyl_segments.py --demo` reproduce esos cuatro valores antes del redondeo a múltiplo de 4 (con `--mult 4`: 16, 36, 52, 72).
- Con tolerancia de otro tamaño: `--tol 0.5` (media píxel), etc. La fórmula usa `2·tol/H`.

## E7: cubo biselado (semilado 1), Shade Smooth, límite ANGLE

Máxima desviación en grados entre las normales de esquina evaluadas y la normal real de la cara, sobre las esquinas de las caras grandes (área > 50 % de la mayor). Anchos del bevel en metros. Es la métrica de `shading_audit.py`.

| ancho | segmentos | sin arreglo | caras grandes | Weighted Normal (FACE_AREA, keep_sharp) | Bevel harden_normals |
|---|---|---|---|---|---|
| 0.02 | 1 | 28.88637 | 6 | 0.81343 | 0 |
| 0.02 | 2 | 14.69426 | 6 | 0.24408 | 0 |
| 0.02 | 3 | 10.5604 | 6 | 0.1125 | 0 |
| 0.05 | 1 | 28.88637 | 6 | 2.0508 | 0 |
| 0.05 | 2 | 14.6942 | 6 | 0.61108 | 0 |
| 0.05 | 3 | 10.56039 | 6 | 0.28196 | 0 |
| 0.1 | 1 | 28.88637 | 6 | 4.15262 | 0 |
| 0.1 | 2 | 14.69428 | 6 | 1.25887 | 0 |
| 0.1 | 3 | 10.56045 | 6 | 0.58825 | 0 |

- Weighted Normal aplicado **después** del Bevel. Su error crece con el ancho del bevel y baja con los segmentos.
- El mismo cubo reproducido por `shading_audit.py --demo`: sin arreglo 28.89°, con Weighted Normal (ancho 0.02) 0.81°, con ancho 0.2 y 1 segmento 8.5°.

## Hallazgos de `shading_audit.py --demo` (no son del lab)

- Cubo con Bevel 0.02, Weighted Normal y luego "Smooth by Angle" (orden que deja `shade_auto_smooth`): 22.75°.
- El mismo stack con Smooth by Angle subido sobre Weighted Normal (`use_pin_to_last=False` y `modifiers.move`): 0.0°.
