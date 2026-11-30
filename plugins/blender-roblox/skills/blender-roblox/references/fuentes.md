# Fuentes de blender-roblox

Investigado el 2026-11-29 con Blender 5.3.0. Las páginas de create.roblox.com se leyeron en su versión `.md` oficial (`/docs/en-us/<ruta>.md`). Casi todas llevan `last_updated: 2026-11-24`: parece fecha de reconstrucción del sitio, no de revisión, así que no garantiza que el dato sea reciente. `[leído]` = página completa; `[snippet]` = solo resultado de búsqueda (no verificado en la página).

## Documentación oficial de Roblox (base: https://create.roblox.com/docs/en-us)

| Etiqueta | URL | Estado |
|---|---|---|
| importer | https://create.roblox.com/docs/en-us/studio/importer | leído |
| 3d-importer | https://create.roblox.com/docs/en-us/art/modeling/3d-importer | leído |
| art-blender | https://create.roblox.com/docs/en-us/art/blender | leído (sección Vertex painting incluida) |
| export-requirements | https://create.roblox.com/docs/en-us/art/modeling/export-requirements | leído |
| assign-textures | https://create.roblox.com/docs/en-us/art/modeling/assign-textures | leído |
| reimport | https://create.roblox.com/docs/en-us/art/modeling/reimport | leído |
| modeling-specs | https://create.roblox.com/docs/en-us/art/modeling/specifications | leído |
| texture-specs | https://create.roblox.com/docs/en-us/art/modeling/texture-specifications | leído |
| surface-appearance | https://create.roblox.com/docs/en-us/art/modeling/surface-appearance | leído |
| blender-configurations | https://create.roblox.com/docs/en-us/art/characters/creating/blender-configurations | leído (la cita sobre el ×100 de FBX es snippet) |
| onboarding-artists | https://create.roblox.com/docs/en-us/onboarding/artists | leído |
| meshes-doc | https://create.roblox.com/docs/en-us/parts/meshes | leído |
| physics-units | https://create.roblox.com/docs/en-us/physics/units | leído |
| beyond-the-dark | https://create.roblox.com/docs/en-us/resources/beyond-the-dark/building-architecture | leído |
| assemble-modular | https://create.roblox.com/docs/en-us/tutorials/use-case-tutorials/modeling/assemble-modular-environments | leído |
| design | https://create.roblox.com/docs/en-us/performance-optimization/design | leído |
| improve | https://create.roblox.com/docs/en-us/performance-optimization/improve | leído |
| streaming | https://create.roblox.com/docs/en-us/workspace/streaming | leído |
| slim | https://create.roblox.com/docs/en-us/workspace/streaming/slim | leído |
| RenderFidelity | https://create.roblox.com/docs/en-us/reference/engine/enums/RenderFidelity | leído |
| BasePart | https://create.roblox.com/docs/en-us/reference/engine/classes/BasePart | leído |
| MaterialVariant | https://create.roblox.com/docs/en-us/reference/engine/classes/MaterialVariant | leído |
| character-bodies | https://create.roblox.com/docs/en-us/avatar/character-bodies/specifications | leído |
| character-bodies-export | https://create.roblox.com/docs/en-us/avatar/character-bodies/export | leído |
| rigid-accessories | https://create.roblox.com/docs/en-us/avatar/rigid-accessories/specifications | leído |
| layered-accessories | https://create.roblox.com/docs/en-us/avatar/layered-accessories/specifications | leído |
| validation-system | https://create.roblox.com/docs/en-us/marketplace/validation-system | leído |
| avatar-setup | https://create.roblox.com/docs/en-us/avatar-setup | leído |

## DevForum y código (base: https://devforum.roblox.com/t)

