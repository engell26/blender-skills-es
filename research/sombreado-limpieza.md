# Investigación: normales, shading, limpieza (rondas 1–2)

## Verificado en local, Blender 5.3 (apidump + chk_shade.py)

### Normales y shading
- `bpy.ops.object.shade_auto_smooth(use_auto_smooth=True, angle=30°)`
  - Agrega un modificador NODES "Smooth by Angle" y lo fija al final del stack.
  - Entradas: `Input_1` = Angle (0.5236 rad), `Socket_1` = Ignore Sharpness (False).
- `bpy.ops.object.shade_smooth_by_angle(angle=30°, keep_sharp_edges=True)`: no agrega modificador. Marca las aristas como sharp.
- `bpy.ops.object.shade_smooth/shade_flat(keep_sharp_edges=True)`.
- `bpy.ops.object.transform_apply(location, rotation, scale, properties, corrective_flip_normals=True)`.
- `bpy.ops.object.origin_set(type=GEOMETRY_ORIGIN, center=MEDIAN)`.
- `bpy.ops.mesh`:
  - `remove_doubles(threshold=0.0001, use_centroid=True)`
  - `dissolve_degenerate(threshold=0.0001)`
  - `dissolve_limited(angle_limit=5°, delimit={NORMAL})`: el default es **5°, no 30**.
  - `normals_make_consistent(inside=False)`
  - `set_sharpness_by_angle(angle=30°)`
  - `faces_shade_flat/smooth`
  - `flip_normals`, `point_normals`, `set_normals_from_faces`, `smooth_normals`
  - No existe `mesh.shade_smooth_by_angle`.

### Modificadores
- EDGE_SPLIT: `split_angle=30°`.
- WEIGHTED_NORMAL: `mode=FACE_AREA` (FACE_AREA | CORNER_ANGLE | FACE_AREA_WITH_ANGLE), `keep_sharp=False`.
- NORMAL_EDIT: `mode=RADIAL`.
- BEVEL: `limit_method=ANGLE`, `angle_limit=30°`, `miter_outer=MITER_SHARP`.

### bmesh.ops
- `recalc_face_normals(faces)`
- `remove_doubles(verts, dist=0.0)`: hay que **pasar dist=0.0001**.
- `dissolve_degenerate(dist=0.0)`
- `dissolve_limit(angle_limit=0.0)`
- `triangulate(quad_method=BEAUTY, ngon_method=BEAUTY)`

### Atributos de una malla nueva
- position, .edge_verts, .corner_vert, .corner_edge, UVMap.
- Sharp y crease solo existen si se crean: `sharp_edge`, `sharp_face`, `crease_edge`, `crease_vert`. Verificar en el laboratorio.

## Web
- **4.1:** se eliminaron `use_auto_smooth` y `auto_smooth_angle`. El estado base equivale al Auto Smooth 180° de antes; la nitidez la controlan los atributos `sharp_edge`/`sharp_face`. Fuente: julianeisel.github.io/wiki.blender.org-dump/wiki/Reference/Release_Notes/4.1/Python_API.html y …/4.1/Modeling.html.
- **4.2:** Shade Auto Smooth agrega Smooth by Angle fijado al final y quita los anteriores. Fuente: PR projects.blender.org/blender/blender/pulls/121494.
- **Auto Smooth (nodo) por encima de Weighted Normal** en 4.1+. Fuentes: issues 116395 y 121620.
- **Escala negativa invierte normales.** Fuentes: issue 47490, T37652.
- **Face Orientation:** azul es afuera, rojo es adentro (all3dp).
- **Unity** (docs.unity.com … creating-dccassets/preparing):
  - 1 m = 1 unidad. FBX usa escala 0.01 por defecto; .blend usa 1.
  - Usar Convert Units.
  - Revisar el tamaño del archivo y reimportar para verificar.
- **Godot:** `root_scale` = 1.0. "Apply Root Scale".
- **glTF 2.0 §3.4:** sistema dextrógiro, +Y arriba, +Z adelante, −X derecha.
