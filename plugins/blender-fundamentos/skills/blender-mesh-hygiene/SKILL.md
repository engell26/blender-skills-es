---
name: blender-mesh-hygiene
description: Higiene de malla en Blender 5.x. Normales invertidas o sombreado negro y manchado; shade smooth y Smooth by Angle (API 4.1+, sin auto smooth); aplicar escala y rotación; origen; limpieza de dobles, sueltos, degenerados, caras duplicadas y no-manifold; checklist antes de exportar a Unity, Godot o glTF. Incluye mesh_audit.py, que mide todo y arregla solo lo seguro. Úsala al recibir, importar o terminar una malla, cuando el sombreado se ve mal o antes de exportar. Topología en blender-topology; QA final en blender-asset-qa.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Higiene de malla: normales, sombreado y limpieza

**Principio:** una malla limpia no tiene sorpresas: normales coherentes, transformaciones aplicadas, sin geometría basura y con las unidades que espera el destino. Mide primero con `scripts/mesh_audit.py`, arregla lo seguro y revisa a ojo lo demás. Cada regla lleva su fuente (`references/fuentes.md`).

**Cuándo usar otra skill:** orden de bucles, polos y densidad → `blender-topology`. Subsurf, creases y soporte → `blender-subdivision`. Orden del stack, defaults de modificadores y wrappers de bmesh → `blender-modeling-tools`. Bevel y Weighted Normal en hard surface → `blender-hard-surface`. Mirror sin costura en orgánico → `blender-box-modeling` (reglas 22-23). Revisión final → `blender-asset-qa`. Ejecución headless → `blender-core`.

## 1. Normales y sombreado (Blender 4.1+)

1. **La nitidez vive en atributos, no en un ángulo de malla.** `use_auto_smooth` y `auto_smooth_angle` ya no existen; el sombreado base equivale al viejo Auto Smooth a 180° y las aristas duras salen de `sharp_edge` / `sharp_face`. Porque cualquier script que escriba `mesh.use_auto_smooth` falla en 5.x. `[fuente: 4.1 Python API notes]`
2. **Elige cómo suavizar con ángulo (default 30° = 0.5236 rad):**
   - `bpy.ops.object.shade_smooth_by_angle(angle=0.5236, keep_sharp_edges=True)`: marca las aristas y **no agrega modificador**. Úsalo en la malla final o para export estático.
   - `bpy.ops.object.shade_auto_smooth(use_auto_smooth=True, angle=0.5236)`: agrega el modificador NODES "Smooth by Angle", fijado al final (`Input_1` = Angle, `Socket_1` = Ignore Sharpness). Úsalo si aún vas a cambiar la geometría. `[API 5.3]`
   - `bpy.ops.mesh.set_sharpness_by_angle(angle=0.5236)` (modo edición) solo marca aristas sharp, sin cambiar el suavizado de las caras. `[API 5.3]`
3. **Smooth by Angle va antes de Weighted Normal en el stack** (índice menor). El modificador nace con `use_pin_to_last=True`, así que un Weighted Normal añadido después queda **encima** y rompe el orden: pon `use_pin_to_last=False` y muévelo con `bpy.ops.object.modifier_move_to_index`. `[fuente: issues 116395/121620]` `[API 5.3]`
4. **Mira en Flat mientras bloqueas y suaviza al final** (`blender-box-modeling`, regla 5b). Porque el suavizado esconde la topología que estás juzgando. `[consenso]`
5. **Los atributos `sharp_edge`, `sharp_face`, `crease_edge` y `crease_vert` solo existen si algo los crea.** `mesh_audit.py` informa cuáles hay. Una malla de `from_pydata` en plano trae `sharp_face`. `[API 5.3]`

## 2. Normales invertidas

6. **Detecta con código, no a ojo.** Dos señales:
   - **Winding inconsistente:** dos caras que comparten una arista la recorren en el mismo sentido (debe ser opuesto).
   - **Volumen firmado negativo** en una malla cerrada: sumar `v0·(v1×v2)/6` por triángulo; negativo = toda la malla al revés. `[derivado]`
   - Visual: *Face Orientation* muestra azul por fuera y rojo por dentro. `[fuente: all3dp]`
