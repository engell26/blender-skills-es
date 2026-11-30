# bmesh.ops ≠ bpy.ops ≠ modificador: tabla de defaults trampa (Blender 5.3)

Lee esto **antes de llamar** cualquier `bmesh.ops.*`: casi todos los defaults de bmesh son 0 / False / "no hacer nada".
Los valores salen de la introspección local de Blender 5.3 `[API 5.3]`. Las celdas marcadas **(vivo)** son enums de `bpy.ops` cuyo
default no aparece en el volcado y se leyeron de `bl_rna` en la misma versión. Las celdas marcadas **(probado)** se comprobaron
ejecutando la operación (resultado entre paréntesis). Regla: **pasa todos los parámetros explícitos** (los wrappers de
`scripts/safe_ops.py` ya lo hacen).

## Operadores de edición

| Operación | `bmesh.ops` (defaults) | `bpy.ops.mesh` (defaults) | Modificador (defaults) | Consecuencia |
|---|---|---|---|---|
| Bevel | `affect='VERTICES'`, `profile=0.0`, `clamp_overlap=False`, `loop_slide=False`, `segments=0`, `material=0`, `spread=0.0` | `affect=EDGES` (vivo), `profile=0.5`, **`clamp_overlap=False`**, `loop_slide=True`, `segments=1`, `material=-1`, `spread=0.1` | `affect=EDGES`, `width=0.1`, `profile=0.5`, `use_clamp_overlap=True`, `loop_slide=True`, `segments=1`, `limit_method=ANGLE`, `angle_limit=0.5236` | `bevel(geom=edges, offset=0.1)` a secas bisela **vértices** (cubo: 14 caras, probado). El clamp solo está activo por defecto en el modificador |
| Inset region / individual | `use_even_offset=False`, `use_interpolate=False`, `use_boundary=False` (solo `inset_region`), `thickness=0.0`, `depth=0.0` | `use_even_offset=True`, `use_interpolate=True`, `use_boundary=True`, `thickness=0.0`, `depth=0.0` | n/a | Sin `use_even_offset` el grosor se estrecha en las esquinas |
| Spin / Screw | `spin`: `steps=0`, `angle=0.0`, `use_merge=False` | `spin`: `steps=12`, `angle=1.5708` (90°), `use_auto_merge=True` | `SCREW`: `steps=16`, `angle=6.2832`, `use_merge_vertices=False`, `merge_threshold=0.01` | `spin(geom, axis, angle=2π)` sin `steps` no crea nada (3 verts, 0 caras, probado). Con `steps=32` y 360° sin `use_merge=True` quedan 99 verts en vez de 96 (costura duplicada, probado) |
| Merge by distance | `remove_doubles`: `dist=0.0` | `remove_doubles`: `threshold=0.0001`, `use_centroid=True` | `WELD`: `merge_threshold=0.001` (10× el del operador) | Con `dist=0` un par a 5e-5 sigue siendo dos vértices (probado) |
| Dissolve limited | `dissolve_limit`: `angle_limit=0.0`, `delimit={}` | `dissolve_limited`: `angle_limit=0.0873` (**5°**), `delimit={NORMAL}` | `DECIMATE` (DISSOLVE): `angle_limit=0.0873` | Con 0 no se disuelve nada (rejilla plana 3×3: 9 caras antes y después, probado); con 5° queda 1 cara |
| Dissolve degenerate | `dissolve_degenerate`: `dist=0.0` | `dissolve_degenerate`: `threshold=0.0001` | n/a | Pasa `dist=1e-4` |
| Dissolve edges | `dissolve_edges`: `use_verts=False`, `use_preserve_quads=False`, `angle_threshold=0.0` | `dissolve_edges`: `use_verts=True`, `use_preserve_quads=True`, `angle_threshold=3.1416` | n/a | Dos resultados distintos con el mismo nombre |
| Poke | `poke`: `center_mode='MEAN_WEIGHTED'` | `poke`: `center_mode=MEDIAN_WEIGHTED` (vivo) | n/a | Centro distinto en n-gons irregulares |
| Triangulate | `triangulate`: `quad_method='BEAUTY'`, `ngon_method='BEAUTY'` | `quads_convert_to_tris`: `BEAUTY` / `BEAUTY` (vivo) | `TRIANGULATE`: `quad_method=SHORTEST_DIAGONAL`, `ngon_method=BEAUTY`, `min_vertices=4` | El modificador corta los quads distinto que bmesh y el operador |
| Subdivide | `subdivide_edges`: `cuts=0`, `smooth=0.0`, `use_grid_fill=False` | `subdivide`: `number_cuts=1`, `ngon=True` | n/a | `cuts=0` no hace nada (cubo: 6 caras antes y después, probado) |
| Loop cut | `subdivide_edgering`: `cuts=0`, `interp_mode='LINEAR'`, `smooth=0.0` | `subdivide_edgering`: `number_cuts=10` | n/a | El default del operador (10) y el de bmesh (0) están en extremos opuestos |
| Bridge | `bridge_loops`: `use_pairs=False`, `use_cyclic=False`, `use_merge=False`, `merge_factor=0.0`, `twist_offset=0` | `bridge_edge_loops`: `type=SINGLE` (vivo), `merge_factor=0.5`, `twist_offset=0`, `number_cuts=0`, `interpolation=PATH` (vivo) | n/a | Con 16 vs 8 aristas no lanza error y devuelve 24 caras irregulares (probado) |
| Grid fill | `grid_fill`: `use_interp_simple=False` | `fill_grid`: `span=1`, `offset=0`, `use_interp_simple=False` | n/a | En 5.3 sobre **un solo lazo cerrado** de 16 aristas devuelve 0 caras (probado) |
| Delete | `delete`: `context='VERTS'` | n/a | n/a | `delete(geom=caras)` con el contexto por defecto no borró nada (cubo: 6 caras antes y después, probado). Pasa `context='FACES'`, `'FACES_ONLY'`, `'EDGES'` según el caso |
| Extrude region | `extrude_face_region`: `use_keep_orig=False`, `use_normal_flip=False` | `extrude_region`: `use_normal_flip=False` | n/a | La cara original **queda dentro** (cubo: 11 caras y 4 aristas con 3+ caras, probado). Bórrala (`FACES_ONLY`) y recalcula normales |
| Mirror | `mirror`: `merge_dist=0.0`, `axis='X'` | n/a | `MIRROR`: `use_mirror_merge=True`, `merge_threshold=0.001`, `use_clip=False`, `use_axis=(True, False, False)` | Con `merge_dist=0` no se sueldan los vértices del plano |
| Primitivas | `create_cone/circle/cube/grid/uvsphere`: `segments=0`, `radius=0.0`, `size=0.0`, `cap_ends=False` | `primitive_*_add` con tamaños propios | n/a | Sin `segments` ni `radius` el resultado es vacío (`create_cone()` a secas: 0 verts, probado) |

