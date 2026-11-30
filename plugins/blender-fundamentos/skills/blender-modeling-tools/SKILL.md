---
name: blender-modeling-tools
description: Herramientas y modificadores de Blender 5.x. Elegir la estrategia de modelado (box, poly-by-poly, revolución, curvas, boolean, array, sculpt y retopo); usar bmesh.ops sin caer en sus defaults (extrude, inset, bevel, bridge, spin, dissolve, merge) con wrappers validados; ordenar el stack de modificadores (Mirror, Array, Bevel/Boolean, Subsurf, Smooth by Angle, Weighted Normal); saber cuándo aplicar. Incluye safe_ops.py y stack_check.py. Úsala al escoger cómo construir algo, al escribir bmesh o al revisar un stack. Subd en blender-subdivision; hard surface en blender-hard-surface.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Herramientas y modificadores: elegir, ejecutar y ordenar

**Principio:** primero eliges la estrategia por el tipo de objeto; luego ejecutas cada herramienta con **todos** sus parámetros explícitos, porque los defaults de `bmesh.ops`, de `bpy.ops` y del modificador son tres cosas distintas; y al final ordenas el stack por intención. Cada regla lleva su fuente (`references/fuentes.md`).

**Cuándo usar otra skill:** flujo de caja orgánico (jaula, 8 lados, Mirror) → `blender-box-modeling`. Soporte, creases y encogimiento de Subsurf → `blender-subdivision`. Bevel, Weighted Normal y booleans de props → `blender-hard-surface`. Normales, escala aplicada y limpieza → `blender-mesh-hygiene`. Topología y polos → `blender-topology`. Revisión final → `blender-asset-qa`. Ejecución headless → `blender-core`.

## 1. Estrategia por tipo de objeto

1. **Elige el método por la forma, no por costumbre:**

| Objeto | Método | Skill |
|---|---|---|
| Forma con proporción clara (personaje, cabeza, animal, prop orgánico) | Box modeling con jaula + Subsurf | `blender-box-modeling` |
| Detalle orgánico local (oreja, mano, nariz) | Poly-by-poly sobre la malla base | `blender-box-modeling` |
| Objeto de torno (copa, botella, columna, rueda) | Perfil + `spin` (bmesh) o modificador Screw | esta skill, `safe_ops.spin_profile` |
| Mecánico, arma, vehículo | Booleans + limpieza, Bevel + Weighted Normal | `blender-hard-surface` |
| Tubos, cables, rieles | Curva con bevel/profile | `[consenso]` |
| Piezas repetidas (valla, escalera, tornillos) | Array (relativo o a curva) | esta skill, regla 7 |
| Orgánico muy detallado | Sculpt + retopo | `[consenso]` |

   Box y poly-by-poly: `[fuente: wikibooks Noob to Pro]`. El resto de filas: `[consenso]`. Porque la herramienta que no encaja multiplica el trabajo de limpieza.

## 2. bmesh.ops ≠ bpy.ops ≠ modificador

2. **Pasa cada parámetro explícito.** Los defaults de bmesh son 0, False o "no hacer nada". Ejemplos verificados en 5.3 `[API 5.3]`:
   - `bevel`: bmesh `affect='VERTICES'`, `profile=0.0`, `clamp_overlap=False`, `loop_slide=False`; el modificador `EDGES`, `0.5`, `True`, `True`. El operador `bpy.ops.mesh.bevel` trae `clamp_overlap=False`.
   - `inset`: `use_even_offset=False` en bmesh, `True` en el operador.
   - `spin`: `steps=0`, `angle=0`, `use_merge=False` en bmesh; `steps=12` y auto-merge en el operador.
   - `remove_doubles`: `dist=0.0`. `dissolve_limit`: `angle_limit=0.0`. `subdivide_edges`: `cuts=0`.
   - `poke`: `MEAN_WEIGHTED` en bmesh, `MEDIAN_WEIGHTED` en el operador. `triangulate`: `BEAUTY` en bmesh, `SHORTEST_DIAGONAL` en el modificador.
   - `delete(geom=caras)` con el `context='VERTS'` por defecto no borra nada (probado).
   La tabla completa, con la tabla de herramientas, está en `references/bmesh-vs-ops.md`: léela antes de escribir cualquier `bmesh.ops`.
