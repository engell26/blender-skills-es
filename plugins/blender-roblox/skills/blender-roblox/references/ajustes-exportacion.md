# Ajustes de exportación Blender 5.3 → Roblox

Nombres y defaults verificados con `bpy.ops.export_scene.fbx.get_rna_type().properties` (y el equivalente de gltf) en Blender 5.3.0 `[API 5.3]`. "Recomendado" = lo que aplica `scripts/roblox_export.py`. Léela cuando cambies un ajuste o debas explicar uno.

## A. FBX (`bpy.ops.export_scene.fbx`)

| UI | Parámetro | Default 5.3 | Recomendado | Nota |
|---|---|---|---|---|
| Limit to Selected | `use_selection` | False | True | `[fuente: art-blender]` |
| Object Types | `object_types` | todos (incl. CAMERA, LIGHT, OTHER) | `{'MESH','ARMATURE','EMPTY'}` | quita cámara y luz `[consenso]` |
| Custom Properties | `use_custom_props` | False | True solo en avatar | `[fuente: character-bodies-export]` |
| Scale | `global_scale` | 1.0 | 1.0 | 0.01 solo con la alternativa de la regla 5 |
| Apply Unit | `apply_unit_scale` | True | True | |
| Apply Scalings | `apply_scale_options` | `FBX_SCALE_NONE` | **`FBX_SCALE_UNITS`** | valores: NONE, UNITS, CUSTOM, ALL. NONE da `Lcl Scaling` 100 `[probado: export 5.3]` |
| Forward | `axis_forward` | `-Z` | `-Z` | la doc dice `Z`; ver regla 6 y la prueba en Studio |
| Up | `axis_up` | `Y` | `Y` | |
| Apply Transform | `bake_space_transform` | False | False | experimental `[consenso]` |
| Apply Modifiers | `use_mesh_modifiers` | True | True | aplica Smooth by Angle, Weighted Normal, Mirror `[probado: export 5.3]` |
| Smoothing | `mesh_smooth_type` | `OFF` (Normals Only) | `OFF` | normales por esquina |
| Subdivision | `use_subsurf` | False | False | |
| Loose Edges | `use_mesh_edges` | False | False | |
| Triangulate Faces | `use_triangles` | False | **True** | tú decides la triangulación `[consenso]` |
| Tangent Space | `use_tspace` | False | True con normal map | exige UV; tris o quads `[fuente: MaterialVariant]` |
| Vertex Colors | `colors_type` | `SRGB` | `SRGB` | `prioritize_active_color` False |
| Leaf bones | `add_leaf_bones` | **True** | **False** | `[fuente: export-requirements]` |
| Bone axes | `primary_bone_axis` / `secondary_bone_axis` | Y / X | Y / X | |
| Only Deform Bones | `use_armature_deform_only` | False | False | True si hay bones de control |
| Bake Animation | `bake_anim` | **True** | **False** en props | `[fuente: export-requirements]` |
| Avatar animado | `bake_anim_use_nla_strips`, `bake_anim_use_all_actions`, `bake_anim_force_startend_keying`, `bake_anim_simplify_factor` | True, True, True, 1.0 | False, False, False, 0.0 | `[fuente: character-bodies-export]` |
| Path Mode | `path_mode` | `AUTO` | **`COPY`** | |
| Embed Textures | `embed_textures` | False | **True** | solo exporta las texturas conectadas al Principled `[probado: export 5.3]` |

Probado con un cubo 2×3×4 (tabla de `Lcl Scaling` y `UnitScaleFactor`): `FBX_SCALE_NONE` → Lcl 100 y UnitScaleFactor 1 (×100 en Studio); `FBX_SCALE_UNITS` → Lcl 1 y UnitScaleFactor 100; `FBX_SCALE_NONE` + `global_scale=0.01` → Lcl 1; `FBX_SCALE_ALL` → Lcl 1. Studio, con Scale Unit = Stud, lee las unidades del archivo como studs y no aplica `UnitScaleFactor` `[probado: export 5.3]` `[derivado]`. El eje sale `UpAxis=1`, `FrontAxis=2`, con `Lcl Rotation (-90,0,0)` en `-Z` y `(90,0,180)` en `Z` `[probado: export 5.3]`.