## Sombreado y transformaciones (`bpy.ops.object` / `bpy.ops.mesh`) `[API 5.3]` (vivo)

| Operador | Defaults | Nota |
|---|---|---|
| `object.shade_smooth` | `keep_sharp_edges=True` | |
| `object.shade_smooth_by_angle` | `angle=0.5236` (30°), `keep_sharp_edges=True` | No agrega modificador |
| `object.shade_auto_smooth` | `use_auto_smooth=True`, `angle=0.5236` | Agrega el modificador NODES "Smooth by Angle" con `use_pin_to_last=True`; entradas `Input_1`=Angle, `Socket_1`=Ignore Sharpness |
| `object.transform_apply` | `location=True`, `rotation=True`, `scale=True`, `properties=True`, `corrective_flip_normals=True`, `isolate_users=False` | |
| `object.origin_set` | `type=GEOMETRY_ORIGIN`, `center=MEDIAN` | `type` también admite `ORIGIN_CURSOR`, `ORIGIN_CENTER_OF_MASS`, `ORIGIN_CENTER_OF_VOLUME` |
| `mesh.normals_make_consistent` | `inside=False` | |
| `mesh.set_sharpness_by_angle` | `angle=0.5236`, `extend=False` | |
| `mesh.delete_loose` | `use_verts=True`, `use_edges=True`, `use_faces=False` | |

