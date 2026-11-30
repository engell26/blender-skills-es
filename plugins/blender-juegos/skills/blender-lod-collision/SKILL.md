---
name: blender-lod-collision
description: LODs, decimación, bake y colisión para low poly de juegos. Cubre cadenas de LOD (paso de 50 %, cuándo cambiar por error en píxeles o screen size, cuándo no hacer LOD), elegir el método de Decimate (Collapse, Planar, Un-Subdivide) y las costuras UV que se rompen, hornear normal maps de high a low (cage, extrusión, margen, aristas duras = costuras, triangular antes), mallas de colisión (primitivas, convex hull, límite de 255 tris, nombres UCX_ y -convcolonly) y CollisionFidelity de Roblox; incluye make_lods.py, make_collision.py y bake_normals.py. Úsala al crear LODs, decimar, hornear o generar colisión.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# LODs, decimación, bake y colisión

**Principio:** un LOD es válido mientras su error en píxeles sea ≤ 1 px (2–4 px si lo aceptas) al tamaño en que se usa. El Decimate de Blender no protege costuras, la colisión debe ser convexa de verdad y el bake exige aristas duras sobre costuras. Todo eso se **mide**. Cada regla lleva su etiqueta de origen (`references/fuentes.md`).

**Cuándo usar otra skill:** presupuesto y silueta → `blender-lowpoly-modeling`. Vértices GPU, costuras, triangulación y export por motor → `blender-game-mesh`. Roblox → `blender-roblox`. Mid-poly con Bevel + Weighted Normal sin bake → `blender-hard-surface`. Limpieza de malla → `blender-mesh-hygiene`. QA final → `blender-asset-qa`.

## 1. Cadenas de LOD

1. **Paso por defecto: 50 % de triángulos por nivel y cambio al doble de distancia** (Unreal `LODPercentTriangles=50`, Unity Mesh LOD ½ de índices, Simplygon). Mejor criterio: elige por error ≤ 1 px (2–4 px aceptados), no por porcentaje. `[fuente: Unreal LOD Groups, Unity Mesh LOD, Simplygon]`
   - Errores medidos (Collapse, % de la diagonal del bbox, máximo): esfera UV 0.5 → 0.077 %, 0.25 → 0.17 %, 0.1 → 0.42 %, 0.05 → 0.81 %. Roca: 0.5 → 0.95 %, 0.05 → 6.1 %. `[medido: lab L2]`
   - Altura de cambio: **H_1px = diagonal / err_max**, o sea 100 / err_pct px de diagonal. En la esfera el LOD 0.5 es invisible por debajo de ~1300 px y el 0.05 por debajo de ~120 px; en la roca, 105 px y 16 px. `[medido: lab L3]`
   - Conflicto: Unreal y Unity usan un porcentaje fijo; Simplygon lo desaconseja (una caja de 12 tris al 30 % queda en 4). Usa 50 %/×2 como punto de partida y confirma con H_1px. `[fuente: Simplygon]`
   - Screen size de partida en Epic: props 1.0 / 0.2 / 0.08 / 0.02; arquitectura 1.0 / 0.4 / 0.1 / 0.03. Unity mide la altura del objeto frente a la pantalla; Unreal, el diámetro de la esfera envolvente. `[fuente: Epic LOD, Unity LODGroup, Unreal ComputeBoundsScreenSize]`
2. **Salta el LOD si la malla es pequeña.** Menos de ~256 tris (Unity no genera) o menos de ~500 vértices (el validador de Epic marca las mallas de ≥ 500 vértices con un solo LOD). Ningún LOD por debajo de ~64 tris (Unity). La cadena se detiene cerca de ~1 k tris: después usa impostor o billboard (árbol: billboard cloud ~117 tris frente a 15 k). `[fuente: Unity Mesh LOD, Epic LOD, Simplygon]`

## 2. Decimate

3. **Elige el método por tipo de malla.** `[medido: lab L2, M1]` `[API 5.3]`
   - **Collapse** (orgánico): **no tiene delimit de costuras ni UV**. Conserva costuras rectas de un cilindro hasta ratio 0.25 y las rompe en 0.1 (deriva 4.25 % de la diagonal). Con Smart UV las costuras derivan en todo ratio (2.95 % a 0.5). Con vértices de peso (`vertex_group`, `vertex_group_factor`) protege zonas.
   - **Planar / Dissolve** (hard surface): con `angle_limit` 5° conserva costuras y UV exactos (deriva 0, con y sin delimit en las dos mallas probadas). `delimit` admite NORMAL, MATERIAL, SEAM, SHARP y UV, y solo actúa en este modo.
   - **Un-Subdivide:** solo para mallas que vienen de una subdivisión. En una malla de triángulos como la roca no hace nada (1280 → 1280).
   - `use_collapse_triangulate` casi no cambia el resultado: actívalo (destino motor). `use_symmetry` (+ `symmetry_axis`) en mallas simétricas. `[consenso]`
   - Defaults: `decimate_type=COLLAPSE`, `ratio=1.0`, `angle_limit=5°`, `delimit` vacío, `use_collapse_triangulate=False`. `[API 5.3]`