## B. glTF 2.0 (`bpy.ops.export_scene.gltf`)

| UI | Parámetro | Default 5.3 | Recomendado |
|---|---|---|---|
| Format | `export_format` | (enum dinámico) | `'GLB'` (un solo archivo con texturas embebidas) |
| Limit to Selected | `use_selection` | False | True |
| +Y Up | `export_yup` | True | True |
| Apply Modifiers | `export_apply` | **False** | **True** (sin él se pierden las aristas duras) |
| Normals | `export_normals` | True | True |
| Tangents | `export_tangents` | False | True con normal map |
| Vertex Color | `export_vertex_color` | `MATERIAL` | `ACTIVE` si hay color attribute sin material (otros: NAME, NONE) |
| Active colour sin material | `export_active_vertex_color_when_no_material` | True | True |
| Materials | `export_materials` | `EXPORT` | `EXPORT` |
| Images | `export_image_format` | `AUTO` | `AUTO` |
| Animation | `export_animations` | True | False en props |
| Skinning | `export_skins`, `export_influence_nb` | True, 4 | True, 4 |
| Cámaras, luces | `export_cameras`, `export_lights` | False, False | False |

`[probado: export 5.3]`: con `export_apply=False` las aristas duras de Smooth by Angle no llegan (`[fuente: devforum-gltf-normals]`); el recuento POSITION del GLB iguala el de vértices GPU de la malla `[medido: lab M5]`.

## C. OBJ

Solo mallas simples de un objeto, sin rig ni PBR; el tamaño es 1:1 en unidades de Blender `[fuente: 3d-importer]`. Forward −Z, Up Y, triangula o deja quads, y lleva el .mtl y la textura junto al .obj `[consenso]`. No hay script de verificación para OBJ.

## D. Antes de exportar (Blender)

`Ctrl+A > All Transforms`; origen en el pivote deseado; Shift+N; Merge by Distance; separar por material; un UV map; Principled BSDF con Image Texture en Base Color/Metallic/Roughness y Normal Map (Non-Color) `[fuente: assign-textures]`. Detalles de limpieza: `blender-mesh-hygiene`.

## E. Importer de Studio (File > Import)

- File General: Import Only As Model ON (OFF si quieres assets separados para reutilizar); Upload to Roblox OFF mientras iteras; Insert Using Scene Position ON para conservar la posición de Blender; Set Pivot to Scene Origin ON (default).
- File Transform: World Forward = Front, World Up = Top.
- File Geometry: **Scale Unit = Stud**, Merge Meshes OFF, Invert Negative Faces OFF (ON solo si llegan caras invertidas).
- Object Geometry: Make Double Sided OFF salvo cards (hojas, pelo); Ignore Vertex Colors OFF si usas paleta por vértice; Use Imported Pivot ON.
- Después: `MeshPart.Color` 255,255,255 si hay vertex color; CollisionFidelity Box/Hull; RenderFidelity Automatic; Anchored en escenografía.
- Quick Import (Alt+M) usa los defaults y no admite animación. El Asset Manager (bulk) no admite mallas con rig, skin ni animación. `[fuente: importer]` `[fuente: meshes-doc]`
- Normales invertidas: Shift+N en Blender; Invert Negative Faces es un parche; Make Double Sided cuesta rendimiento. `[fuente: importer]`
- Bug de Studio, no del cliente: mallas smooth corruptas fuera de Precise por Settings > MeshPartDetailLevel = Level04; ponlo en DistanceBased. `[fuente: devforum-detaillevel]`