## Defaults de modificadores que casi siempre hay que cambiar `[API 5.3]`

| Modificador | Default | Por qué cambiarlo |
|---|---|---|
| `BEVEL` | `width=0.1` m, `segments=1` | 10 cm es enorme para un prop; 1 segmento da un chaflán |
| `ARRAY` | `use_merge_vertices=False`, `merge_threshold=0.01`, `use_relative_offset=True`, `count=2` | Las copias que se tocan quedan sin soldar |
| `MIRROR` | `use_mirror_merge=True`, `merge_threshold=0.001`, `use_clip=False` | El merge de 1 mm puede soldar detalle fino cerca del plano; sin clip los vértices cruzan |
| `SOLIDIFY` | `thickness=0.01`, `offset=-1.0`, `use_rim=True`, `solidify_mode=EXTRUDE` | `offset=-1` crece hacia dentro de la normal |
| `SUBSURF` | `levels=1`, `render_levels=2`, `quality=3`, `use_creases=True`, `use_limit_surface=True`, `boundary_smooth=ALL` | `quality=3` satura todo crease ≥ 0.6 `[medido: lab E3b]` |
| `BOOLEAN` | `solver=EXACT`, `operation=DIFFERENCE`, `double_threshold=1e-6`, `use_self=False` | |
| `SCREW` | `steps=16`, `render_steps=16`, `angle=6.2832`, `use_merge_vertices=False` | Pocos pasos para un torno liso |
| `WEIGHTED_NORMAL` | `weight=50`, `mode=FACE_AREA`, `keep_sharp=False` | Activa `keep_sharp` |
| `EDGE_SPLIT` | `split_angle=0.5236` | |
| `TRIANGULATE` | `quad_method=SHORTEST_DIAGONAL` | |

## Tabla de herramientas: herramienta → cuándo → error típico → bmesh

Usa siempre los parámetros explícitos de la tabla de arriba. "Probado" = reproducido en 5.3 (ver `scripts/safe_ops.py --demo`).

