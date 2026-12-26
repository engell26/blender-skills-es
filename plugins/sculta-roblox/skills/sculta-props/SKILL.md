---
name: sculta-props
description: Sculta para props rígidos de Roblox — armas, barriles, cajas, muebles, piezas de kits modulares — modelados en Sculta-Pipe (motor headless en Rust, ~10× más rápido que Blender headless) y exportados a .glb para Studio. Cubre medidas en studs, presupuesto de triángulos, lados de cilindros por píxeles, color que sí llega a Studio (vertex color, un color por parte), facetado, recetas probadas y auditoría del GLB sin Blender (glb_audit.py). Úsala al modelar o auditar un prop rígido con Sculta. Personajes, orgánico, rig, UV y texturas van con las skills blender-*.
license: MIT
compatibility: Sculta 0.4.7 (npm sculta-3d o binario nativo). glb_audit.py usa solo Python 3.10+.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Props de Roblox con Sculta

**Principio:** Sculta construye el prop entero en un script corto y lo evalúa en ~40 ms; las reglas de forma y presupuesto son las mismas de las skills `blender-*`, y el resultado se **mide** en el GLB, no en el resumen de Sculta. Cada regla lleva su etiqueta de origen (`references/fuentes.md`).

**Cuándo usar otra skill:** personajes y orgánico → `blender-lowpoly-characters`, `blender-box-modeling`. Rig R15 → `blender-game-rigging`. UV, atlas de paleta y texturas → `blender-lowpoly-style`, `blender-game-mesh`. Export FBX y reglas completas de Studio → `blender-roblox`.

`sculta` = `npx -y sculta-3d` o el binario nativo. `S` = carpeta `scripts/` de esta skill; `R` = `recipes/`.

## Pasos

1. **Aprende el lenguaje con `sculta spec`** (~500 tokens). Para color y facetado añade `sculta spec --topic uv`; para pivotes y grupos, `--topic scene`. Esa salida es la referencia completa del lenguaje: esta skill solo añade lo que la herramienta no dice.
2. **Fija medidas y presupuesto** antes de escribir: tamaño en studs (regla 1), clase del prop (regla 5) y lados de cada cilindro (regla 6). Termina con una lista de números.
3. **Escribe el prop entero en un `.sculta`**, partiendo de la receta más cercana en `R/`. Parámetros arriba, piezas coloreadas como ayudantes `_`, y una sola parte con nombre al final (regla 12).
4. **Evalúa y mira una vez:** `sculta eval --strict --scene --out p.glb --render p.png p.sculta`. Hecho cuando sale `WT=ok NM=0` en todas las partes y el PNG de 4 vistas coincide con la referencia; corrige lo que no.
5. **Audita el GLB:** `python3 S/glb_audit.py p.glb --class small` (o `medium`, `large`). Hecho con 0 ERROR y cada WARN resuelto o justificado.
6. **Importa en Studio** (regla 15) y comprueba tamaño y color.

## Reglas

### Escala, ejes y pivote

1. **1 unidad de Sculta = 1 stud.** Deja la unidad por defecto (`m`) y escribe los números en studs: el GLB sale 1:1 (caja 2×3×4 → POSITION 2×4×3 con Y arriba) y Studio con Scale Unit = Stud lo lee igual (espada: 0,95 × 3,93 × 0,26 en el GLB y en `Size`). 1 stud = 0,28 m: un jugador R15 mide 4,75–6,5 studs y una puerta 7,5–8 × 5–6. `[medido: lab S1]` `[probado: Studio 2026-12-21]` `[fuente: blender-roblox 1–2]`
2. **Frente del prop hacia −Y de Sculta.** Llega mirando al LookVector (−Z, "Front") del MeshPart con World Forward = Front. El paso completo es un giro, sin espejo: Sculta (x, y, z) → Roblox (−x, z, y), así que lo que está a +X en Sculta queda a −X en Studio. `[probado: Studio 2026-12-21, flecha asimétrica]`
3. **Pivote:** `| pivot("base")` en props (base centrada; el GLB guarda la posición en el nodo). En piezas de kit, un pivote común de esquina con `| pivot((x, y, z))`, puesto al final del pipe. `[medido: lab S1]` `[fuente: blender-roblox 30]`

### Límites y presupuesto

