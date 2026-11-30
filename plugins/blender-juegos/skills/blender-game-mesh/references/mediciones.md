# Mediciones propias (Blender 5.3.0, headless)

Copiadas de los experimentos para que la skill sea autónoma. Léela cuando discutas un número de `SKILL.md`.

## L1: vértices GPU

Definición: tuplas únicas (vértice, normal de esquina redondeada a 1e-4, UV a 1e-5 si hay) sobre todas las esquinas. Configs: a todo smooth; b todo flat; c smooth + Smooth by Angle 30°; d = c + Smart UV Project (66°, margen 0,02); e = c + costuras exactamente sobre las aristas duras + unwrap ANGLE_BASED.

| malla | verts Blender | tris | a smooth | b flat | c SbA 30° | d + Smart UV | e + costuras en duras |
|---|---|---|---|---|---|---|---|
| cubo | 8 | 12 | 8 | 24 | 24 | 24 | 24 |
| cilindro 8 | 16 | 28 | 16 | 48 | 48 | 48 | 48 |
| cilindro 16 | 32 | 60 | 32 | 96 | 64 | 72 | 64 |
| cilindro 32 | 64 | 124 | 64 | 192 | 128 | 136 | 128 |
| prop (cubo con insets) | 32 | 66 | 32 | 98 | 98 | 100 | 108 |

Lectura: las costuras sobre aristas duras no añaden vértices (cubo, cilindros: e = c); el Smart UV Project corta en otros sitios y suma (cilindro 16: 72 contra 64); las islas en anillo del prop suman 10 (98 → 108). GPU/tris del prop: 1,48 (b, c) y 1,64 (e). El GLB de ese prop tiene POSITION count 108, igual a la cuenta GPU `[medido: lab M5]`.

## L4: shading de low poly (desviación de la normal de esquina frente a la cara)

| forma | todo smooth | Smooth by Angle 30° | SbA 30° + Weighted Normal |
|---|---|---|---|
| cubo | 54,7° | 0° | 0° |
| cilindro 6 (tapas / laterales) | 52,4° / 46,7° | 0° / 0° | 0° / 0° |
| cilindro 8 | 50,9° / 44,2° | 0° / 0° | 0° / 0° |
| cilindro 12 | 49,2° / 43,0° | 0° / **15°** | 0° / 15° |
| cilindro 16 | 48,3° / 43,0° | 0° / 11,25° | 0° / 11,25° |

El ángulo entre caras laterales vecinas es 360/N: 60° (6), 45° (8), 30° (12), 22,5° (16). A 30° exactos (12 lados) Smooth by Angle no parte; por eso las caras laterales se desvían 15° y quedan suaves. Para ver facetas en cilindros de 12 lados, usa 31–35°.

## M3: padding frente a mips

Atlas de celdas cuadradas con colores saturados, cadena de mips 2×2 hasta 1×1, muestreo bilineal en el centro de cada celda; limpio = error RGB < 0,02. Resultado: una celda de c px queda limpia hasta el mip log2(c) (1 px sangra desde el mip 1; 2 px, mip 1; 4 px, mip 2; 8 px, mip 3; 16 px, mip 4), para atlas de 64 y 256 px. Nearest sobre el mip 0 no sangra nunca. Regla: hueco o celda ≥ 2^k px para k mips limpios.

## M6: defaults de Blender 5.3 (leídos por introspección)

| Ítem | Default |
|---|---|
| Modificador Triangulate | `quad_method=SHORTEST_DIAGONAL`, `ngon_method=BEAUTY`, `min_vertices=4`, `keep_custom_normals=False` |
| Weighted Normal | `weight=50`, `mode=FACE_AREA`, `thresh=0.01`, `keep_sharp=False` |
| `object.shade_smooth_by_angle` | `angle=30°`, `keep_sharp_edges=True` |
| `uv.smart_project` | `angle_limit=66°`, `island_margin=0` |
| `uv.unwrap` | `method=CONFORMAL`, `margin=0.001` |
| `uv.pack_islands` | `margin=0.001`, `margin_method=SCALED` |
| Bake (`scene.render.bake`) | `margin=16`, `margin_type=ADJACENT_FACES`, `use_cage=False`, `cage_extrusion=0`, `max_ray_distance=0`, `normal_space=TANGENT`, `normal_r/g/b = POS_X/POS_Y/POS_Z` (verde Y+) |

## M5: verificación de exportación

- GLB: POSITION count de un prop = vértices GPU (108); un cubo de 2 m con el objeto en z=1 da la traslación en el nodo y un accessor ±1; con los vértices desplazados, el accessor lleva el offset.
- FBX: defaults de `export_scene.fbx` leídos del operador (`apply_scale_options=FBX_SCALE_NONE`, `mesh_smooth_type=OFF`, `use_triangles=False`, `add_leaf_bones=True`). Reimportando en Blender con y sin Triangulate Faces, con y sin Weighted Normal, la diferencia máxima de normales por esquina fue 0,015° y 0 esquinas sin emparejar: el bug T100334 no se reproduce en 5.3.