| Herramienta (GUI) | Cuándo | Error típico | `bmesh.ops` / wrapper |
|---|---|---|---|
| Extrude Region (`E`) | Sacar un volumen de una cara o región (brazo, saliente, pieza) | Deja la cara original dentro como cara interna: aristas con 3+ caras (probado). En regiones no convexas o en "L" las normales salen volteadas `[consenso]` | `extrude_face_region(geom=faces)` + `translate` + `delete(context='FACES_ONLY')` de las originales + `recalc_face_normals`; wrapper `extrude_faces` |
| Extrude Individual Faces | Varias caras con su propia normal (rejilla de pinchos, paneles) | Cada cara sale como pieza aparte con paredes propias; para una región continua usa `extrude_face_region` `[consenso]` | `extrude_discrete_faces(faces=…)` |
| Extrude Edges / Vertices | Aleta, borde, tubo desde un perfil | Las caras nuevas nacen con área 0 hasta que mueves los vértices nuevos `[derivado]` | `extrude_edge_only(edges=…)`, `extrude_vert_indiv(verts=…)` |
| Inset Region (`I`) | Marco, cavidad, base de un saliente | Grosor mayor que la mitad de la cara colapsa o invierte el inset `[consenso]`; sin `use_even_offset` se estrecha en las esquinas | `inset_region(faces=…, use_even_offset=True, use_interpolate=True, thickness, depth)`; wrapper `inset` |
| Inset Individual | Un marco por cada cara | Igual que arriba `[consenso]` | `inset_individual(faces=…, …)`; wrapper `inset(individual=True)` |
| Bevel (`Ctrl+B`) | Cantos que cogen luz; soporte para Subsurf | Sin `clamp_overlap` los biseles anchos se solapan; en bmesh bisela vértices en vez de aristas (probado) | `bevel(geom=edges, offset, segments, profile, affect='EDGES', clamp_overlap=True, loop_slide=True, …)`; wrapper `bevel_edges` |
| Loop Cut (`Ctrl+R`) | Añadir un bucle de forma, deformación o soporte | `cuts=0` (default bmesh) no hace nada; `edges` debe ser un anillo de aristas paralelas | `subdivide_edgering(edges=ring, cuts=1, interp_mode='LINEAR', smooth=0.0, profile_shape='SMOOTH')` |
| Subdivide | Densidad uniforme en una zona | `cuts=0` no hace nada (probado); crea n-gons/triángulos en los vecinos si no se subdividen todos | `subdivide_edges(edges=…, cuts=1, use_grid_fill=True)` |
| Bridge Edge Loops | Unir dos aberturas (tubo, tapa de pierna) | Con cuentas distintas (16 vs 8) no hay error y sale un puente irregular (probado); los bucles deben compartir sentido para no torcerse `[consenso]` | `bridge_loops(edges=a+b, use_pairs=False, use_cyclic=False, use_merge=False)`; wrapper `bridge` rechaza cuentas distintas |
| Grid Fill | Rellenar un hueco con quads entre dos bucles | Sobre un solo lazo cerrado devuelve 0 caras en 5.3 (probado) | `grid_fill(edges=…)`: comprueba `len(res['faces'])`. Para tapas: wrapper `cap_ring_ngon` |
| Spin / Lathe | Objetos de revolución (copa, botella, rueda) | Sin `steps` no crea nada; sin `use_merge` duplica la costura (probado) | `spin(geom=verts+edges, cent, axis, angle=2π, steps=32, use_merge=True)`; wrapper `spin_profile` |
| Dissolve Verts/Edges/Faces (`Ctrl+X`) | Quitar un bucle o vértice sin dejar agujero | Los n-gons resultantes pueden quedar no planos `[derivado]`: la fusión de caras no mueve vértices | `dissolve_verts`, `dissolve_edges(use_verts=True)`, `dissolve_faces(use_verts=False)` |
| Limited Dissolve | Simplificar caras casi coplanares tras un boolean | Ángulo 0 no disuelve nada (probado) | `dissolve_limit(angle_limit=radians(5), verts=…, edges=…, delimit={'NORMAL'})`; wrapper `limited_dissolve` |
| Merge by Distance | Soldar dobles tras un boolean, mirror o import | `dist=0` no fusiona nada (probado) | `remove_doubles(verts=…, dist=1e-4)`; wrapper `merge_doubles` |
| Poke Faces | Abanico de triángulos desde el centro de una cara | Crea triángulos: no en zonas que se subdividen | `poke(faces=…, center_mode='MEDIAN_WEIGHTED', offset=0.0)` |
| Triangulate | Export a motor o antes de bake | El modificador y bmesh cortan los quads distinto (SHORTEST_DIAGONAL vs BEAUTY) | `triangulate(faces=…, quad_method='BEAUTY', ngon_method='BEAUTY')` |
| Mirror | Simetría real en la malla | `merge_dist=0` deja costura en el plano; el original se conserva | `mirror(geom=…, axis='X', merge_dist=1e-4)` |
| Edge Slide / Vertex Slide / Shrink-Fatten | Mover un bucle a lo largo de la forma | No existe `bmesh.ops` equivalente | Mueve `v.co` a mano (interpola entre vecinos o desplaza a lo largo de la normal) |
