# Mediciones (Blender 5.3.0, lab propio)

Léelo al fijar umbrales de LOD, elegir entre Collapse y Planar o dimensionar un hull. Las tablas son copia de los resultados L2, L3, M1, M4 y L5; los scripts de `scripts/` reutilizan sus métodos (muestreo BVH, IoU ráster 256², deriva de costuras, chequeo de convexidad, bake con Cycles).

## L2 / L3: error de Decimate y altura de cambio

Error = distancia de 5 000 puntos de la superficie de la fuente (muestreo ponderado por área, semilla fija) a la superficie decimada con `BVHTree.find_nearest`, en % de la diagonal del bbox de la fuente. `H_1px = 100 / err_max_pct` = tamaño en px de la diagonal por encima del cual el error pasa de 1 px; por debajo, el LOD no se distingue a 1 px. IoU de silueta: ráster 256² en +X/+Y/+Z. Rock = icosfera (subdiv 4, 1 280 tris) desplazada con `noise.fractal`. Sphere = esfera UV 64×32 (3 968 tris). Suzanne = con Subsurf nivel 2 (15 744 tris).

| Fuente | Método | Parámetro | Tris | err_max % | err_p95 % | IoU mín | H_1px (px) |
|---|---|---|---|---|---|---|---|
| Sphere | Collapse | 0.5 | 1 984 | 0.077 | 0.051 | 0.9994 | 1 306 |
| Sphere | Collapse | 0.25 | 992 | 0.167 | 0.104 | 0.9970 | 601 |
| Sphere | Collapse | 0.1 | 396 | 0.423 | 0.280 | 0.9926 | 236 |
| Sphere | Collapse | 0.05 | 198 | 0.813 | 0.558 | 0.9849 | 123 |
| Sphere | Un-Subdivide | 1 / 2 / 3 | 1 984 / 1 024 / 512 | 0.137 / 0.271 / 0.544 | 0.087 / 0.209 / 0.436 | 0.9938 / 0.9852 / 0.9852 | 730 / 369 / 184 |
| Sphere | Planar | 5° | 2 878 | 0.121 | 0.062 | 0.9985 | 828 |
| Sphere | Planar | 15° | 954 | 1.071 | 0.599 | 0.9836 | 93 |
| Suzanne | Collapse | 0.5 | 7 872 | 0.100 | 0.020 | 0.9992 | 1 002 |
| Suzanne | Collapse | 0.25 | 3 936 | 0.094 | 0.054 | 0.9974 | 1 064 |
| Suzanne | Collapse | 0.1 | 1 573 | 0.255 | 0.134 | 0.9930 | 392 |
| Suzanne | Collapse | 0.05 | 786 | 0.593 | 0.278 | 0.9857 | 169 |
| Suzanne | Planar | 5° | 9 780 | 0.290 | 0.076 | 0.9965 | 345 |
| Rock | Collapse | 0.5 | 640 | 0.951 | 0.410 | 0.9891 | 105 |
| Rock | Collapse | 0.25 | 320 | 1.581 | 0.887 | 0.9717 | 63 |
| Rock | Collapse | 0.1 | 128 | 3.158 | 1.963 | 0.9426 | 32 |
| Rock | Collapse | 0.05 | 64 | 6.108 | 3.803 | 0.8806 | 16 |
| Rock | Un-Subdivide | 1–3 | 1 280 | 0 | 0 | 1 | sin cambio |
| Rock | Planar | 5° | 1 272 | 0.202 | 0.010 | 0.9995 | 495 |
| Rock | Planar | 15° | 1 116 | 0.814 | 0.296 | 0.9986 | 123 |

Lectura: una malla orgánica con muchos tris (Suzanne con Subsurf) aguanta Collapse a 0.25 con error < 0.1 %; una roca de 1 280 tris ya pierde 1 % de la diagonal al 50 %. La dureza del cambio de LOD depende de la malla, no del ratio.

## M1: Decimate frente a costuras UV y aristas duras

Fuentes: `cyl32_h8_seams` = cilindro de 32 lados, 8 segmentos de altura, tapas n-gon, Smooth by Angle 30, costuras en ambos anillos de tapa y una vertical. `uvsphere_32x16_smartuv` = esfera UV 32×16 con Smart UV Project 66°. Deriva = distancia máxima de los puntos medios de las aristas de borde (frontera, costura o corte UV) del resultado a los segmentos de borde originales, en % de la diagonal.

