# Export por motor: tabla y conflictos

Léela al fijar el preset de un proyecto. `scripts/export_check.py` aplica la columna "Preset de Blender" y verifica el archivo; lo que dice cada motor sale de sus docs (`references/fuentes.md`). Parámetros verificados en Blender 5.3 `[API 5.3]`.

| | Unity | Unreal | Godot | glTF genérico |
|---|---|---|---|---|
| Formato | FBX | FBX | glTF 2.0 (recomendado por la doc; FBX con ufbx desde 4.3) | GLB |
| Unidad | 1 unidad = 1 m | cm (opción "Convert Scene Unit") | m (glTF) | metros |
| Ejes | FBX: ver conflicto abajo | "Force Front XAxis" usa X como frente en vez de −Y | glTF +Y arriba | +Y arriba, +Z adelante, −X derecha; el frente del asset mira a +Z |
| Preset de Blender | `FBX_SCALE_UNITS`, `global_scale=1.0`, `axis_forward='-Z'`, `axis_up='Y'`, `bake_space_transform=False`, `use_triangles=True`, `use_tspace=True`, `mesh_smooth_type='OFF'`, `add_leaf_bones=False`, `bake_anim=False`, `use_selection=True` | igual | `export_format='GLB'`, `export_yup=True`, `export_apply=True`, `export_normals=True`, `export_tangents=True`, `export_animations=False`, `use_selection=True` | igual que Godot |
| Pivote | origen del objeto | origen = (0,0,0) del archivo; modela con una esquina en el origen para la rejilla; los LODs comparten pivote | origen del objeto; aplica la transformación en Blender | origen del objeto |
| Colisión (nombres) | sin convención oficial | `UBX_` caja, `UCP_` cápsula, `USP_` esfera, `UCX_` convexa: `<Prefijo>_<MallaRender>_NN`, mismo nombre que la render | `-col` trimesh, `-convcol` convexa, `-colonly`, `-convcolonly`, `-noimp` (minúsculas) | no aplica |
| LODs (nombres) | `<Malla>_LOD0` (el más detallado), `_LOD1`… bajo un padre | la doc oficial no documenta `_LOD0`; requiere LOD Group en el FBX (un Empty con `fbx_type = LodGroup` desde Blender) | no hay sufijo: se generan al importar (meshoptimizer) o con visibility ranges | no aplica |
| Normales/tangentes | Normals=Import, Tangents=Import o Calculate Mikktspace | "Import Normals and Tangents" | "Ensure Tangents" las genera si faltan; mejor exportarlas | `export_tangents=True` |
| Canal verde | Y+ | **Y−** | Y+ | Y+ |

## Conflictos y elección segura

1. **Escala FBX.** Blender escribe `Lcl Scaling` 100 con el default `FBX_SCALE_NONE` `[probado: export 5.3]`. Con `FBX_SCALE_UNITS` el escalado queda en 1 y el archivo declara `UnitScaleFactor` 100; con `FBX_SCALE_NONE` + `global_scale=0.01` también queda en 1 pero el tamaño de archivo cambia. Unreal: con escala de unidad 1 las static meshes salen bien y las skeletal no; muchos usan 0,01 `[fuente: ue-blender-scale]` (snippet); los desarrolladores de Blender advierten de que una Unit Scale ≠ 1 rompe otras cosas en Blender. Elección segura: `FBX_SCALE_UNITS` + 1,0, y confirmar la medida en el motor.
2. **Ejes FBX a Unity.** Unas guías usan Y Forward / Z Up, otras −Y Forward / Z Up, otras giran −90° en X y aplican; Apply Transform (`bake_space_transform`) es experimental y falla con jerarquías de más de 2 niveles y con armatures `[fuente: unity-blender-fbx]` (snippets). Elección segura: defaults de Blender (`-Z`/`Y`) con `bake_space_transform=False`, y probar con un prop asimétrico (como el de `export_check.py --demo`: la punta sale en +Z del archivo con `-Z`).
3. **LODs en Unreal.** Un foro dice que `Foo_LOD0/_LOD1` se ordenan por nombre; otros, que entran como mallas separadas o invertidas (Blender 2.80) `[fuente: ue-lod-forum]` (snippets). Elección segura: Empty con `fbx_type = LodGroup` (`[fuente: ue-lod-import]`).
4. **Mayúsculas en Godot.** La doc estable dice que los sufijos no distinguen mayúsculas y la 4.2 dice que sí: escribe siempre minúsculas `[fuente: godot-suffixes]` `[fuente: godot-suffixes-42]`.
5. **Smoothing en FBX.** "Normals Only" (`mesh_smooth_type='OFF'`) es lo más preciso si el importador acepta custom split normals; con `'FACE'` se escriben smoothing groups, y Unreal avisa "No smoothing group information" si falta `Smoothing=Face` `[fuente: blender-fbx-manual]` `[fuente: ue-normals-forum]` (snippets). El preset usa `OFF`; si Unreal protesta, prueba `FACE`.
6. **Triangulación en el export.** El bug T100334 (custom normals + Triangulate Faces del FBX) no se reproduce en 5.3: máxima diferencia de normales 0,015° tras reimportar `[medido: lab M5]`. Aun así el preset triangula con `use_triangles=True` para coincidir con el bake; si trabajas con un Triangulate en el stack, ponlo con `keep_custom_normals=True`.
7. **`use_tspace` aborta con n-gons** ("Tangent space can only be computed for tris/quads") `[fuente: blender-tracker-tspace]` (snippet): el preset triangula antes.
8. **Godot y los materiales de Blender:** Blender los exporta con backface culling desactivado; actívalo en el material si lo necesitas `[fuente: godot-formats]`.