3. **Valida el resultado de cada operación:** geometría nueva no vacía y ninguna arista nueva con 3+ caras. `grid_fill` sobre un solo lazo cerrado devuelve 0 caras en 5.3: comprueba `len(res['faces'])`. Los wrappers de `scripts/safe_ops.py` hacen ambas comprobaciones y lanzan `SafeOpError` con un mensaje claro. `[API 5.3]` `[medido]`
4. **Consulta la tabla de herramientas** (`references/bmesh-vs-ops.md`) para el error típico de cada una: la extrusión deja la cara original dentro (aristas con 3+ caras, probado), el bridge con cuentas distintas no avisa, el bevel se solapa sin clamp, el spin duplica la costura sin merge, y tras extruir regiones no convexas hay que recalcular normales `[consenso]`.
5. **Edge Slide, Vertex Slide y Shrink/Fatten no tienen `bmesh.ops`.** Mueve `v.co` tú mismo: interpola entre vecinos, o desplaza a lo largo de la normal. `[API 5.3]`
6. **Tapa de un cilindro bajo Subsurf: aro + n-gon central.** Con un anillo de quads a ×0.5 antes del n-gon, el error de la tapa baja ~2.5× (desviación de normal 7.6° → 2.9°; hoyuelo 13 mm → 1 mm por metro de radio). `bmesh.ops.grid_fill` no sirve aquí. Usa `safe_ops.cap_ring_ngon(bm, boundary_edges, inset=0.5)`. No es todo-quads. `[medido: lab E6]`

## 3. Orden del stack de modificadores

El índice 0 se evalúa primero (arriba en la UI).

7. **Mirror primero; después Array.** Con Array pon `use_merge_vertices=True` si las copias se tocan. Porque Mirror y Array generan la geometría que el resto procesa. `[fuente: steveyang]` `[fuente: manual 2.82 example]`
8. **Bevel y Boolean según la intención** (las fuentes discrepan, así que decide tú):
   - Bevel **encima** (antes) del Boolean: bisela la base y el corte queda filoso.
   - Bevel **debajo** (después) del Boolean: bisela también el borde del corte.
   `[fuente: cgcookie]` `[fuente: steveyang]`
9. **Subdivision va después de la geometría** (Mirror, Array, Bevel, Boolean). Subsurf antes de un Bevel o Boolean los aplica sobre la malla ya subdividida. `[fuente: gamedev.tv]`
10. **Luego Smooth by Angle y al final Weighted Normal.** El modificador de `shade_auto_smooth` nace con `use_pin_to_last=True` y un Weighted Normal añadido después queda encima: desactiva el pin y mueve Smooth by Angle (`bpy.ops.object.modifier_move_to_index`). `[fuente: issues 116395/121620]` `[API 5.3]`
11. **Bevel con Mirror: verifica con Mirror activado y desactivado.** Puede fallar en el lado espejado. `[fuente: issues 64582/37916]`
12. **Aplicar un modificador que no está arriba ignora los de encima.** Aplica siempre desde el primero. `[fuente: manual 5.1 snippet]`

## 4. Defaults que hay que cambiar `[API 5.3]`

13. **Fija explícito:**
   - Bevel `width=0.1` m: enorme para un prop; ajústalo (legible desde ~2 px en pantalla: ancho mínimo = 2·S/H, con S el tamaño del objeto en m y H su alto en px `[derivado]`) y sube `segments`.
   - Array `use_merge_vertices=False`: actívalo si las copias se tocan.
   - Mirror `use_mirror_merge=True`, `merge_threshold=0.001`, `use_clip=False`: activa Clipping en edición.
   - Solidify `offset=-1`, `use_rim=True`, `thickness=0.01`.
   - Subsurf `quality=3`: satura todo crease ≥ 0.6; para semi-sharp usa `quality=10` `[medido: lab E3b]` (ver `blender-subdivision`).
   - Screw `steps=16`: poco para un torno liso; Boolean `solver=EXACT`; Weighted Normal `keep_sharp=False`.

