# Mediciones M2: bucles de codo bajo un armature

Origen: laboratorio propio en Blender 5.3.0 (`[medido: lab M2]`). Lee este archivo cuando necesites las cifras completas o quieras saber qué NO prueba el experimento.

## Montaje

- Tubo a lo largo de +X, radio 0.05, longitud 0.6, anillos desfasados π/N, tapas n-gon.
- Anillos base en x = 0, 0.1, 0.2, 0.4, 0.5, 0.6 más los bucles de articulación de cada config en el pivote x = 0.3.
- Huesos b1 (0–0.3) y b2 (0.3–0.6). Pesos: ARMATURE_AUTO.
- Pose: b2 girado alrededor de un eje perpendicular que pasa por el pivote.
- Volumen = |volumen con signo| deformado / reposo (triangulado).
- Sección = mínima distancia de los vértices de la zona del pivote (|x − 0.3| ≤ r) al eje de giro, dividida por r.
- Auto-intersección = pares de triángulos de `BVHTree.overlap(self)` que no comparten vértice.
- Cuña (d): 2 vértices extra que parten las dos aristas longitudinales del quad interior y los unen; los quads vecinos pasan a n-gons.
- Bucles: b = 2 a ±0.02 (= ±0.4 r); c = 3 a ±0.025 y 0 (= ±0.5 r y centro).

## Resultados, 8 lados

| Config | Ángulo | Volumen | Sección × r | Pares auto-intersecados |
|---|---|---|---|---|
| a 1 bucle | 90 | 0.9157 | 0.2706 | 0 |
| a 1 bucle | 135 | 0.8561 | 0.1464 | 11 |
| b 2 bucles ±0.4 r | 90 | 0.9544 | 0.4740 | 8 |
| b 2 bucles ±0.4 r | 135 | 0.9222 | 0.4085 | 21 |
| c 3 bucles | 90 | 0.9603 | 0.2706 | 12 |
| c 3 bucles | 135 | 0.9322 | 0.1464 | 24 |
| d 3 bucles + cuña | 90 | 0.9608 | 0.2706 | 11 |
| d 3 bucles + cuña | 135 | 0.9332 | 0.1465 | 24 |

## Resultados, 6 lados (sin cuña)

| Config | Ángulo | Volumen | Sección × r | Pares |
|---|---|---|---|---|
| a 1 bucle | 90 | 0.9157 | 0.3536 | 0 |
| a 1 bucle | 135 | 0.8561 | 0.1913 | 8 |
| b 2 bucles | 90 | 0.9544 | 0.5483 | 4 |
| b 2 bucles | 135 | 0.9222 | 0.4725 | 18 |
| c 3 bucles | 90 | 0.9603 | 0.3536 | 8 |
| c 3 bucles | 135 | 0.9322 | 0.1913 | 21 |

## Cómo leerlo

- El bucle central de 1 y 3 bucles cae sobre el eje de giro; por eso su sección vale lo mismo (0.2706 a 8 lados): la distancia mínima la fija un vértice del anillo del pivote.
- 2 bucles simétricos dejan un hueco sin vértices sobre el eje y la sección sube a 0.47.
- 2–3 bucles se auto-intersecan a 90° (8–12 pares) y 1 bucle no, y el patrón es 0 frente a ~10 (causa no aislada: hipótesis, bucles pegados al pliegue que se cruzan en la cara interior). El volumen sube con los bucles; la sección no.
- La cuña no aporta nada sobre 3 bucles.

## Lo que M2 no prueba (datos débiles)

- Un solo tubo de radio uniforme; sin hombros ni muñecas; un solo eje de giro (sin torsión).
- Pesos automáticos de Blender; con otros pesos las cifras cambian. Las fuentes de foro atribuyen muchas malas flexiones a los pesos.
- Sin cálculo de sombreado ni de silueta: sección y volumen son proxies geométricos.
- Distancia de los bucles: solo se probó ±0.4 r (2 bucles) y ±0.5 r (3 bucles).

## Reproducción con la skill

`pose_test.py --demo adversarial` repite el montaje y da, con el giro sobre el X local del hueso (el tubo se dobla hacia +Z, el laboratorio lo doblaba hacia −Z):
volumen y sección idénticos a la tabla (0.9157 / 0.2706, 0.9544 / 0.474, 0.9603 / 0.2706 a 90°; 0.8561 / 0.1464, 0.9222 / 0.4085, 0.9322 / 0.1464 a 135°).
Los pares de auto-intersección salen algo distintos (1 bucle 135°: 9 en vez de 11; 2 bucles: 7 y 22 en vez de 8 y 21; 3 bucles 90°: 11 en vez de 12). En reposo hay 0 pares en las cuatro configs, así que la resta de pares de reposo no lo explica. La diferencia coincide con doblar hacia el lado opuesto (+Z en vez de −Z), con diagonales de quad no simétricas; no lo aislamos con un experimento. Trata los pares como orden de magnitud (0 frente a ~10), no como cifra exacta.