4. **Límites de MeshPart, por parte:** ≤ 20 000 triángulos (Studio decima lo que pase), < 65 535 vértices GPU con margen hasta ~41 000, ≤ 2 048 studs por eje. Cada parte con nombre es un MeshPart. `[probado: Studio 2026-11-30, vía blender-roblox 11–13]`
5. **Presupuesto por clase, contado en triángulos del GLB.** La `F` que imprime Sculta son caras, no triángulos (una caja: F=6, 12 tris). Props pequeños 400 / 700 / 1 200, medianos 900 / 2 000 / 4 000, grandes 2 500 / 6 000 / 9 000 (simple / media / compleja). `[medido: lab S1]` `[fuente: Epic Fortnite, vía blender-lowpoly-modeling 2]`

### Lados y biseles

6. **Pasa siempre `segs=`:** `cyl`, `cone`, `sphere`, `torus`, `revolve` y `pipe` traen 32 por defecto. Elige N por el diámetro H en pantalla a la distancia de juego más cercana y redondea a múltiplo de 4: `[API: sculta spec 0.4.7]` `[medido: lab M7, vía blender-lowpoly-modeling 6]`

   | H (px) | 20 | 50 | 100 | 200 |
   |---|---|---|---|---|
   | N (error ≤ 0,5 px) | 12 | 16 | 24 | 36 |
   | N estilizado (error 2–4 px) | 8 | 8 | 8–12 | 16 |

   - Piezas concéntricas o que se cruzan llevan el mismo N (regla 11).
   - Empuñaduras y mangos finos: 6–8 lados.
7. **Esferas y anillos low poly:** `sphere(r, segs=8, rings=6)` = 80 tris; `icosphere(r, subdiv=0)` = 20 tris; `torus(R, r, segs=12, rings=4)` = 96 tris, tumbado en XY; `| rot(90, 0, 0)` lo pone de frente (plano XZ). `[medido: lab S1]`
8. **Bisel legible:** ancho w ≥ 2·S/H (S = tamaño del objeto, H = sus píxeles en pantalla) y ≤ 5 % de la dimensión menor; `segs=1` en low poly. `[derivado, vía blender-hard-surface 4–5]`

### Forma

9. **Exagera las piezas pequeñas que identifican el prop** (pomo, guarda, bisagras) en vez de añadir triángulos. Un pomo a escala real (0,18 studs en una espada de 4) se lee como un punto. `[fuente: Android/Arm, vía blender-lowpoly-modeling 12]` `[derivado: benchmark 1]`
10. **Un estrechamiento recto lleva 2 secciones de `loft`;** cada sección intermedia dobla la arista y se ve como un quiebre. La punta es una sección final corta (≤ 15 % del largo), como en `R/sword.sculta`. Para una curva, 4 o más secciones repartidas. `[derivado: benchmark 1]`
11. **Relieve sobre un polígono de N lados:** construye las piezas concéntricas con el mismo N y el mismo arranque (dos `revolve` con el mismo `segs`) y el relieve queda constante. Con N distinto, mide el relieve contra la apotema r·cos(π/N): un aro `pipe` sobre un cuerpo de 12 lados sobresalió 0,01 en los vértices y 0,02 en el centro de las caras. `[derivado: benchmark 1]`
12. **Un prop = una parte = un MeshPart.** Colorea cada pieza con `vcolor` como ayudante `_pieza` y únelas al final con `prop = union([_a, _b, ...])`: el color de cada pieza sobrevive a la unión (una malla, una primitiva, varios colores) y Studio recibe un MeshPart, un draw call. Las piezas se solapan ~0,02 por volumen. La unión corta las caras donde se cruzan las piezas y sube el conteo (espada: 156 → 206 tris): cuenta después de unir. Deja partes separadas solo para lo que se mueve (tapa, bisagra) o necesita otra colisión. `[medido: lab S1]` `[fuente: Sculta SKILL.md; Epic/Unity, vía blender-lowpoly-modeling 1]`

### Color y sombreado

13. **Color con `vcolor`, pasado por `rbx()`; nunca con `mat(...)`.** Studio no importa los colores planos de material (el MeshPart queda gris 163,162,165), y una parte con varios `mat(...)` llega como un solo MeshPart gris. `[probado: Studio 2026-11-30, vía blender-roblox 14 y 21]`
    - `COLOR_0` llega y se ve. Se multiplica por `MeshPart.Color`, que llega en gris: ponlo en 255,255,255 o el prop sale oscuro. `[probado: Studio 2026-12-21]`
    - **Studio muestra el color de vértice tal cual, y Sculta lo guarda convertido a lineal:** sin corregir, todo sale más oscuro y saturado (la guarda dorada 0,85/0,66/0,22 se vio naranja, G/R 0,61). Escribe al principio del script `def rbx(c) = max(0, 1.055 * pow(c, 1 / 2.4) - 0.055)` y colorea con `vcolor(color=(rbx(r), rbx(g), rbx(b)))`: el GLB guarda exactamente (r, g, b) y Studio lo muestra como en el render (G/R 0,88 frente a 0,78 pedido, con la luz de Studio). El PNG de Sculta ya se ve bien sin `rbx()`; solo Studio necesita la corrección. `[probado: Studio 2026-12-21]` `[medido: lab S1]`
    - UGC rechaza el vertex color: para UGC, o para una textura de paleta, importa el GLB en Blender y sigue `blender-lowpoly-style` (`palette_atlas.py`) y `blender-roblox` (`roblox_export.py`).