| Etiqueta | URL | Estado |
|---|---|---|
| universal-importer | https://devforum.roblox.com/t/studio-beta-universal-importer-import-images-audio-video-and-3d-in-one-place/4316127 | leído, 2026-01-30 (Scale Unit Meter en glTF; lotes de 50 o más vacíos) |
| devforum-gltf-beta | https://devforum.roblox.com/t/3d-importer-support-for-gltf-files-beta/2320761 | leído, 2023-05-05 ("21K I think"; cubo 8 vértices en el editor y 24 en Roblox) |
| devforum-gltf-normals | https://devforum.roblox.com/t/gltf-importer-invalid-normals/2612421 | leído, 2023-09-22 (Smooth by Angle sin Apply Modifiers) |
| devforum-smooth-flat | https://devforum.roblox.com/t/smooth-shaded-versus-flat-shaded-meshes-for-and-against/2769886 | leído, 2023-12-30 |
| devforum-import-recap | https://devforum.roblox.com/t/3d-import-recap-jul-oct-2024/3257518 | leído, 2024-11-13 (nombres de más de 50 caracteres) |
| devforum-4k | https://devforum.roblox.com/t/4k-texture-rendering/4316229 | leído, 2026-01-30 |
| devforum-vertexcolor | https://devforum.roblox.com/t/3050119 | leído (staff, 2024-07-02: el vertex color se multiplica por MeshPart.Color) |
| devforum-optimization | https://devforum.roblox.com/t/real-world-building-and-scripting-optimization-for-roblox/3127146 | leído, 2024-08-20 (500k triángulos y 500 draw calls: opinión de la comunidad) |
| devforum-detaillevel | https://devforum.roblox.com/t/smoothed-mesh-looks-corrupted-in-studio-when-renderfidelity-is-not-precise/3548475 | leído, 2025-03-13 |
| devforum-multimaterial | https://devforum.roblox.com/t/how-do-i-import-a-model-with-multiple-materials/2965633 | snippet |
| devforum-door-size | https://devforum.roblox.com/t/what-should-be-the-ideal-door-size/2200910 | snippet (no oficial) |
| roblox-blender-plugin | https://github.com/Roblox/roblox-blender-plugin (`lib/constants.py`, `lib/export_fbx.py`) | leído, último push 2026-04-20: `global_scale=0.01`, `axis_forward="-Z"`, `axis_up="Y"`, Path Mode COPY, Embed Textures |

## Contradicciones y cómo se resolvieron

1. **Textura máxima:** 4096 (anuncio de 2026-01-30 y bloque superior de texture-specs); 1024 (sección UV y tabla PBR de la misma página); 2048 (Marketplace); 256 (no-albedo de accesorios rígidos). Regla: presupuesto 1024.
2. **Triángulos:** 5k, 10k (Bulk/Avatar Importer), 21k (beta de 2020), 20k hoy. Regla: 20k.
3. **Stud:** 28 cm según physics-units; "1 m = 20 studs" y "VR 1 m ≈ 3 studs" en hilos de la comunidad. Regla: 0,28 m.
4. **Forward:** art-blender dice `Z`; el plugin oficial y el default de Blender usan `-Z`. Regla: `-Z` y prueba en Studio.
5. **Unit System = None:** la doc lo pide; no cambia el FBX (`units_blender_to_fbx_factor` vale 100 con NONE y con METRIC a escala 1.0, `io_scene_fbx/export_fbx_bin.py`).
6. **Normales custom:** sin documentación oficial; la comunidad discrepa.
7. **Vertex color con SurfaceAppearance:** el staff dice que modula las zonas Overlay; un feature request dice que no tiene efecto.
8. **Multi-material:** la doc pide separar; algunos usuarios dicen que Studio parte solo.

## Mediciones propias (Blender 5.3.0, headless)

- **`[probado: export 5.3]`**, cubo 2×3×4 con escala aplicada, FBX leído con `io_scene_fbx.parse_fbx`: `FBX_SCALE_NONE` → `Lcl Scaling` 100, `UnitScaleFactor` 1; `FBX_SCALE_UNITS` → Lcl 1, UnitScaleFactor 100; `FBX_SCALE_NONE` + `global_scale=0.01` → Lcl 1; `FBX_SCALE_ALL` → Lcl 1. glTF: POSITION min (−1,−2,−1.5) max (1,2,1.5), sin rotación en el nodo. `export_apply` False por defecto en glTF; `use_mesh_modifiers` True en FBX. `roblox_export.py --demo` repite esto y mide además la dirección de una flecha asimétrica con `axis_forward` `-Z` (punta en +Z del archivo) y `Z` (punta en −Z).
- **`[medido: lab L1]`**: vértices GPU = (vértice, normal de esquina 1e-4, UV 1e-5): cubo flat 24 y liso 8; cilindro de 16 lados liso 32, flat 96, Smooth by Angle 30° 64; costuras UV sobre aristas duras suman 0.
- **`[medido: lab M3]`**: una celda de c px de un atlas queda limpia hasta el mip log2(c); celdas de 1 px sangran desde el mip 1; nearest en mip 0 no sangra al muestrear centros de celda.
- **`[medido: lab M5]`**: el recuento POSITION de un GLB iguala los vértices GPU de la misma malla (108 en el prop de L1).
- Parámetros y defaults de los operadores: `bpy.ops.export_scene.fbx.get_rna_type().properties` y el de gltf, Blender 5.3.0 `[API 5.3]`.