7. **Arregla con `bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))`** o `bpy.ops.mesh.normals_make_consistent(inside=False)`. En una malla abierta la dirección "afuera" es una estimación: revisa con Face Orientation. `[API 5.3]` `[consenso]`
8. **Una escala negativa invierte las normales.** Aplícala con `bpy.ops.object.transform_apply(scale=True, corrective_flip_normals=True)` (el default ya es True) y vuelve a auditar. Porque el determinante negativo cambia el winding efectivo al exportar `[derivado]`. `[fuente: issue 47490]` `[API 5.3]`

## 3. Transformaciones y origen

9. **Aplica escala y rotación antes de Bevel, Solidify, física y export.** Escala = (1, 1, 1) y rotación 0. Porque el ancho local de un Bevel o Solidify se multiplica por la escala del objeto: ancho en mundo = ancho local × escala. `[derivado]`
10. **Llama `transform_apply` con todo explícito:** `bpy.ops.object.transform_apply(location=False, rotation=True, scale=True, properties=True, corrective_flip_normals=True, isolate_users=False)`. Si la malla tiene más de un usuario, pasa `isolate_users=True` para no tocar a los demás. `[API 5.3]`
11. **Origen:** en el **centro de la base** para props que se colocan sobre el suelo; en el **pivote** para piezas que giran (puerta, rueda). `mesh_audit.py` clasifica el origen como `base`, `center` u `other` por su posición en el bbox (tolerancia 5 % en X/Y, 2 % en Z para base). En piezas articuladas (con padre o hijos) un origen `other` y la rotación sin aplicar salen en `notes`, no en `verdict`, porque suelen ser el pivote y la pose. Para moverlo: `bpy.ops.object.origin_set(type='ORIGIN_CURSOR')` con el cursor 3D en el punto deseado, o `origin_set(type='GEOMETRY_ORIGIN', center='MEDIAN')` para el centro de la geometría. `[consenso]` `[API 5.3]`

## 4. Limpieza

12. **Merge by distance con umbral explícito de 0.0001 (0.1 mm).** `bpy.ops.mesh.remove_doubles` ya trae `threshold=0.0001`; **`bmesh.ops.remove_doubles` trae `dist=0.0` y no fusiona nada**: pasa `dist=1e-4`. El modificador Weld usa 0.001, diez veces más. En objetos pequeños baja el umbral por debajo del 10 % de la arista más corta. `[API 5.3]` `[consenso]`
13. **Degenerados y disolución:** `dissolve_degenerate` con 0.0001 (en bmesh `dist=0.0`, pásalo). `bpy.ops.mesh.dissolve_limited` trae **5°** (0.0873 rad), no 30°; `bmesh.ops.dissolve_limit` trae `angle_limit=0.0` y no hace nada hasta que lo fijas. Si quieres 30°, escríbelo. `[API 5.3]`
14. **Revisa además de los dobles:** vértices y aristas sueltos, caras de área < 1e-10, aristas con 3+ caras (caras internas o duplicadas), aristas de borde abierto, caras duplicadas (mismo conjunto de vértices), n-gons no planos (> 1 % del tamaño de la cara) y caras coplanares superpuestas (z-fighting). Umbrales de auditoría nuestros. `[consenso]`
15. **Orden de limpieza:** merge → borrar caras duplicadas → borrar sueltos → dissolve degenerate → recalc normals → auditar otra vez hasta que `verdict` salga vacío. Porque un merge crea duplicados y sueltos nuevos. `[consenso]`

## 5. Antes de exportar `[fuente: Unity docs; Godot docs; glTF 2.0 §3.4]`