## 5. Cuándo aplicar

14. **Mantén el stack sin aplicar hasta el final.** Lo no destructivo es lo que permite corregir. `[consenso]`
15. **Aplica la escala primero** (`blender-mesh-hygiene`, reglas 9-10), antes de fijar anchos de Bevel o Solidify. `[derivado]`: ancho en mundo = ancho local × escala.
16. **Aplica Mirror antes de ediciones asimétricas** (pelo, cicatrices, pose). `[consenso]`
17. **`clamp_overlap` es global:** puede achicar biseles que no se tocan. Si un bisel sale más chico que `width`, apaga el clamp en ese modificador o separa la pieza. `[fuente: T64523/T69269]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| `bmesh.ops.*` no hace nada | Default 0/False (`cuts`, `steps`, `dist`, `angle_limit`) | Tabla de `references/bmesh-vs-ops.md` y wrappers (2) |
| Bevel de bmesh sale en vértices | `affect='VERTICES'` por defecto | `affect='EDGES'` o `safe_ops.bevel_edges` (2) |
| Extrude deja caras internas, sombras raras | La cara original sigue dentro | `safe_ops.extrude_faces` (4) |
| Puente retorcido o irregular | Bucles con distinto número de aristas | `safe_ops.bridge` lo rechaza; iguala antes (4) |
| Torno con costura o sin geometría | `spin` sin `steps` ni `use_merge` | `safe_ops.spin_profile` (2) |
| Tapa de cilindro con hoyuelo bajo Subsurf | n-gon directo | `safe_ops.cap_ring_ngon` (6) |
| Bevel gigante en un prop | `width=0.1` de fábrica | Ancho explícito (13) |
| Bordes sin soldar entre copias de Array | `use_merge_vertices=False` | Activa el merge (7, 13) |
| El Mirror no queda simétrico tras editar | Mirror no está primero o falta Clipping | Reglas 7 y 13 |
| Sombreado de Weighted Normal ignorado | Smooth by Angle quedó debajo | Regla 10 |
| Creases 0.7 y 0.95 idénticos | `quality=3` | `quality=10` (13) |
| Bevel con grosor distinto al pedido | Escala sin aplicar | Regla 15 |

## Cómo verifico (scripts)

Todos imprimen una línea `@@JSON@@{...}` (contrato `_bpyx`). `S` = carpeta `scripts/` de esta skill.

```bash
blender -b f.blend -P S/stack_check.py -- --obj Nombre      # o --all
blender -b --factory-startup -P S/stack_check.py -- --demo                    # stack malo (todos los avisos) y bueno (limpio)
blender -b --factory-startup -P S/safe_ops.py -- --demo                       # autotest de cada wrapper
```

- **`stack_check.py`:** `verdict` (avisos con su regla) y `notes` (recordatorios). Avisa: Subsurf antes de Boolean/Bevel, Mirror no primero, Weighted Normal encima de Smooth by Angle, Array sin merge con copias que se tocan, Bevel con `width=0.1`, Subsurf `quality<10` con creases en [0.6, 1) y escala sin aplicar con Bevel o Solidify. `clean` es true solo sin avisos.
- **`safe_ops.py` (en Python dentro de Blender):** `import safe_ops as so`, y luego `so.bevel_edges(bm, edges, width, segments=2, profile=0.5)`, `so.inset(bm, faces, thickness, depth=0, individual=False)`, `so.extrude_faces(bm, faces, offset_along_normal)`, `so.spin_profile(bm, profile_verts, axis, angle=2π, steps=32)`, `so.merge_doubles(bm, dist=1e-4)`, `so.limited_dissolve(bm, angle_deg=5)`, `so.bridge(bm, loop_a, loop_b)`, `so.cap_ring_ngon(bm, boundary_edges, inset=0.5)`. Cada uno devuelve un dict (`ok`, conteos, `faces`) o lanza `SafeOpError`. `extrude_faces` mueve la región a lo largo de su normal media: extruye por partes simples.
- Defaults trampa y tabla de herramientas: `references/bmesh-vs-ops.md`. Fuentes: `references/fuentes.md`.
