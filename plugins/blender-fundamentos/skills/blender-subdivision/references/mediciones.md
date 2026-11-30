# Mediciones del lab (Blender 5.3.0, Subsurf limit surface)

Lee esto cuando necesites un número exacto: oversize de la jaula, distancia de soporte, crease frente a quality, error de tapas o de esferas. Cómo se midió cada experimento: `references/fuentes.md`. Los números son para un modelo de tamaño 1 m (semilado o radio 1); con la misma topología escalan linealmente con el tamaño `[derivado: Catmull-Clark es lineal en las coordenadas]`, salvo los cocientes (razones, `r_eff/d`), que no dependen de la escala.

## E1 — encogimiento sin bucles de soporte (nivel 1; idéntico en los niveles 2, 3 y 6)

`oversize` = factor por el que escalar la jaula para que el resultado alcance el tamaño objetivo.

| Forma | Razón bbox x = y | Razón bbox z | Radio específico | oversize (específico) |
|---|---|---|---|---|
| Cubo | 0.8395 | 0.8395 | esquina a 0.50 del radio de la esquina | caras ×1.191; esquinas ×2 |
| Cilindro N=8 | 0.8485 | 0.8889 | radio anillo medio 0.842 | ×1.187 |
| Cilindro N=12 | 0.9023 | 0.9150 | 0.895 | ×1.117 |
| Cilindro N=16 | 0.9218 | 0.9312 | 0.915 | ×1.093 |
| Cilindro N=24 | 0.9360 | 0.9502 | 0.929 | ×1.077 |
| Cilindro N=32 | 0.9410 | 0.9610 | 0.933 | ×1.071 |
| Esfera de cubo, 2 cortes | 0.9803 | 0.9803 | radio medio 0.925 | ×1.082 |

(Esfera de cubo, 4 cortes: radio medio 0.972, de E5.)

## E2 — distancia de soporte d → radio de la arista (cubo semilado 1)

`r_eff = 0.569 · d`, igual en los niveles 3 y 6 y para todo d. `face_center_x = 1` en todas las filas (la cara central queda plana).

| d | r_eff |
|---|---|
| 0.5 | 0.2845 |
| 1/3 (espaciado parejo, sin soporte) | 0.1897 |
| 0.3 | 0.1707 |
| 0.2 | 0.1138 |
| 0.1 | 0.0569 |
| 0.05 | 0.0285 |
| 0.02 | 0.0114 |
| 0.01 | 0.0057 |

Receta: para un radio objetivo r, d = 1.75·r. Con r = 0.05 sale d = 0.0875.

## E3 y E3b — crease → radio de la arista (cubo semilado 1, nivel 3)

Sin crease (c = 0) el radio es 1.333 y `face_center_x` 0.8395. Con c = 1 la arista queda afilada (r = 0).

`r_eff` por crease y `quality` del Subsurf:

| quality | 0.5 | 0.6 | 0.7 | 0.75 | 0.8 | 0.9 | 0.95 | 0.99 | 1.0 |
|---|---|---|---|---|---|---|---|---|---|
| 3 (default) | 0.2134 | 0.1423 | 0.1423 | 0.1423 | 0.1423 | 0.1423 | 0.1423 | 0.1423 | 0 |
| 6 | 0.2134 | 0.0996 | 0.0391 | 0.0245 | 0.0178 | 0.0178 | 0.0178 | 0.0178 | 0 |
| 10 | 0.2134 | 0.0996 | 0.0391 | 0.0245 | 0.0142 | 0.0042 | 0.0022 | 0.0013 | 0 |

E3 (quality 3): c = 0.25 → r 0.856 (`face_center_x` 0.940); c = 0.5 → 0.213 (cara plana). Conclusión: con `quality = 3` todo crease >= 0.6 se satura al mismo radio; para semi-sharp útil (0.6–0.99) pon `quality = 10`.

## E5 — esferas, Subsurf nivel 3 (error radial relativo)

| Construcción | Vértices de jaula | Error máx. | Error máx. cerca de polos | Error máx. lejos de polos | Valencias de la jaula |
|---|---|---|---|---|---|
| UV sphere 16×8 | 114 | 0.0216 | 0.0216 | 0.0152 | 112 de valencia 4, 2 de valencia 16 |
| Esfera de cubo, 2 cortes | 56 | 0.0409 | 0.0248 | 0.0409 | 8 de valencia 3, 48 de valencia 4 |
| Esfera de cubo, 4 cortes | 152 | 0.0200 | 0.0130 | 0.0200 | 8 de valencia 3, 144 de valencia 4 |

Cociente UV cerca de polos / lejos: 0.0216 / 0.0152 = 1.42.

## E6 — tapa superior de un cilindro N=16 con anillo de soporte (nivel 3, radio 1 m)

| Variante | Planitud máx. dz (m) | Desviación de normal máx. (°) | Hoyuelo del centro (m) |
|---|---|---|---|
| n-gon único | 0.01324 | 7.56 | 0.01324 |
| fan de triángulos (`poke`) | 0.00729 | 4.88 | 0.00387 |
| inset ×0.5 + parche de quads 4×4 a mano | 0.00353 | 3.25 | 0.00054 |
| inset ×0.5 + anillo de 16 quads + 16-gon central (no todo quads) | 0.00309 | 2.95 | 0.00098 |

Con el inset ×0.5, la normal pasa de 7.56° a 2.95–3.25° (~2.3–2.6×) y el hoyuelo de 13 mm a <= 1 mm por cada 1 m de radio.

## Verificación de `subd_support.py` (cubo semilado 1, r objetivo 0.05)

Bevel de las 12 aristas con `offset = 0.0875`, `segments = 2`, `profile = 1.0`: 54 caras, todo quads. Radio medido en el punto medio de las 12 aristas: 0.04979 (error 0.42 %). Con `segments = 1`, `profile = 0.5` salieron tris en las esquinas y r = 0.284 (5.7× el objetivo); con `segments = 2`, `profile = 0.5`, r = 0.110.