16. **1 m = 1 unidad de Blender**, escala (1, 1, 1) y rotación aplicadas (reglas 9-10).
17. **FBX a Unity entra a escala 0.01 por defecto** (el .blend entra a 1): activa *Convert Units* o ajusta la escala de import; en Godot revisa `root_scale` = 1.0 y "Apply Root Scale".
18. **glTF es +Y arriba, +Z adelante, −X derecha** (dextrógiro). Blender es +Z arriba y −Y adelante: deja que el exportador convierta (opción Y-up) y no rotes la malla a mano `[consenso]`.
19. **Reimporta el archivo exportado**, compara dimensiones y revisa el tamaño del archivo antes de dar el export por bueno.

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Superficie negra o muy oscura en un lado | Caras volteadas o escala negativa | `mesh_audit.py`; `recalc_face_normals`; `transform_apply(scale=True)` (6-8) |
| Sombreado manchado o degradado en caras planas | Shade smooth sin aristas sharp ni Smooth by Angle | `shade_smooth_by_angle(angle=0.5236)` o `shade_auto_smooth` (2) |
| Weighted Normal "no hace nada" | Quedó encima de Smooth by Angle (fijado al final) | `use_pin_to_last=False` y mover Smooth by Angle arriba (3) |
| `AttributeError: use_auto_smooth` | API anterior a 4.1 | Reglas 1-2 |
| Bevel o Solidify con grosor distinto al pedido | Escala sin aplicar | `transform_apply(scale=True)` (9) |
| `remove_doubles` en bmesh "no hace nada" | `dist=0.0` por defecto | `dist=1e-4` (12) |
| `dissolve_limit` no disuelve | `angle_limit=0.0` por defecto | Fija el ángulo en radianes (13) |
| Parpadeo o z-fighting en una superficie plana | Caras coplanares superpuestas o duplicadas | `mesh_audit.py --fix` borra duplicadas exactas; el resto a mano (14) |
| Línea oscura en una costura | Vértices casi duplicados sin soldar | Merge 1e-4 (12) |
| El modelo llega 100× más grande o chico a Unity/Godot | Unidades de FBX/escala de import | Reglas 16-17 |

## Cómo verifico (scripts)

Todos imprimen una línea `@@JSON@@{...}` (contrato `_bpyx`) y salen con código 1 si fallan. `S` = carpeta `scripts/` de esta skill.

```bash
blender -b f.blend -P S/mesh_audit.py -- --obj Nombre          # un objeto
blender -b f.blend -P S/mesh_audit.py -- --all                 # todas las mallas
blender -b f.blend -P S/mesh_audit.py -- --obj Nombre --fix --save limpio.blend
blender -b --factory-startup -P S/mesh_audit.py -- --demo --fix                  # malla adversaria, antes y después
```

- **Campos del JSON:** `scale_applied`, `negative_scale`, `rotation_applied`, `origin.class`, `doubles_at_1e-4`, `duplicate_faces_same_verts`, `loose_verts`, `loose_edges`, `degenerate_faces`, `nonmanifold_edges`, `boundary_edges`, `inconsistent_winding_edges`, `signed_volume` / `volume_sign` (solo mallas cerradas), `nonplanar_faces`, `coplanar_overlap_pairs`, `attributes`, `shading`, `verdict` y `clean`.
- **`--fix` solo hace operaciones seguras sobre la malla:** merge 1e-4, borrar caras duplicadas, borrar vértices y aristas sueltos (no toca mallas solo-alambre), recalcular normales. Devuelve `before` y `after`. **No toca** escala, rotación ni origen: eso lo decides tú (reglas 8-11). Si la malla es compartida por varios objetos, el arreglo afecta a todos.
- **Límites de la detección:** las caras coplanares superpuestas se buscan por centro y normal iguales (redondeo 1e-4); un solapamiento parcial con centros distintos no aparece. El volumen solo se calcula si la malla es cerrada y manifold.
- Tabla de defaults trampa de bmesh/ops/modificadores: `references/bmesh-vs-ops.md` (léela antes de llamar cualquier `bmesh.ops`).
- Fuentes y hechos de la API copiados: `references/fuentes.md`.