| Malla | Método | Parámetro | Tris | Aristas duras | Deriva % diagonal | Islas UV |
|---|---|---|---|---|---|---|
| cilindro con costuras | origen | | 572 | 64 | | 3 |
| cilindro con costuras | Collapse | 0.5 | 286 | 24 | 0 | 3 |
| cilindro con costuras | Collapse | 0.25 | 142 | 0 | 0 | 3 |
| cilindro con costuras | Collapse | 0.1 | 56 | 0 | 4.25 | 3 |
| cilindro con costuras | Planar 5° (delimit SEAM, SHARP, UV, o ninguno) | | 124 | 64 | 0 | 3 |
| esfera Smart UV | origen | | 960 | 0 | | 6 |
| esfera Smart UV | Collapse | 0.5 | 480 | 0 | 2.95 | 6 |
| esfera Smart UV | Collapse | 0.25 | 240 | 0 | 4.02 | 6 |
| esfera Smart UV | Collapse | 0.1 | 96 | 0 | 5.59 | 7 |
| esfera Smart UV | Planar 5° | | 898 | 0 | 0 | 6 |

- En la API 5.3, `delimit` es propiedad de todo el modificador pero solo lo usa `DISSOLVE`; `COLLAPSE` no tiene opción de costuras ni UV (solo `vertex_group`, `vertex_group_factor`, `invert_vertex_group`, `use_collapse_triangulate`, `use_symmetry`, `symmetry_axis`).
- `use_collapse_triangulate` no cambia los conteos; solo mueve el estiramiento UV en ratio 0.1.
- El Collapse al 0.5 del cilindro baja las aristas duras de 64 a 24 y a 0 en 0.25: se pierde el sombreado duro además de las costuras.

## M4: hull convexo y el límite de 255 tris

Hull = `bmesh.ops.convex_hull` de los vértices, triangulado. Convexo = todo vértice está sobre o detrás de cada plano de cara con tolerancia 1e-5 m. Sobre-volumen = (volumen del hull − volumen de la malla) / volumen de la malla, solo en mallas cerradas.

| Malla | Tris malla | Tris hull | Vértices hull | Sobre-volumen % |
|---|---|---|---|---|
| cilindro 16 | 60 | 60 | 32 | 0 |
| cilindro 32 | 124 | 124 | 64 | 0 |
| esfera UV 32×16 | 960 | 960 | 482 | 0 |
| Suzanne | 968 | 128 | 66 | (malla abierta) |
| prop L1 | 66 | 22 | 13 | (malla no sólida) |
| roca | 1 280 | 192 | 98 | +23.9 |

Decimar el **hull** (Collapse, ratio ×0.93 hasta ≤ 255 tris o ≤ 32 vértices) rompe la convexidad. Violación máxima de plano: cilindro 32 → 2.9 mm (31 vértices), esfera → 5.8 mm (31 vértices) y 10.4 mm (254 tris), Suzanne → 40.6 mm (32 vértices), roca → 2.8 mm (31 vértices). Decimar la fuente y rehacer el hull (`make_collision.py --demo`, esfera 32×16) llega a 254 tris, convexo dentro de 1e-5 de la diagonal, con −1.3 % de volumen y 0.55 % de la diagonal de vértice original fuera del hull.

## L5: bake de normales (cubo)

Cycles CPU, 1 muestra, selected-to-active, `cage_extrusion` 0.06, margen 4 px, 256 px, tangente. High = cubo de 2 m con Bevel 0.05 × 4 segmentos aplicado y suave. Low = cubo de 2 m. Centro = desviación del normal horneado respecto de (0,0,1) en el 60 % central de cada cara. Costura / pliegue = ángulo entre normales horneadas a 2 texels de cada lado de una arista de borde de isla / interior de isla.

| Variante | Centro medio° | Centro máx° | Costuras (n, máx°, medio°) | Pliegues (n, máx°, medio°) |
|---|---|---|---|---|
| a: todo suave, 1 isla (cruz) | 21.64 | 37.29 | 7, 86.4, 54.0 | 5, 89.2, 77.1 |
| b: Smooth by Angle 30 + costuras en las 12 aristas (6 islas) | 2.80 | 5.13 | 12, 24.8, 11.4 | 0 |
| c: aristas duras, solo 7 cortes de la cruz | 2.81 | 5.11 | 7, 17.2, 8.4 | 5, 13.5, 12.2 |

`bake_normals.py --demo` reproduce esas filas (21.637 / 2.805 / 2.808 de centro; costuras 86.4 / 24.84 / 17.16). Con la low triangulada (Triangulate modifier, caso b) da 3.64° de centro y 27.4° de costura máxima a 256 px: la región central de un triángulo no es la misma que la de un quad, y el ángulo de costura depende del tamaño en px del bisel de la high.
