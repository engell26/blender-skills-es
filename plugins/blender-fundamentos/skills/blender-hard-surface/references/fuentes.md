# Fuentes de blender-hard-surface

`[leído]` = página abierta. `[snippet]` = solo resultado de búsqueda. Polycount (incluido el hilo de FrankPolygon), Stack Exchange y el manual devolvieron 403 o ECONNREFUSED al investigar, así que no hay cifras de practicantes verificadas. Donde no hay URL completa, se dice. No se inventan URLs.

## Medido o verificado en local (Blender 5.3.0)
- **lab E4 y E7:** `lab/subd_lab.py`, resultados en `references/mediciones.md`.
- **API 5.3:** introspección local (volcado de `bpy.types` y `bmesh.ops`):
  - Bevel: `width=0.1`, `offset_type=OFFSET`, `segments=1`, `profile=0.5`, `limit_method=ANGLE`, `angle_limit=30°`, `use_clamp_overlap=True`, `harden_normals=False`, `loop_slide=True`, `vmesh_method=ADJ`.
  - Weighted Normal: `weight=50`, `mode=FACE_AREA`, `thresh=0.01`, `keep_sharp=False`, `use_face_influence=False`.
  - Boolean: `solver=EXACT` (FLOAT, EXACT, MANIFOLD), `use_self=False`, `use_hole_tolerant=False`.
  - Triangulate: `quad=SHORTEST_DIAGONAL`, `ngon=BEAUTY`. `primitive_cylinder_add`: `vertices=32`.
  - `bpy.ops.object.shade_auto_smooth(angle=0.5236)` agrega un modificador NODES "Smooth by Angle" (entradas `Input_1` = Angle, `Socket_1` = Ignore Sharpness).
- **shading_audit --demo:** orden de Smooth by Angle y Weighted Normal (22.75° y 0.0°); `shade_auto_smooth` deja el modificador con `use_pin_to_last`.

## Web
- **blenderbasecamp** `[snippet]` — sin URL guardada. Profile 0.5 = redondo, 1.0 = chaflán.
- **issues 116395 y 121620** `[snippet]` — issues del repositorio de Blender (projects.blender.org/blender/blender/issues/116395 y …/121620; URLs armadas con el número, no abiertas). Smooth by Angle (nodo) por encima de Weighted Normal en 4.1+.
- **blenderartists 1488922** `[snippet]` — https://blenderartists.org/t/blender-4-1-auto-smooth-is-now-a-modifier-only/1488922 (ruta tal como quedó en las notas). Harden Normals con Weighted Normal funciona sin auto smooth; Sharp no es lo mismo que Crease.
- **cgchannel 4.5** `[snippet]` — cgchannel.com, artículo de 2025/07 sobre Blender 4.5 (URL completa no conservada), y 80.lv. En 4.5 se agregó el solver MANIFOLD y "Fast" pasó a llamarse "Float". MANIFOLD exige mallas cerradas.
- **Release notes 4.1** — julianeisel.github.io/wiki.blender.org-dump/wiki/Reference/Release_Notes/4.1/Python_API.html. Auto Smooth pasó a ser un node group.
- **Face weighted normals (Polycount, EarthQuake)** `[snippet]` — en caras grandes las normales quedan perpendiculares y el gradiente se va a los biseles. Es la idea detrás de la regla 8; no se cita con cifras.

## Sin fuente (no citar como regla)
- Bevel de 0.001–0.005 m con 2–3 segmentos; merge by distance a 0.001.
- Umbrales de `shading_audit.py` (5° de desviación, 5 % de ancho de bevel, 1 % de planaridad): son nuestros, `[consenso]`.
- N múltiplo de 4: derivado (con N % 4 == 0 hay vértices sobre ±X y ±Y).
