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

