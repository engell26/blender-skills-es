# Investigación: hard surface (rondas 1–2)

Polycount (incluido el hilo de FrankPolygon), Stack Exchange y el manual devolvieron 403 o ECONNREFUSED. No hay cifras de practicantes verificadas, así que los números salen de la API, del laboratorio (lab/ E4 y E7) o de una derivación geométrica marcada como tal.

## API verificada (apidump, Blender 5.3)
- **BEVEL:**
  - `width=0.1` con `offset_type=OFFSET`, `segments=1`, `profile=0.5` (0.5 = redondo, 1.0 = chaflán; fuente: blenderbasecamp).
  - `limit_method=ANGLE` con `angle_limit=30°`.
  - `use_clamp_overlap=True`, `harden_normals=False`, `loop_slide=True`, `vmesh_method=ADJ`.
- **WEIGHTED_NORMAL:** `weight=50`, `mode=FACE_AREA`, `thresh=0.01`, `keep_sharp=False`, `use_face_influence=False`.
- **BOOLEAN:** `solver=EXACT` (opciones FLOAT, EXACT, MANIFOLD), `use_self=False`, `use_hole_tolerant=False`.
  - En 4.5 se agregó MANIFOLD y "Fast" pasó a llamarse "Float" (cgchannel 2025/07, 80.lv).
  - MANIFOLD exige mallas cerradas (watertight).
- **TRIANGULATE:** `quad=SHORTEST_DIAGONAL`, `ngon=BEAUTY`, `keep_custom_normals=False`.
- **Otros:** `primitive_cylinder_add` usa `vertices=32` por defecto. Existen `mesh.intersect_boolean` y `mesh.mod_weighted_strength`.

## Web
- Harden Normals con Weighted Normal funciona sin auto smooth. Sharp no es lo mismo que Crease. Fuente: blenderartists /t/blender-4-1-auto-smooth-is-now-a-modifier-only/1488922.
- Auto Smooth pasó a ser un node group en 4.1 (release notes 4.1).

## Sin fuente
- Bevel de 0.001–0.005 m con 2–3 segmentos.
- Merge by distance a 0.001.
- Segmentos de cilindro en múltiplos de 4. Se puede **derivar**: con N%4==0 hay vértices sobre los ejes ±X y ±Y, así que los cortes del Mirror y las intersecciones perpendiculares coinciden con los vértices.
- Face weighted normals (Polycount, EarthQuake), visto solo en snippet: en caras grandes las normales quedan perpendiculares y el gradiente se va a los biseles.