4. **Una malla flat-shaded o con muchas costuras se atasca en el decimador** (meshoptimizer no llega al objetivo). Hazle un LOD manual. `[fuente: meshoptimizer]`
5. **Skinned o con muchas piezas sueltas:** el LOD automático puede dar artefactos (Godot, Unity). Revisa a mano. `[fuente: Godot Mesh LOD, Unity Mesh LOD]`

## 3. Bake high → low

6. **Hornea con aristas duras sobre costuras.** Todo suave con una sola isla da 21.6° de gradiente medio en el mapa y saltos de 86–89° en las aristas; aristas duras + costuras dan 2.8° (centro) y 24.8° (costuras); aristas duras con solo 7 cortes dan 2.8° en el centro pero 13.5° dentro de la isla. `[medido: lab L5]` `[fuente: Marmoset, 3D Artist's Handbook]`
   - Un cambio de suavizado exige corte UV; el corte UV no exige suavizado, y una arista dura sobre costura no suma vértices. `[fuente: 3D Artist's Handbook]` `[medido: lab L1]`
   - Conflicto: en mid-poly con Bevel + Weighted Normal y sin bake las aristas de 90° no piden costura (`blender-hard-surface`). Depende de si hay bake. `[fuente: 80.lv mid-poly]`
7. **Triangula la low antes de hornear y exporta esa misma triangulación**, con MikkTSpace. Conflicto: el Handbook dice triangular solo la high; Marmoset y Epic piden triangular la low: gana la low. `[fuente: Marmoset, Unreal FBX pipeline, mikktspace]`
   - Canal verde Y+ en Blender, Unity, Maya y Marmoset; Y− en Unreal, CryEngine y 3ds Max (Unreal: "Flip Green Channel"). Godot no se confirmó. `bake_normals.py --green down` hornea Y−. `[fuente: bf-committers 2017]`
8. **Ajustes de bake.** Defaults 5.3: `margin=16` ADJACENT_FACES, `use_cage=False`, `cage_extrusion=0`, `max_ray_distance=0` (sin límite), `normal_space=TANGENT`, muestras de Cycles 4096. `[API 5.3: lab M6]`
   - Extrusión apenas mayor que el punto más alto de la high (auto = 1.1 × distancia máxima high→low) y `max_ray_distance` ≈ 2× la extrusión. `[fuente: Marmoset, manual de Blender]` `[consenso]` (el 2× no está medido)
   - Margen ≥ ancho/128 (4 px a 512, 32 a 4096). El 16 fijo de Blender sobra a 512 y queda corto a 4096. `[derivado]`
   - 1–4 muestras bastan para normales (L5 usó 1). `[medido: lab L5]`
   - Un detalle < 1 texel no se hornea; los biseles necesitan un ancho mínimo. `[fuente: Marmoset]`
   - Hornea después de borrar las caras ocultas. `[fuente: foros Unreal y Blender Artists]`
   - Una low estilizada o plana puede no llevar normal map. `[consenso]`
9. **En LODs lejanos simplifica también el material:** sin normal map, clearcoat ni SSS. `[fuente: Godot Visibility Ranges]`

## 4. Colisión

10. **Primitivas primero (caja, esfera, cápsula), luego hulls convexos; trimesh solo en geometría estática de nivel.** Props dinámicos: 1–3 primitivas o ≤ 4 convexos. `[fuente: Godot, Unreal simple/complex, Unity MeshCollider]` `[consenso]`
    - Límites: Unity convexo ≤ **255 tris**; Unreal ~16 vértices por hull (ejemplo de Auto Convex); ≤ 20 piezas convexas (Source). Conflicto: foros de Unity y NVIDIA hablan de 256 vértices. `[fuente: Unity 2022.2, Unreal Auto Convex, Valve]`
    - Deja fuera de la colisión el detalle < ~2.5 cm (1 pulgada, Valve). `[fuente: Valve]`
11. **Hulls medidos.** `[medido: lab M4]`
    - El hull crudo de un cilindro de 16 lados o de un prop cabe sin problema (60 y 22 tris); una esfera UV 32×16 da 960 tris; la roca da 192 tris y +24 % de volumen.
    - **Decimar el hull rompe la convexidad** (3–40 mm de violación). Decima la **malla fuente** y vuelve a hacer el hull: `make_collision.py` lo hace en bucle. En la esfera termina en 254 tris, convexo, con −1.3 % de volumen y un vértice original que sobresale 0.55 % de la diagonal. Nunca decimes el hull.