14. **Facetado con `flat()`.** Sin él, Sculta suaviza a 35°: un cilindro de 12 lados (30° entre caras) sale liso. Un `flat()` suelto al principio del script vale para todas las partes. Facetado cuesta ~×3 vértices GPU frente a liso. `[medido: lab S1]` `[medido: lab L1, vía blender-lowpoly-style 1]`

### Studio

15. **Importa y deja el prop listo:** File > Import 3D, Scale Unit = Stud, World Forward = Front, World Up = Top. Llega como `Model > <parte>_Node > MeshPart`, en una posición cualquiera y **sin anclar**. Por cada MeshPart: `Color` = 255,255,255, `Anchored` = true si es decorado, y apóyalo en el suelo por su bounding box. `Size` debe coincidir con `glb_audit.py`. `[probado: Studio 2026-12-21]`
    - Si cambia la versión de Studio o de Sculta, repite la prueba de `lab/sculta-studio/` (espada + flecha asimétrica): tamaño, frente y color.

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Prop gris en Studio | Color de `mat(...)` | `vcolor` y `MeshPart.Color` blanco (13) |
| Colores más oscuros y saturados en Studio que en el PNG | Sculta guarda lineal y Studio lo muestra tal cual | `vcolor(color=(rbx(r), rbx(g), rbx(b)))` (13) |
| Prop oscuro aunque tiene color | `MeshPart.Color` gris por defecto | 255,255,255 (13) |
| El prop se cae al probar | Llega sin anclar | `Anchored` = true (15) |
| Varias piezas en un MeshPart gris | Varios `mat(...)` en una parte | `vcolor` por pieza (13) |
| Un prop llega como 4–5 MeshParts | Una parte con nombre por pieza | `union([...])` de ayudantes (12) |
| Conteo muy por encima de lo esperado | `segs` por defecto (32) | `segs=` por tabla (6) |
| Triángulos "de más" frente al resumen | `F` son caras | Cuenta con `glb_audit.py` (5) |
| Cilindro liso pedido facetado | Suavizado por defecto a 35° | `flat()` (14) |
| Hoja con un quiebre a media altura | Sección intermedia en el `loft` | 2 secciones (10) |
| Aro que sobresale de forma desigual | N distinto del cuerpo | Mismo N con `revolve` (11) |
| Pomo o guarda que no se leen | Escala real en algo pequeño | Exagera (9) |
| Prop 3,57 veces grande o pequeño en Studio | Medidas en metros | Escribe en studs (1) |
| `eval` falla con `**` | Sculta no tiene ese operador | `pow(a, b)` |
| `WT!=ok` al unir piezas | Caras que se tocan sin volumen | Solapa ~0,02 (12) |

## Cómo verifico

```bash
sculta eval --strict --scene --out p.glb --render p.png p.sculta     # WT=ok NM=0 por parte + PNG de 4 vistas
python3 S/glb_audit.py p.glb [--class small|medium|large] [--complexity simple|medium|complex]
python3 S/glb_audit.py --demo                                        # GLB limpio y adversarial sintéticos
```

- `glb_audit.py` lee el GLB tal cual lo verá Studio: por malla da triángulos, vértices GPU, materiales, `COLOR_0`, tamaño en studs con los transforms de nodo aplicados y el sombreado detectado. `verdict` trae `ERROR|WARN|INFO [regla N]` con los números de este documento. Termina en una línea `@@JSON@@{...}`; desde Python, `run(paths, cls, complexity) -> dict`.
- La auditoría no ve la silueta: el PNG del paso 4 es la prueba visual.

## Recetas (`R/`)

- `sword.sculta`: espada de 4 studs, hoja en rombo con `loft` de 3 secciones (recto + punta), guarda biselada, empuñadura de 8 lados y pomo de 80 tris; 4 piezas con `vcolor` unidas en 1 parte, 206 tris.
- `barrel.sculta`: barril de 3,2 studs, cuerpo y aros con `revolve` de 12 lados (regla 11), tapa hundida con `cut`; 2 piezas unidas en 1 parte, 406 tris.
