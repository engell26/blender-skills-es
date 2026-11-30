# Fuentes: blender-mesh-hygiene

Esta skill es autocontenida: los hechos que usa están copiados aquí. Etiquetas de `SKILL.md`: `[API 5.3]` = introspección local
de Blender 5.3 (o `bl_rna`/ejecución real); `[fuente: nombre]` = una fila de abajo; `[derivado]` = cálculo mostrado en la regla;
`[consenso]` = práctica común sin fuente verificada.

## URLs

| Etiqueta | Qué respalda | URL |
|---|---|---|
| 4.1 Python API notes | Se eliminaron `use_auto_smooth` y `auto_smooth_angle`; la nitidez vive en los atributos `sharp_edge` / `sharp_face`; el estado base equivale al Auto Smooth 180° anterior | https://julianeisel.github.io/wiki.blender.org-dump/wiki/Reference/Release_Notes/4.1/Python_API.html |
| 4.1 Modeling notes | Mismo cambio, desde el lado del modelado | `julianeisel.github.io/wiki.blender.org-dump/wiki/Reference/Release_Notes/4.1/Modeling.html` (ruta tomada de la investigación; no reabierta) |
| PR 121494 | 4.2: Shade Auto Smooth agrega "Smooth by Angle" fijado al final y quita los anteriores | https://projects.blender.org/blender/blender/pulls/121494 |
| issues 116395 / 121620 | Smooth by Angle (nodo) por encima de Weighted Normal en 4.1+ | repositorio `blender/blender` en projects.blender.org, números 116395 y 121620 (URL exacta no capturada en la investigación) |
| issue 47490 / T37652 | La escala negativa invierte las normales | repositorio `blender/blender` en projects.blender.org, números 47490 y T37652 (URL exacta no capturada) |
| all3dp | Face Orientation: azul = afuera, rojo = adentro | artículo de all3dp sobre normales invertidas (URL no capturada en la investigación) |
| Unity docs | 1 m = 1 unidad; FBX entra a escala 0.01 por defecto, .blend a 1; usar Convert Units; revisar tamaño de archivo y reimportar | `docs.unity.com` … `creating-dccassets/preparing` (URL truncada en la investigación) |
| Godot docs | `root_scale` = 1.0; opción "Apply Root Scale" | documentación de importación de escenas de Godot (URL no capturada) |
| glTF 2.0 §3.4 | Sistema dextrógiro, +Y arriba, +Z adelante, −X derecha | https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html (URL canónica de la especificación; la investigación solo citó la sección) |

## Hechos de la API 5.3 usados en las reglas (verificados en local)

- `bpy.ops.object.shade_auto_smooth(use_auto_smooth=True, angle=0.5236)`: agrega un modificador NODES llamado "Smooth by Angle" (grupo de nodos "Smooth by Angle") con `use_pin_to_last=True`. Entradas del grupo: `Input_1` = Angle, `Socket_1` = Ignore Sharpness.
- `bpy.ops.object.shade_smooth_by_angle(angle=0.5236, keep_sharp_edges=True)`: no agrega modificador.
- `bpy.ops.object.shade_smooth/shade_flat(keep_sharp_edges=True)`; `bpy.ops.mesh.set_sharpness_by_angle(angle=0.5236, extend=False)`.
- `bpy.ops.object.transform_apply(location=True, rotation=True, scale=True, properties=True, corrective_flip_normals=True, isolate_users=False)`.
- `bpy.ops.object.origin_set(type='GEOMETRY_ORIGIN', center='MEDIAN')`; `type` admite `GEOMETRY_ORIGIN`, `ORIGIN_GEOMETRY`, `ORIGIN_CURSOR`, `ORIGIN_CENTER_OF_MASS`, `ORIGIN_CENTER_OF_VOLUME`; `center` admite `MEDIAN`, `BOUNDS`.
- `bpy.ops.mesh.remove_doubles(threshold=0.0001, use_centroid=True)`; `bpy.ops.mesh.dissolve_degenerate(threshold=0.0001)`; `bpy.ops.mesh.dissolve_limited(angle_limit=0.0873 (5°), delimit={NORMAL})`; `bpy.ops.mesh.normals_make_consistent(inside=False)`; `bpy.ops.mesh.delete_loose(use_verts=True, use_edges=True, use_faces=False)`.
- `bmesh.ops.remove_doubles(verts, use_connected=False, dist=0.0)`; `bmesh.ops.dissolve_degenerate(dist=0.0, edges=[])`; `bmesh.ops.dissolve_limit(angle_limit=0.0, …)`; `bmesh.ops.recalc_face_normals(faces)`; `bmesh.ops.find_doubles(verts, dist=0.0)`.
- Una malla recién creada solo trae `position`, `.edge_verts`, `.corner_vert`, `.corner_edge`, `UVMap`; `sharp_edge`, `sharp_face`, `crease_edge`, `crease_vert` existen solo si algo los crea. Una malla creada con `from_pydata` y sombreado plano trae `sharp_face`.
- `bmesh.from_mesh` conserva caras duplicadas que comparten vértices (probado: 2 polígonos sobre los mismos 4 vértices → 2 caras).
- Tabla completa de defaults trampa: `bmesh-vs-ops.md`.

## Verificaciones de `scripts/mesh_audit.py --demo`

Malla adversaria (cubo con cara duplicada, cara volteada, vértice suelto, escala (−1, 1, 1) y vértice a 5e-5 de otro) y un cubo cerrado con todas las caras al revés (volumen firmado −8). Los JSON están en el reporte de construcción.