12. **Nombres de colisión.** `[fuente: Unreal FBX pipeline, Godot node customization]`
    - Unreal: `UBX_<Malla>_00` (caja), `UCX_<Malla>_00` (convexo), `USP_` y `UCP_` (esfera y cápsula, ~8 segmentos). El nombre debe ser **idéntico** al de la malla render; los hulls múltiples sin intersectarse. UBX y USP fallan con escala no uniforme. Con varias mallas con colisión en un FBX, solo se importa la de la primera.
    - Godot (minúsculas): `-col` (trimesh, lento), `-convcol` (convexo desde la malla render), `-colonly` y `-convcolonly` (quitan la malla y dejan un StaticBody3D). Una malla proxy de hull va con `-convcolonly`.
    - Unity: sin convención de sufijo; se asigna la malla a un MeshCollider con Convex. `[consenso]`
    - Roblox: sin mallas de colisión; `CollisionFidelity` Box → Hull → Default → PreciseConvexDecomposition, del más barato al más caro. Box es seguro en piezas pequeñas ancladas; en mallas grandes usa partes Box invisibles. → `blender-roblox`. `[fuente: Roblox CollisionFidelity]`
    - Cada colisión es un objeto aparte, sin materiales ni UV, con la escala aplicada, y se excluye del bake. `[consenso]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Costuras UV desplazadas tras decimar | Collapse sin delimit (3) | Planar con delimit, o LOD manual |
| LOD de una caja de 12 tris queda en 2–4 | Ratio fijo en malla pequeña (1, 2) | Sin LOD, o por error en px |
| El LOD "salta" a media distancia | Error > 1 px al cambio (1) | Cambia a ≤ H_1px de `make_lods.py` |
| Gradiente fuerte en el normal map | Low toda suave (6) | Smooth by Angle + costuras en las duras |
| Línea oscura en las aristas del bake | Arista dura sin costura (6) | Corta la isla en cada arista dura |
| Artefactos en X sobre quads | Triangulación distinta entre bake y motor (7) | Triangula la low y expórtala igual |
| Detalle que no sale en el bake | Extrusión corta o detalle < 1 texel (8) | Extrusión auto, ancho mínimo de bisel |
| Colisión que atraviesa en diagonales | Hull decimado, no convexo (11) | Decima la fuente y rehaz el hull |
| UCX_ ignorado por Unreal | Nombre distinto o `.001` en Blender (12) | Mismo nombre que la malla render |

## Cómo verifico (scripts)

Todos imprimen `@@JSON@@{...}` (`run(**kw) -> dict`) y un `verdict` con el número de regla. `S` = `scripts/`.

```bash
blender -b f.blend -P S/make_lods.py -- --obj Rock --ratios 0.5 0.25 0.125 --method auto --engine unity [--apply]
blender -b f.blend -P S/make_collision.py -- --obj Rock --mode box|hull|hulls --engine unreal|unity|godot [--max-tris 255]
blender -b f.blend -P S/bake_normals.py -- --high High --low Low --size 1024 [--out low_n.png] [--green down]
blender -b --factory-startup -P S/make_lods.py -- --demo     # igual con make_collision.py y bake_normals.py
```

- **`make_lods.py`:** crea `X_LOD1…` y mide por LOD tris, error medio/p95/max (% de la diagonal), IoU de silueta en 3 vistas, deriva de costuras (% de la diagonal; aviso > 1 %), `H_1px`, `H_2px`, el cambio sugerido en px y como fracción de pantalla. Avisa cuando el cambio 50 %/×2 pasa de 1 px. `auto` usa Planar si ≥ 50 % de las aristas son casi planas, si no Collapse. El IoU cuesta unos segundos por LOD en mallas de miles de tris. Decimate puede variar un poco entre ejecuciones.
- **`make_collision.py`:** crea objetos `UBX_/UCX_` (o `-convcolonly`, `_collision`) en wire, con tris, vértices, convexidad (tolerancia 1e-5 de la diagonal), sobre-volumen y cuánto sobresale la fuente original. Deja fuera las piezas sueltas < `--min-detail` (0.025). `hulls` hace un hull por pieza, o por franjas con `--split N`.
- **`bake_normals.py`:** hornea con Cycles CPU y mide el gradiente del centro de cada cara, el ángulo en costuras y en pliegues (métrica L5). Cambia temporalmente los materiales de la low y los restaura. El ángulo en costuras depende del tamaño: cuántos px ocupa el bisel de la high.
- Confirma siempre con un render o con el motor: las métricas son de laboratorio.

## Referencias

- `references/mediciones.md`: tablas L2/L3 (error y H_1px), M1 (costuras), M4 (hulls), L5 (bake). Léela al fijar umbrales de LOD o elegir entre Collapse y Planar.
- `references/fuentes.md`: URLs y origen de cada etiqueta.
