# Investigación: herramientas y modificadores (ronda 2)

## Diferencias de defaults entre bmesh.ops y bpy.ops / modificador
Verificadas en el apidump local.
- `inset_region` / `inset_individual`: thickness y depth = 0. `use_even_offset` vale False en bmesh y **True en bpy.ops.mesh.inset**.
- `bevel` en bmesh: `affect=VERTICES`, `profile=0.0`, `clamp_overlap=False`, `loop_slide=False`. El modificador usa EDGES, clamp=True y loop_slide=True. **No son equivalentes**: hay que pasar todo explícito.
- `spin` en bmesh: `steps=0`, `angle=0`, `use_merge=False`. En bpy.ops: `steps=12`, `use_auto_merge=True`.
- `dissolve_limit` en bmesh: `angle_limit=0`, así que no disuelve nada.
- `remove_doubles` en bmesh: `dist=0`.
- `poke` en bmesh usa MEAN_WEIGHTED; bpy.ops usa MEDIAN_WEIGHTED.
- `triangulate` en bmesh: BEAUTY. El modificador usa SHORTEST_DIAGONAL.
- Loop cut: `subdivide_edgering`. Subdividir: `subdivide_edges`.
- Extrusión:
  - `extrude_face_region(geom, use_normal_flip)`
  - `extrude_discrete_faces`
  - `extrude_vert_indiv`
  - `extrude_edge_only`
- Otros: `bridge_loops(use_pairs, use_cyclic, use_merge)`, `grid_fill(use_interp_simple)`, `mirror(axis, merge_dist)`.
- Edge slide, vertex slide y shrink/fatten no tienen bmesh.op: se hacen moviendo coordenadas.

## Defaults de modificadores (modifiers.txt)
- Mirror: `use_mirror_merge=True`, `merge_threshold=0.001`.
- Array: `use_merge_vertices=False`.
- Solidify: `offset=-1`, `use_rim=True`.
- Subsurf: levels 1, render 2, `quality=3`, `boundary_smooth=ALL`, `use_limit_surface=True`, `use_creases=True`.
- Boolean: solver EXACT.
- Screw: steps 16.
- Triangulate: SHORTEST_DIAGONAL.

## Orden del stack
- Mirror primero. Fuentes: steveyang.readthedocs.io/Modeling/Non-destructive/ND-Beginning/Modifier_Stack_Order/ y el ejemplo del manual 2.82.
- Subdivision casi siempre al final de la geometría. Fuente: gamedev.tv (FedPete).
- Bevel y Boolean según la intención: Bevel arriba bisela la base antes de cortar; abajo bisela también el corte. Fuentes en conflicto: cgcookie, steveyang.
- Auto Smooth (nodo) encima de Weighted Normal. Fuentes: issues 116395 y 121620.
- Bevel con Mirror puede fallar en el lado espejado. Fuentes: issues 64582 y 37916. Verificar con el Mirror activado y desactivado.
- Aplicar un modificador que no está arriba ignora el orden. Fuente: manual 5.1, intro de modificadores (snippet).
- Clamp overlap es global y a veces recorta bevels que no se tocan. Fuentes: T64523, T69269.

## Estrategia por tipo de objeto
- Box modeling para formas con proporción clara. Poly-by-poly para detalle orgánico (oreja). Fuente: wikibooks Noob to Pro / Polygonal_Modeling.
- Revolución: perfil + Screw o spin.
- Booleans + limpieza para hard surface.
- Sculpt + retopo para orgánico detallado (consenso).
