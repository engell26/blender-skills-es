# Low-poly Blender 5.x → Roblox: notas de investigación

Investigado el 2026-11-29. Blender local: 5.3.0 (build 2026-11-11).

**Etiquetas**
- [leído]: leí la página completa. Las páginas de create.roblox.com las bajé en su versión `.md` oficial (`/docs/en-us/<ruta>.md`).
- [snippet]: solo el resultado de búsqueda.
- [probado]: lo medí yo en Blender 5.3 headless.
- [inferencia]: deducción mía. Hay que verificarla.

**Fechas.** Casi todas las páginas de docs dicen `last_updated: 2026-11-24`. Parece una fecha de reconstrucción del sitio, no de revisión del contenido, así que no garantiza que el dato sea reciente. Los posts del DevForum llevan su fecha propia.

URL base de docs: `https://create.roblox.com/docs/en-us/...`

---

## 1. Pipeline de importación

### Herramienta actual
- La herramienta actual se llama **Importer**: `File > Import` (antes "Import 3D"). Importa modelos 3D, imágenes, audio y video.
  - Fuente: https://create.roblox.com/docs/en-us/studio/importer [leído, 2026-11-24]
- La página antigua "3D Importer" sigue publicada con el mismo contenido.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/3d-importer [leído, 2026-03-31]
- **Universal Importer** (beta, 2026-01-30): amplía la Import Queue. Mezcla imágenes, audio, video y 3D en una cola. Reemplazará al **Bulk Importer** legado del Asset Manager.
  - Atajos: Ctrl/Cmd+M y File > Import.
  - Problema reportado: lotes de 50 o más mallas a veces llegan sin polígonos. Lotes de ~10 lo evitan.
  - Fuente: https://devforum.roblox.com/t/studio-beta-universal-importer-import-images-audio-video-and-3d-in-one-place/4316127 [leído, 2026-01-30]
- **Quick Import**: Alt+M (Mac: Option+M). Importa un archivo con los ajustes por defecto. No admite animación y no sube al inventario.
- **Known Asset Cache**: detecta por hash el contenido sin cambios y reutiliza su asset ID.
  - La caché es solo de la sesión de Studio.
  - Un cambio mínimo de transform rompe la coincidencia.
  - Fuente de ambos: https://devforum.roblox.com/t/asset-workflows-recap-may-aug-2025/3958222 [leído, 2025-09-25]
- **Reimport**: actualiza en sitio un Model o una SurfaceAppearance ya importados.
  - Empareja por `path/nombre` de la malla en el archivo.
  - Conserva CollisionFidelity y RenderFidelity.
  - Si renombras la malla en Blender, crea un MeshPart nuevo.
  - Detecta los mapas PBR por sufijo: `_Color/_col/_albedo...`, `_Normal/_nrm...`, `_Rough...`, `_Metal...`, `_Emissive...`.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/reimport [leído]
- Asset Manager (bulk) **no** admite mallas con rig, skin, animación, accesorios ni cabezas con animación facial.
  - Fuente: https://create.roblox.com/docs/en-us/parts/meshes [leído]
- Nombres de más de 50 caracteres: el importador avisa y los trunca por el medio.
  - Fuente: https://devforum.roblox.com/t/3d-import-recap-jul-oct-2024/3257518 [leído, 2024-11-13]

### Formatos
- **OBJ**: solo mallas simples de un objeto.
- **FBX** y **glTF/GLB**: varias mallas y jerarquía, texturas básicas y PBR, cages, rigs y armature, componentes de avatar, animación y vertex colors.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/3d-importer [leído]
- **Formato recomendado por la doc: FBX.**
  - La doc dice: "Export your mesh or model as a .fbx to take advantage of all of Studio's 3D import features".
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/export-requirements [leído]
- glTF **no necesita** la corrección de escala que necesita FBX.
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído]
- Staff (2023) sobre glTF frente a FBX: "It's mostly up to what you like using!"
  - Fuente: https://devforum.roblox.com/t/3d-importer-support-for-gltf-files-beta/2320761 [leído, 2023-05-05]
- glTF en full release incluye rig, skinning y animación.
  - Fuente: https://devforum.roblox.com/t/3d-importer-gltf-file-support-full-release/2584034 [snippet]
- Arreglado en 2025: tangentes de glTF importadas mal, que dañaban el sombreado del normal map.
  - Fuente: https://devforum.roblox.com/t/asset-import-and-management-recap-jan-apr-2025/3642901 [leído, 2025-05-08]

### Qué se importa
- Sale un `Model`. Con "Import Only As Model" desactivado, cada malla hija sale como asset propio.
- Cada objeto malla se convierte en un `MeshPart`.
- Conversión automática por sufijo de nombre:
  - `_Att` → Attachment
  - `_OuterCage` → WrapTarget
  - `_InnerCage` + `_OuterCage` → WrapLayer
  - cabeza con datos FACS → FaceControls
  - Fuente: https://create.roblox.com/docs/en-us/parts/meshes [leído]
- Jerarquía glTF distinta de FBX:
  - FBX: `Model > MeshPart`.
  - glTF: `Model > Model > un MeshPart por primitiva`.
  - Si un nodo y su malla se llaman igual, se añade el sufijo `_Node`.
  - Fuente: https://create.roblox.com/docs/en-us/studio/importer [leído]
- **Un material por triángulo.** Si un objeto necesita varios materiales, sepáralo en mallas, una por material.
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]
  - "Mesh objects can only have one material assigned" — https://create.roblox.com/docs/en-us/art/modeling/texture-specifications [leído]
- Comunidad: separa por material en Blender (P > By Material). Algunos dicen que Studio ya parte la malla por grupo de material, pero los informes no coinciden.
  - Fuente: https://devforum.roblox.com/t/how-do-i-import-a-model-with-multiple-materials/2965633 [snippet]
- La animación va en un solo track por export. Para varias animaciones, haz un export por animación.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/specifications [leído]
- El Importer **no deduplica** mallas.
  - Si importas un mapa entero, cada baldosa repetida sale como asset distinto. Eso rompe el instancing y gasta memoria.
  - Importa cada asset por separado y duplica en Studio.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]

### Ajustes del Importer y sus defaults

**File General**
- Import Only As Model: ON
- Upload to Roblox: ON
- Import as Package: OFF
- Add to Workspace: ON
- Insert Using Scene Position: OFF
- Keep Zero Influence Bones: OFF
- Set Pivot to Scene Origin: ON
- Anchored: OFF
- Uses Cage: ON si detecta cages

**Rig General**
- Rig Type: R15 / Custom / No Rig
- Rig Scale: Default / Rthro / Rthro Narrow
- Validate UGC Body: abre Avatar Setup

**File Transform**
- World Forward: Front
- World Up: Top

**File Geometry**
- Scale Unit: Studs
- Merge Meshes: OFF
- Invert Negative Faces: OFF

**Object General y Object Geometry**
- Use Imported Pivot: ON
- Make Double Sided: OFF. Encenderlo cuesta rendimiento.
- Ignore Vertex Colors: OFF

Fuente de toda la lista: https://create.roblox.com/docs/en-us/studio/importer [leído]

---

## 2. Unidades y escala

### Equivalencia oficial
- **1 stud = 28 cm**. Otras equivalencias oficiales:
  - 1 RMU = 21,952 kg
  - 1 m/s = 3,57 studs/s
  - gravedad por defecto 196,2 studs/s² (realista: 35 studs/s²)
  - Fuente: https://create.roblox.com/docs/en-us/physics/units [leído]
- **Contradicción con la comunidad:** circulan "1 m = 20 studs" (cuenta antigua basada en la gravedad) y "en VR 1 m ≈ 3 studs".
  - La cifra oficial vigente es 28 cm, es decir 3,57 studs/m.
  - Fuente: https://devforum.roblox.com/t/how-many-studs-is-there-in-a-meter/103417 [snippet]
- **Studio no convierte unidades:** 2 metros en el DCC llegan como 2 studs. Trata la unidad de Blender como un stud.
  - La doc dice: "Studio doesn't convert meters... it simply replaces the incoming units with the same units in studs".
  - Fuente: https://create.roblox.com/docs/en-us/resources/beyond-the-dark/building-architecture [leído]
- Por eso **1 BU = 1 stud** (no 1 m). Un personaje R15 Normal de ~6 studs equivale a ~6 BU en Blender.
  - Ojo: con la escala real de 28 cm, 1,8 m de persona serían 6,4 studs, y eso coincide bien con Rthro Normal (5,75–6,5 studs). [inferencia]

### Ajustes de Blender según la doc
- Scene > Units: **Unit System = None**, **Rotation = Degrees**.
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído]
- **Verificado:** Unit System = None **no cambia** el FBX exportado. En el exportador, `units_blender_to_fbx_factor` devuelve 100 tanto para NONE como para METRIC con scale 1.0. Es un ajuste solo cosmético.
  - Fuente: `/usr/share/blender/5.3/scripts/addons_core/io_scene_fbx/export_fbx_bin.py:214` [probado]
- Tres maneras de corregir la escala FBX, según la doc. En todas, el resto de las escalas se queda en 1.0.
  1. **Recomendada:** Transform > Apply Scalings = **FBX Unit Scale**. Sale a la misma escala en Studio y al reimportar en Blender.
  2. Transform > Scale = **0.01**. Al reimportar en Blender sale 100 veces pequeño.
  3. Scene > Units > Unit Scale = **0.01**. Da problemas de cámara y de modificadores en Blender.
  - Aviso de la doc: los tutoriales y archivos antiguos usan escalas inconsistentes, así que valídalos.
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído]
- Origen del factor 100: el FBX de Blender va en cm, porque "the .fbx file type scales objects by 100".
  - Fuente: https://create.roblox.com/docs/en-us/art/characters/creating/blender-configurations.md [snippet]
  - La página actual solo dice "FBX Unit Scale" [leído].
- El plugin oficial de Roblox para Blender exporta con `global_scale=0.01` y deja Apply Scalings en el default All Local. Su código dice "Blender Meters are 100:1 to Studio Studs".
  - Fuente: https://github.com/Roblox/roblox-blender-plugin `lib/constants.py`, `lib/export_fbx.py` [leído, último push 2026-04-20]

### Prueba headless
Exporté un cubo de 2×3×4 BU con escala aplicada y leí el FBX con `io_scene_fbx.parse_fbx`. [probado]

| Apply Scalings / Scale | UnitScaleFactor | Lcl Scaling | Tamaño efectivo en unidades de archivo |
|---|---|---|---|
| All Local (default), 1.0 | 1 | **100** | 200×300×400 → ×100 en Studio (el error clásico) |
| **FBX Unit Scale**, 1.0 | 100 | 1 | 2×3×4 |
| All Local, **Scale 0.01** | 1 | 1 | 2×3×4 |
| FBX All, 1.0 | 100 | 1 | 2×3×4 |

- Conclusión: Studio en Scale Unit = Stud lee las unidades de archivo como studs y **no aplica UnitScaleFactor**.
  - Eso cuadra con la doc de Beyond the Dark y con el error ×100. [inferencia + probado]
- **glTF:** sale en BU sin factor. El cubo 2×3×4 tiene POSITION min [-1,-2,-1.5] y max [1,2,1.5].
  - El eje Y-up queda horneado en los vértices: Blender Z pasa a glTF Y, sin rotación en el nodo.
  - Así que 1 BU = 1 stud con Scale Unit = Stud. [probado]
- Riesgo reportado: elegir Scale Unit = Meter al importar glTF da un tamaño incorrecto.
  - Fuente: https://devforum.roblox.com/t/studio-beta-universal-importer-import-images-audio-video-and-3d-in-one-place/4316127 [leído, 2026]

### Ejes
- Blender es Z-up y Studio es Y-up.
- Export que pide la doc: **Forward = "Z Forward"**, **Up = "Y Up"**. Import en Studio: World Forward = Front, World Up = Top.
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído]
- **Contradicción:** el plugin oficial exporta con `axis_forward="-Z"`, `axis_up="Y"`, que son los defaults de Blender.
  - Fuente: https://github.com/Roblox/roblox-blender-plugin `lib/export_fbx.py` [leído]
  - La spec de cuerpos pide "Characters must face positive Z and stand up in positive Y". https://create.roblox.com/docs/en-us/avatar/character-bodies/specifications [leído]
  - Con -Z Forward, un modelo que mira a **-Y en Blender** (lo que ves en la vista Front, Numpad 1) queda mirando a **+Z** en el FBX. Eso cumple la spec de avatar.
  - Con "Z Forward" quedaría mirando a -Z. [inferencia: verificar en Studio cuál sale de frente]
- El FBX exportado lleva UpAxis=1 (Y), FrontAxis=2 (Z) y CoordAxis=0. Con `bake_space_transform` desactivado, el objeto lleva `Lcl Rotation = (-90,0,0)`. [probado]

### Transforms, pivote y origen
- Para avatar hay que congelar todos los transforms y poner los pivotes en 0,0,0. Bones con scale 1,1,1 y rotation 0,0,0. Root en 0,0,0.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/specifications [leído]
  - Fuente: https://create.roblox.com/docs/en-us/avatar/character-bodies/specifications [leído]
- Con Set Pivot to Scene Origin ON (default), el pivote del Model queda en el origen de escena.
  - Use Imported Pivot ON (default) usa el pivote de cada hijo.
  - Insert Using Scene Position OFF (default) coloca el modelo donde esté la cámara, no en su posición de Blender. Actívalo para conservar la posición de Blender.
  - Fuente: https://create.roblox.com/docs/en-us/studio/importer [leído]
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído]
- Kits modulares: pivote coherente en cada pieza, por ejemplo en la esquina inferior frontal.
  - Si seleccionas varias mallas a la vez, Studio promedia sus pivotes.
  - Fuente: https://create.roblox.com/docs/en-us/tutorials/use-case-tutorials/modeling/assemble-modular-environments [leído]
- Antes de exportar, Ctrl+A > All Transforms. Arregló casos de "normales invertidas" en Studio.
  - Fuente: https://devforum.roblox.com/t/roblox-sees-imported-fbx-as-if-its-normals-are-flipped/2429420 [snippet]

---

## 3. Límites de malla

### Triángulos y vértices
- **20.000 triángulos por malla** individual. Los ítems de avatar tienen presupuestos propios, más bajos.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/specifications [leído]
- Equivale a "**about 65,535 vertices**".
- **Si te pasas, Studio decima automáticamente** para que quepa. Reduce tú para controlar el resultado.
  - Fuente de ambos: https://create.roblox.com/docs/en-us/onboarding/artists [leído]
- Origen técnico: índices de 16 bits, porque no pueden asumir que haya índices de 32 bits.
  - Staff: "It's actually 21K I think".
  - Staff sobre el conteo: un cubo tiene 8 vértices en el editor y 24 en Roblox.
  - Fuente: https://devforum.roblox.com/t/3d-importer-support-for-gltf-files-beta/2320761 [leído, 2023-05-05]
  - Implicación [inferencia]: las aristas duras, las costuras UV y el sombreado plano multiplican los vértices. Una malla con shade flat puede tocar el techo de 65.535 vértices antes que el de 20k triángulos (20k × 3 = 60k vértices).
- Simplificador mejorado (may–ago 2025) para mallas de más de 20k: "drastically higher quality outputs".
  - Fuente: https://devforum.roblox.com/t/asset-workflows-recap-may-aug-2025/3958222 [leído, 2025-09-25]
- **Límites viejos que ya no valen:** 5k, luego 10k (era Bulk Importer / Avatar Importer), luego 21k.
  - Un documento comunitario dice "21k en el 3D Importer, 10k en el Asset Manager".
  - Fuente: https://devforum.roblox.com/t/skinned-meshpart-studio-beta/705528 [snippet]
  - Fuente: https://devforum.roblox.com/t/optimization-for-roblox-environments/3844846 [snippet]
  - Valor vigente: 20k.
- Petición abierta para subir el tope (60k–200k): sigue en 20k.
  - Fuente: https://devforum.roblox.com/t/increase-the-max-triangle-limit/4650221 [snippet]

### Tamaño
- **Tamaño máximo: 2.048 studs por eje** en un MeshPart. Studio escala hacia abajo lo que importes más grande. Divide los entornos grandes en piezas de 2.048 studs o menos.
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]
- BasePart.Size va de **0,001 a 2.048 studs** por eje.
  - Por debajo de **0,05** se simula físicamente como 0,05, aunque se renderiza al tamaño real.
  - Fuente: https://create.roblox.com/docs/en-us/reference/engine/classes/BasePart [leído]
- Las mallas no pueden tener grosor 0, deben ser watertight y no deben tener n-gons ("quads where possible").
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/specifications [leído]

### Varias mallas por archivo
- Se permiten: el resultado es un Model con varios MeshParts. Merge Meshes las une en un solo MeshPart.
  - Fuente: https://create.roblox.com/docs/en-us/studio/importer [leído]
- Staff (2020): con rigs, el límite de una importación es la suma de los triángulos de sus partes.
  - Fuente: https://devforum.roblox.com/t/skinned-meshpart-studio-beta/705528 [snippet]

### Avatar y UGC frente a experiencia
- Experiencia: 20k triángulos por malla. Los personajes custom (no de plataforma) tienen "budgets are the same as any other mesh".
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]
- Avatar, accesorios y UGC: ver la sección 7.
  - Accesorio rígido: 4k.
  - Accesorio en capas: 4k.
  - Cuerpo: 10.742 en total.

---

## 4. Rendimiento

### RenderFidelity y LOD
- **Automatic** (default): calidad máxima a menos de 250 studs, media de 250 a 500, mínima a partir de 500.
- **Precise**: siempre la máxima.
- **Performance**: prioriza rendimiento y "discarding appearance if that's necessary".
- Fuente: https://create.roblox.com/docs/en-us/reference/engine/enums/RenderFidelity [leído]
- Fuente: https://create.roblox.com/docs/en-us/parts/meshes [leído]
- Staff: Automatic "will generally use a higher quality LOD"; Precise desactiva el LOD por completo.
  - Fuente: https://devforum.roblox.com/t/weird-lod-in-roblox-studio-poor-quality-of-meshes-with-renderfidelity-set-to-automatic/3106146 [snippet]
- Las mallas muy simples dan un warning de "too few triangles" para Automatic.
  - Fuente: https://devforum.roblox.com/t/levels-of-detail-for-mesh-parts/280769 [snippet]
- Bug de Studio, no del cliente: mallas smooth que se ven corruptas fuera de Precise. Causa: Studio Settings > MeshPartDetailLevel = Level04. Arreglo: ponerlo en DistanceBased, que se comporta como el cliente.
  - Fuente: https://devforum.roblox.com/t/smoothed-mesh-looks-corrupted-in-studio-when-renderfidelity-is-not-precise/3548475 [leído, 2025-03-13]
- Demasiadas mallas en Precise es un problema de complejidad citado por la doc.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]

### Streaming y LOD de modelos
- Con streaming, `Model.LevelOfDetail` admite estos modos:
  - Disabled/Automatic
  - StreamingMesh: impostor, para StreamingTargetRadius ≥ 1.000 studs
  - **SLIM**
  - Fuente: https://create.roblox.com/docs/en-us/videos/manage-level-of-detail-settings-on-roblox [leído, 2025-12-11]
- **SLIM** genera en la nube mallas compuestas con varios LOD, combina partes y reduce draw calls.
  - Requisitos: StreamingEnabled, lugar guardado en Roblox y Team Create.
  - Solo modelos estáticos y sin Humanoid. Los cambios en runtime lo rompen.
  - Ejemplo de avatares lejanos: ~170k triángulos con SLIM frente a ~2,6M sin SLIM.
  - Fuente: https://create.roblox.com/docs/en-us/workspace/streaming/slim [leído]
- StreamingEnabled viene ON por defecto en lugares nuevos.
  - StreamingMinRadius recomendado: **64** (default).
  - StreamingTargetRadius recomendado: **1.024** (default).
  - ModelStreamingBehavior recomendado: **Improved**.
  - Persistent solo cuando un script lo exige.
  - Fuente: https://create.roblox.com/docs/en-us/workspace/streaming [leído]
- Incluso en la calidad gráfica más baja, la distancia de dibujo es de al menos 500 studs.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/design [leído]

### CollisionFidelity
Orden de coste, de menor a mayor:
1. **Box**: caja envolvente. Para objetos pequeños o no interactivos. Es lo más barato en memoria.
2. **Hull**: envolvente convexa.
3. **Default**: descomposición convexa por voxels. Admite concavidad, pero es imprecisa en huecos y puertas.
4. **PreciseConvexDecomposition**: HACD. La más cara y la más lenta de calcular.

- **Tunable**, nuevo: muestra un slider `CollisionPrecision`. El default lo elige el motor según el tamaño.
- Fuente: https://create.roblox.com/docs/en-us/reference/engine/enums/CollisionFidelity [leído]
- Fuente: https://create.roblox.com/docs/en-us/parts/meshes [leído]
- Default y Precise "consume significantly more memory".
  - Para cualquier parte anclada pequeña, Box es seguro.
  - Si no necesita colisión: CanCollide, CanTouch y CanQuery en false, y Box o Hull, porque la geometría de colisión se guarda en memoria aunque no se use.
  - Para mallas grandes y complejas, haz la colisión con partes invisibles de tipo Box.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]

### Draw calls e instancing
- Las mallas con el mismo `MeshContent` se agrupan en **un draw call** si además:
  - sus SurfaceAppearance son idénticas, o
  - sin SurfaceAppearance, su TextureContent es idéntico, o
  - sin SurfaceAppearance ni TextureID, su material es idéntico.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]
- Decals, textures y partículas "don't batch well" y suman draw calls.
- Para variar el color, sube **una** textura y usa `SurfaceAppearance.Color` (tinte gratis).
- Cuenta de draw calls: Render Stats con Shift+F2.
- Todo lo anterior: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]
- Convierte los assets en **packages** para no tener duplicados con IDs distintos.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/design [leído]

### Presupuestos
- **Oficial**, como ejemplo de dispositivo base: quedarse por debajo de **1.000 draw calls y 1.000.000 triángulos** en "Draw (scene)".
  - Usa un dispositivo de referencia de gama baja.
  - El emulador de Studio no sirve para medir memoria.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/design [leído]
- **Comunidad** (MrChickenRocket, guest post en la categoría Staff, 2024-08-20), "my opinion":
  - **500k triángulos y 500 draw calls** en escena
  - UI por debajo de ~150 draw calls
  - menos de 1,3 GB de memoria cliente, para teléfonos de 2 GB o más
  - menos de 50 KB/s de red
  - Ejemplo real: por zona ~40k triángulos y 40 draw calls; vista típica ~100 draw calls y ~150k triángulos; un muro biselado de ~80 triángulos.
  - Fuente: https://devforum.roblox.com/t/real-world-building-and-scripting-optimization-for-roblox/3127146 [leído]
  - La doc oficial enlaza esta guía.
- La memoria de una textura depende de sus píxeles: 1024² ocupa 4 veces más que 512². Comprimir o quitar el alfa no ahorra VRAM.
  - Una imagen rara vez necesita más de 512²; las menores, 256² o menos.
  - Usa trim sheets.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]
- Evita una transparencia parcial distinta de 0 o 1 (overdraw).
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/design [leído]
- Mallas skinned que se mueven en un Model sin Humanoid reconstruyen los FastClusters. Si deben moverse, mete un Humanoid.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]

---

## 5. Materiales y texturas

### Formatos y resolución
- Se suben como `.png`, `.jpg`, `.tga` o `.bmp`. El Importer también acepta `.gif`.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/texture-specifications [leído]
  - Fuente: https://create.roblox.com/docs/en-us/studio/importer [leído]
- **Resolución máxima: 4096×4096 (4K)** con streaming de mips.
  - Se puede subir hasta 8K; se transcodifica a 4K.
  - Cubre MeshPart, SurfaceAppearance, Texture, Decal y MaterialVariant.
  - Fuente: https://devforum.roblox.com/t/4k-texture-rendering/4316229 [leído, **2026-01-30**]
- **Contradicción dentro de la misma página de specs:**
  - arriba dice "up to 4096×4096";
  - la sección UV dice "Roblox supports up to 1024×1024";
  - la tabla PBR pone "1024×1024 (maximum)".
  - Lo de 1024 es anterior a 2026-01 y está desactualizado. Aun así, sirve como presupuesto.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/texture-specifications [leído]

### Guía de texel
- 256² para objetos de 5×5 studs.
- 512² para 10×10 studs.
- 1024² para 20×20 studs.
- Referencia: las Parts usan 1024² en una cara de 8×8 studs; el terreno, 512² en 8×8.
- PBR: 256² por cada cubo de 2×2×2.
  - 64–128² para objetos de 1³
  - 512² para 4³
  - 1024² para 8³
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/texture-specifications [leído]

### UV
- **Un solo UV set**.
- UVs dentro de 0..1.
- Se permite que se solapen.
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/texture-specifications [leído]

### SurfaceAppearance (PBR)
Mapas:
- ColorMap: RGB 24 bit, alfa opcional.
- NormalMap: RGB 24 bit.
- RoughnessMap: gris 8 bit.
- MetalnessMap: gris 8 bit.
- EmissiveMaskContent: gris 8 bit, con EmissiveStrength y EmissiveTint.
- Workflow metalness/roughness, no specular.
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/texture-specifications [leído]
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/surface-appearance [leído]

AlphaMode:
- **Overlay** (default): deja ver `MeshPart.Color` donde hay transparencia.
- **Transparency**: recorta.
  - Con MeshPart.Transparency = 0 hay oclusión correcta, para follaje.
  - Con 0,02 o más hay mezcla suave.
- **TintMask**: el alfa controla dónde se aplica `SurfaceAppearance.Color`.
- **Opaque**: en beta.
- El tinte de `SurfaceAppearance.Color` es multiplicativo y no tiene coste. Pinta el ColorMap casi blanco para que el tinte rinda al máximo.
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/surface-appearance [leído]
- En general, las propiedades de SurfaceAppearance no se pueden cambiar por script en runtime.
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/surface-appearance [leído]

### Normal map
- **Formato OpenGL (Y+), tangent space, base de tangentes MikkTSpace.** Un mapa plano es `[127,127,255]`.
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/surface-appearance [leído]
  - Blender hornea en OpenGL por defecto, así que es compatible directo. [inferencia]
- "Roblox expects imported meshes to include tangents". Si el normal map no hace nada, reexporta con tangentes.
  - Fuente: https://create.roblox.com/docs/en-us/reference/engine/classes/MaterialVariant [leído]
- En Blender, el nodo de la imagen normal va en Non-Color. La plantilla de avatar a veces lo revierte a sRGB.
  - Fuente: https://create.roblox.com/docs/en-us/art/characters/creating/blender-configurations [leído]

### Cómo conectar texturas en Blender para que se importen solas
- Principled BSDF:
  - Image Texture `Color` → Base Color / Metallic / Roughness
  - normal: Image → Normal Map node → `Normal`
- Exporta FBX con Path Mode = Copy y Embed Textures ON.
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/assign-textures [leído]
- Staff 2025: si solo hay albedo con alfa, el importador crea una SurfaceAppearance.
  - Fuente: https://devforum.roblox.com/t/asset-workflows-recap-may-aug-2025/3958222 [leído]

### MaterialVariant frente a SurfaceAppearance frente a vertex color
- **MaterialVariant**: material tileable reutilizable, con propiedades físicas y `StudsPerTile`. Se aplica por caras, sin depender de los UV.
- **SurfaceAppearance**: apariencia de **una** malla vía UV, sin física.
- Si un MeshPart tiene las dos, se usan los mapas de la SurfaceAppearance y la física del MaterialVariant.
- Fuente: https://create.roblox.com/docs/en-us/parts/materials [leído]
- Fuente: https://create.roblox.com/docs/en-us/parts/meshes [leído]
- Los materiales built-in "use far less memory than custom textures".
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/design [leído]
- Uso recomendado:
  - SurfaceAppearance para props únicos y héroes.
  - Material o MaterialVariant para muros y suelos tileables.
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]

### Vertex colors
- **Sí se admiten.** FBX y glTF los importan. El Importer tiene "Ignore Vertex Colors", OFF por defecto.
  - Fuente: https://create.roblox.com/docs/en-us/studio/importer [leído]
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído], sección Vertex painting: "reduce texture memory usage and draw calls".
- Pasos en Blender según la doc: Data > Color Attributes > + con **Domain = Vertex** y **Data Type = Color**.
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído]
- Staff (SCHLEEMPH, 2024-07-02): el vertex color **se multiplica** por `MeshPart.Color`.
  - Una malla nueva sale Medium Stone Grey [163,162,165], así que pon **Color = [255,255,255]** para ver los colores reales.
  - Con SurfaceAppearance en Overlay, los vertex colors modulan las zonas enmascaradas por el alfa.
  - Ejemplo: material Fabric + vertex color, sin textura.
  - Fuente: https://devforum.roblox.com/t/3050119 [leído]
- Feature request: el vertex color no afecta al render de SurfaceAppearance, solo a los materiales.
  - Contradice en parte al staff, que lo describe en modo Overlay.
  - Fuente: https://devforum.roblox.com/t/vertex-coloring-support-for-surfaceappearance/3981469 [snippet]
- **UGC/Marketplace:** la validación rechaza vertex colors, y `MeshPart.VertexColor` debe quedarse en 1,1,1.
  - Fuente: https://create.roblox.com/docs/en-us/marketplace/validation-system [leído]
  - Fuente: https://create.roblox.com/docs/en-us/avatar/rigid-accessories/specifications [leído]

### Paleta y atlas para low-poly
- Trim sheets: una textura compartida por muchas mallas (plantilla Laser Tag).
  - Fuente: https://create.roblox.com/docs/en-us/art/blender [leído]
- Una textura con tintes por `SurfaceAppearance.Color` en vez de una textura por color.
  - Fuente: https://create.roblox.com/docs/en-us/performance-optimization/improve [leído]
- [inferencia] Para low-poly con paleta, las opciones son:
  - (a) vertex color + MeshPart.Color blanco + material built-in (SmoothPlastic): cero texturas;
  - (b) un atlas de paleta pequeño (p. ej. 64–256²) con UV de caras dentro de cada celda, el mismo TextureID en todas las mallas.
  - Ambas mantienen el instancing.

---

## 6. Normales y sombreado

- **Sin documentación oficial** sobre si se respetan las custom split normals. Lo que hay:
  - La malla de Roblox duplica vértices en las aristas duras: un cubo tiene 24 vértices.
    - Fuente: https://devforum.roblox.com/t/3d-importer-support-for-gltf-files-beta/2320761 [leído]
  - Comunidad: "Roblox mesh format likely does not support custom split normals, so it must split edges". La recomendación suele ser "Clear custom split normals data". [snippet]
  - **Contradicción:** otro usuario resolvió las transiciones feas con **custom vertex normals** en Blender, lo que sugiere que sí se respetan.
    - Fuente: https://devforum.roblox.com/t/smooth-shaded-versus-flat-shaded-meshes-for-and-against/2769886 [leído, 2023-12-30]
  - [inferencia] El FBX de Blender exporta normales por esquina de polígono (`mesh_smooth_type='OFF'` = "Normals Only"). Roblox las lee y parte los vértices donde difieren, así que las aristas duras y Weighted Normal deberían llegar. Verificar en Studio.
- **glTF + Smooth by Angle (Blender 4.1+ es un modificador):**
  - Sin "Apply Modifiers", las aristas duras llegan suavizadas.
  - glTF exporta con `export_apply=False` por defecto.
  - Fuente: https://devforum.roblox.com/t/gltf-importer-invalid-normals/2612421 [leído, 2023-09-22]
  - Default comprobado en Blender 5.3 [probado].
- FBX exporta con `use_mesh_modifiers=True` por defecto, así que el modificador Smooth by Angle sí se aplica. [probado]
- Low-poly facetado: shade flat da un resultado fiable. Las mallas smooth densas (~7k triángulos) se corrompieron en algún caso.
  - Fuente: https://devforum.roblox.com/t/issues-with-importing-blender-shade-smooth-meshes-into-studio/1632951 [snippet]
- Las caras con normal invertida se ven invisibles por backface culling. Arreglo: Shift+N (Recalculate Outside), o Invert Negative Faces en el Importer.
  - DoubleSided es un parche que renderiza caras de más y cuesta rendimiento.
  - Fuente: https://devforum.roblox.com/t/solved-importing-meshes-have-flipped-shading-even-when-normals-are-facing-correctly/28975 [snippet]
  - Fuente: https://create.roblox.com/docs/en-us/studio/importer [leído]
- Los detalles finos (una capucha sobre la cara) no garantizan auto-sombra. Hornea AO y sombras críticas en el ColorMap.
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]

---

## 7. Rigs, skinning, avatares y UGC

### Skinning general
- Máximo **4 influencias por vértice**.
- Sin influencias en el Root.
- Bones con scale 1 y rotation 0.
- Root en 0,0,0.
- Simetría cuando se pueda.
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/specifications [leído]
- **Máximo de bones por malla: no documentado.** Los personajes custom: "joint count... limited only by performance". [leído, onboarding]
- Animación facial por joints (FACS). **No hay blend shapes.** No hay simulación de tela.
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]

### R15 estándar
- Jerarquía: `Root > HumanoidRootNode > LowerTorso > UpperTorso > Head`, con brazos y piernas.
- 15 mallas `*_Geo`:
  - UpperTorso, LowerTorso
  - Left/Right UpperArm, LowerArm, Hand
  - Left/Right UpperLeg, LowerLeg, Foot
  - Head
- LowerTorso y Root en 0,0,0.
- Pose I, A o T.
- El personaje mira a **+Z** y está de pie en **+Y**.
- **Advanced R15** (R15+): hasta 37 bones opcionales (dedos, clavículas, spine, chest, toes). Requieren HumanoidRigDescription y DigitsRigDescription.
- 19 attachments `_Att` (FaceCenter, Hat, Hair, Neck, Root…). Root_Att en 0,0,0.
- Fuente: https://create.roblox.com/docs/en-us/avatar/character-bodies/specifications [leído]

### Presupuesto de un cuerpo de avatar (triángulos)

| Asset | Máximo de triángulos |
|---|---|
| DynamicHead | 4.000 |
| Torso | 1.750 |
| Cada brazo | 1.248 |
| Cada pierna | 1.248 |
| **Total** | **10.742** |

- Truco para contar: quads × 2 = triángulos.
- Bounding box total: mínimo 1×4×0,5 studs, máximo **8×10×4** studs.
- Cada parte debe ocupar al menos el 50% de su bounding box.
- Fuente: https://create.roblox.com/docs/en-us/avatar/character-bodies/specifications [leído]

### Alturas
- Classic ~4,75 studs.
- Rthro Normal ~5,75–6,5 studs.
- Rthro Slender ~5,25–6,25 studs.
- Fuente: https://create.roblox.com/docs/en-us/avatar/rigid-accessories/specifications [leído]
- Avatar Settings: "classic... around 5 studs tall... humanoid style... 6 to 6.5 studs".
  - Fuente: https://create.roblox.com/docs/en-us/studio/avatar-settings [leído]
- Comunidad: R6/R15 clásico = 5,125 studs de alto × 4 de ancho.
  - Fuente: https://devforum.roblox.com/t/what-should-be-the-ideal-door-size/2200910 [snippet]

### Accesorios rígidos
- **Una malla, máximo 4k triángulos**, watertight.
- Textura Marketplace de hasta **2048²**.
- **Contradicción:** la página de texturas dice "256×256 is the maximum budget for non-albedo maps for rigid accessories".
  - Fuente: https://create.roblox.com/docs/en-us/art/modeling/texture-specifications [leído]
- Las cajas máximas (en studs) dependen de la escala:
  - Normal, sombrero: 1,87 × 2,5 × 1,87
  - Classic, sombrero: 3 × 4 × 3
  - Normal, espalda: 9,86 × 8,59 × 4,87
- Material = Plastic, Transparency = 0, VertexColor = 1,1,1.
- El attachment no se importa desde el DCC. Lo crea el Accessory Fitting Tool (HatAttachment, HairAttachment…).
- Fuente: https://create.roblox.com/docs/en-us/avatar/rigid-accessories/specifications [leído]

### Accesorios en capas
- **Una malla, máximo 4k triángulos.**
- Ropa: caja de hasta 8×8×8 studs.
- Cejas y pestañas: 1,5 × 0,5 × 0,5 studs.
- Textura de hasta 2048².
- Skin a R15 con máximo 4 influencias.
- Cages:
  - `<Malla>_InnerCage` y `<Malla>_OuterCage`, partiendo de la plantilla.
  - No borrar vértices ni tocar UVs.
  - Solo se edita el outer cage.
- Fuente: https://create.roblox.com/docs/en-us/avatar/layered-accessories/specifications [leído]

### Validación UGC
- Revisa:
  - presupuesto de triángulos, bounding box, área de superficie
  - que esté centrado en el origen y no sea demasiado fino
  - watertight
  - **sin n-gons, sin vertex colors y sin triángulos de área cero**
  - triángulos coplanares que se intersectan
  - resolución máxima de textura
- Errores típicos:
  - "Mesh data is not centered"
  - posición fuera de ±10.000 studs
  - cage UVs que no coinciden con la plantilla
- Fuente: https://create.roblox.com/docs/en-us/marketplace/validation-system [leído]

### Avatar Setup
- Añade rig R15, skinning, FACS, cages, partición en 15 partes y attachments.
- Se lanza tras importar con Upload to Roblox OFF.
- Fuente: https://create.roblox.com/docs/en-us/avatar-setup [leído]

### Export de avatar desde Blender (además de lo general)
- Include > Custom Properties ON.
- Armature > Add Leaf Bones OFF.
- Animation: NLA Strips OFF, All Actions OFF, Force Start/End Keying OFF, Simplify = 0.0.
- Timeline de FACS: de 0 a 330.
- Fuente: https://create.roblox.com/docs/en-us/avatar/character-bodies/export [leído]
- Fuente: https://create.roblox.com/docs/en-us/art/characters/creating/blender-configurations [leído]

### Plugin oficial de Blender
- Roblox/roblox-blender-plugin.
- Requiere Blender 3.2 o superior.
- Sube vía Open Cloud **como packages**. La propiedad `Roblox Package ID` vive en el objeto.
- Exporta FBX con:
  - Scale 0.01
  - -Z forward / Y up
  - Path Mode COPY
  - Embed Textures
  - Add Leaf Bones ON por defecto
- Es una "reference implementation": no acepta features nuevas, solo bug fixes.
- Máximo 25 subidas por minuto.
- Fuente: https://github.com/Roblox/roblox-blender-plugin [leído, push 2026-04-20]
- Fuente: https://create.roblox.com/docs/en-us/art/modeling/roblox-blender-plugin [leído]

---

## 8. Estilo low-poly y grid modular

- Grid de ejemplo oficial **7,5 studs** (Modern City): cada pieza mide al menos 7,5 studs y su largo es múltiplo de 7,5.
  - Snap Move 7,5 y Rotate 45°.
  - Pivote en la esquina inferior frontal.
  - Fuente: https://create.roblox.com/docs/en-us/tutorials/use-case-tutorials/modeling/assemble-modular-environments [leído]
- Grid de **16 studs** en Beyond the Dark. "Arbitrary, but should be consistent".
  - Más de 1.000 paneles de muro como un solo package.
  - Fuente: https://create.roblox.com/docs/en-us/resources/beyond-the-dark/building-architecture [leído]
- Terreno: voxels de 4×4×4 studs.
  - Fuente: https://create.roblox.com/docs/en-us/onboarding/artists [leído]
- Puertas (comunidad, **no oficial**):
  - 7,5–8 de alto × 5–6 de ancho
  - o 10 × 5 "to be safe" si hay avatares Rthro
  - Fuente: https://devforum.roblox.com/t/what-should-be-the-ideal-door-size/2200910 [snippet]
- [inferencia] Con un avatar Rthro de 6,5 studs y la caja máxima de cuerpo de 10 studs de alto:
  - puerta de 8 studs mínimo, mejor 10 si el juego no fija la escala;
  - piso de 12–15 studs en un grid de 7,5 o de 4.
  - Avatar Settings > Custom Scale permite fijar la altura en studs.
- Presupuestos low-poly comunitarios por asset: no hay cifra oficial. Los hilos son de 2019–2020 y citan límites viejos.
  - Fuente: https://devforum.roblox.com/t/what-poly-count-scale-is-okay-for-roblox/429465 [snippet]
  - Ejemplo moderno: un muro cubo biselado de ~80 triángulos; un árbol de 4 mallas en 2 draw calls.
  - Fuente: https://devforum.roblox.com/t/real-world-building-and-scripting-optimization-for-roblox/3127146 [leído]

---

## 9. Errores comunes y arreglos

| Síntoma | Causa | Arreglo | Fuente |
|---|---|---|---|
| Malla ×100 enorme | FBX con Apply Scalings = All Local (default): Lcl Scaling 100 | FBX Unit Scale, o Scale 0.01, o usar glTF | docs art/blender [leído] + prueba [probado] |
| Malla ×100 pequeña al volver a Blender | export con Scale 0.01 | reimportar en Blender con escala 100, o usar FBX Unit Scale | docs art/blender [leído] |
| Tamaño raro en glTF | Scale Unit = Meter | dejar Scale Unit = Stud | devforum Universal Importer [leído] |
| Caras invisibles | normales invertidas o escala negativa sin aplicar | Shift+N, Ctrl+A All Transforms, Invert Negative Faces | devforum [snippet], docs importer [leído] |
| Aristas duras suavizadas (glTF) | Smooth by Angle sin aplicar | glTF: Apply Modifiers ON | devforum 2612421 [leído] |
| Normal map sin efecto | sin tangentes | exportar tangentes (FBX Tangent Space, glTF Tangents) | docs MaterialVariant [leído] |
| Normal map con relieve invertido | mapa en DirectX | usar OpenGL (Y+) | docs onboarding [leído] |
| Textura ausente | sin Path Mode Copy ni Embed, o textura no conectada a Principled | Path Mode Copy + Embed Textures, conectar a Base Color | docs export-requirements, assign-textures [leído] |
| Colores de vertex color oscuros | multiplicados por el gris 163,162,165 | MeshPart.Color = 255,255,255 | devforum 3050119 [leído] |
| Pivote o posición desplazados | Set Pivot to Scene Origin, Insert Using Scene Position OFF | origen bien puesto en Blender, Insert Using Scene Position ON, Edit Pivot > Reset | docs importer [leído], devforum [snippet] |
| "Mesh too large" o malla encogida | eje de más de 2.048 studs | partir en piezas de 2.048 studs o menos | docs onboarding [leído] |
| Malla deformada o simplificada al importar | más de 20k triángulos o más de ~65.535 vértices: decimado automático | reducir antes, vigilar los vértices partidos | docs onboarding [leído] |
| N-gons rotos | triangulación propia del importador | triangular en Blender (Ctrl+T o modificador Triangulate) | docs specs ("No N-gons") [leído] |
| Varias materiales y un solo color | un material por malla | separar por material | docs onboarding [leído] |
| Draw calls disparados | escena importada entera, IDs duplicados | importar cada asset una vez, duplicar en Studio, usar packages | docs improve [leído] |
| Malla rara en Studio pero bien en el juego | MeshPartDetailLevel = Level04 | DistanceBased | devforum 3548475 [leído] |
| Lotes de más de 50 que llegan vacíos | bug del importador | lotes de ~10 | devforum Universal Importer [leído] |
| Bones de más | leaf bones de Blender | Add Leaf Bones OFF | docs export-requirements [leído] |

---

## 10. Contradicciones detectadas

1. **Textura máxima**:
   - 4096 según el anuncio de 2026-01-30 y el bloque superior de texture-specs;
   - 1024 según la sección UV y la tabla PBR de la misma página;
   - 2048 para el Marketplace;
   - 256 para mapas no-albedo de accesorios rígidos.
2. **Triángulos**: 5k, luego 10k (Bulk/Avatar Importer), luego 21k (beta de 2020), y hoy 20k (doc vigente). El staff mismo dijo "21K I think". Usa 20k.
3. **Stud**: 28 cm según la doc oficial; "1 m = 20 studs" y "VR 1 m ≈ 3 studs" en la comunidad.
4. **Eje Forward**: "Z Forward" en art/blender, frente a `-Z` en el plugin oficial y en el default de Blender.
5. **Unit System = None**: la doc lo pide, pero no cambia el FBX [probado]. Es cosmético.
6. **Custom split normals**: la comunidad discrepa sobre si se respetan. No hay doc oficial.
7. **Vertex color con SurfaceAppearance**: el staff dice que modula las zonas Overlay; un feature request dice que no tiene efecto.
8. **Multi-material**: la doc pide separar en mallas; algunos usuarios dicen que Studio parte la malla sola por material.

---

## Candidatos a regla

1. **1 BU = 1 stud.**
   - Modela en Blender con escala 1, sin escalar la escena.
   - Un humano de plataforma mide 5,75–6,5 BU (Rthro Normal); uno classic, ~4,75–5 BU.
   - Fuente: physics/units, rigid-accessories/specifications, beyond-the-dark/building-architecture.
2. **FBX: Apply Scalings = "FBX Unit Scale"**, Scale = 1.0. Nunca All Local con 1.0, que da ×100.
   - Fuente: art/blender [leído], prueba [probado].
3. **glTF no necesita factor**, pero en el Importer hay que dejar Scale Unit = **Stud**.
   - Fuente: art/blender, studio/importer.
4. **Antes de exportar, Ctrl+A > All Transforms** (escala 1, rotación 0, sin escala negativa).
   - El origen va donde quieras el pivote: base centrada para props y esquina inferior frontal para piezas modulares.
   - Fuente: specs, assemble-modular-environments.
5. **Máximo 20.000 triángulos y menos de 65.535 vértices** por objeto malla.
   - Cuenta los vértices después de partir por aristas duras y costuras UV.
   - Si te pasas, Studio decima y tú pierdes el control.
   - Fuente: onboarding/artists.
6. **Ningún eje de más de 2.048 studs.** Mínimo útil: 0,05 studs, que es lo mínimo que simula la física.
   - Fuente: onboarding/artists, BasePart.
7. **Watertight, sin n-gons, sin caras de grosor 0.** Triangula o deja quads, y nada con 5 lados o más.
   - Fuente: modeling/specifications.
8. **Un material por objeto malla.** Separa por material antes de exportar.
   - Fuente: onboarding/artists, texture-specifications.
9. **Un solo UV set, en 0..1.**
   - Fuente: texture-specifications.
10. **Normales hacia fuera** (Shift+N) y sin depender de DoubleSided. DoubleSided solo para planos "card" (hojas, pelo).
    - Fuente: MeshPart.DoubleSided, studio/importer.
11. **Texel**: 256² por cada 2×2×2 studs; 1024² como presupuesto habitual de un asset grande. 4K existe desde 2026-01, pero se carga solo si el dispositivo puede.
    - Fuente: texture-specifications, devforum 4316229.
12. **Normal map en OpenGL (Y+), MikkTSpace**, imagen en Non-Color. Exporta las tangentes.
    - Fuente: onboarding/artists, MaterialVariant.
13. **Low-poly de paleta**, sin textura: vertex color con Domain Vertex/Point y tipo Color, más MeshPart.Color = 255,255,255.
    - Nunca en ítems UGC, porque la validación rechaza vertex colors.
    - Fuente: art/blender, devforum 3050119, validation-system.
14. **Variar color sin duplicar assets**: una textura o atlas compartido más el tinte `SurfaceAppearance.Color`, en vez de subir variantes.
    - Fuente: performance-optimization/improve.
15. **Importa cada asset único una sola vez** y duplícalo en Studio, o usa packages. No importes escenas enteras: el Importer no deduplica y cada copia rompe el instancing.
    - Fuente: performance-optimization/improve, design.
16. **CollisionFidelity**:
    - Box para todo lo pequeño o decorativo;
    - Hull para objetos convexos;
    - Default solo si hay concavidad jugable;
    - Precise solo si de verdad hace falta.
    - Si no colisiona: CanCollide, CanTouch y CanQuery en false, y Box.
    - Fuente: improve, meshes.
17. **RenderFidelity**:
    - Automatic por defecto, con cortes a 250 y 500 studs;
    - Precise solo en las piezas héroe donde el LOD estropee la silueta;
    - nunca Precise en masa.
    - Fuente: RenderFidelity, improve.
18. **Presupuesto de escena** en el dispositivo base (móvil de gama baja): **1.000.000 triángulos y 1.000 draw calls como techo oficial**. El objetivo prudente de la comunidad es 500k y 500.
    - Fuente: performance-optimization/design, devforum 3127146.
19. **StreamingEnabled ON**, MinRadius 64 y TargetRadius 1.024, más SLIM para modelos estáticos grandes.
    - Fuente: workspace/streaming, slim.
20. **Skinning**: máximo 4 influencias por vértice, nada pesado en Root, bones con rotación 0 y escala 1, Add Leaf Bones OFF.
    - Fuente: modeling/specifications, export-requirements.
21. **Animación**: un track por FBX. Bake Animation OFF si no hay animación.
    - Fuente: specs, export-requirements.
22. **Avatar de plataforma**: 15 mallas `_Geo`, 10.742 triángulos en total (cabeza 4.000), mira a +Z y está de pie en +Y, caja total de 8×10×4 studs como máximo.
    - Fuente: character-bodies/specifications.
23. **Accesorios**: rígido y en capas con máximo 4k triángulos y una sola malla. Textura del Marketplace de hasta 2048² (no-albedo rígido: 256²). Cages `_InnerCage`/`_OuterCage` desde la plantilla.
    - Fuente: rigid/layered-accessories/specifications, texture-specifications.
24. **Grid modular** constante: 7,5 o 16 studs según los ejemplos oficiales; 4 studs coincide con el voxel de terreno. Las piezas miden múltiplos del grid.
    - Fuente: assemble-modular-environments, beyond-the-dark.
25. **Nombres de objeto de 50 caracteres o menos**, únicos y estables. Reimport empareja por `path/nombre`.
    - Fuente: devforum recap 2024-11, reimport.

---

## Ajustes exactos de exportación Blender → Roblox

### A. FBX (formato recomendado por la doc)

Los nombres de la UI van seguidos del parámetro `bpy.ops.export_scene.fbx` en Blender 5.3. Los defaults están verificados [probado].

**Include**
- Limit to Selected Objects → `use_selection=True`. Default False. [doc art/blender]
- Object Types → `object_types={'MESH','ARMATURE','EMPTY'}`. Default: todos, incluidas cámaras y luces. Quita CAMERA y LIGHT. [inferencia]
- Custom Properties → `use_custom_props=True` solo para avatar. Default False. [doc character-bodies/export]

**Transform**
- Scale → `global_scale=1.0`. [doc]
- Apply Unit → `apply_unit_scale=True`. Default.
- **Apply Scalings → `apply_scale_options='FBX_SCALE_UNITS'`** ("FBX Unit Scale"). Default `FBX_SCALE_NONE`, que da ×100. [doc + probado]
  - Alternativa equivalente: `FBX_SCALE_NONE` + `global_scale=0.01`. Es la del plugin oficial.
- Forward → `axis_forward`:
  - la doc dice **'Z'**;
  - el plugin y el default de Blender usan **'-Z'**.
  - Prueba ambos con un prop asimétrico (ver la sección de verificación).
- Up → `axis_up='Y'`. Default. [doc]
- Apply Transform → `bake_space_transform=False`. Default; es experimental, así que mejor no usarlo. [inferencia]

**Geometry**
- Apply Modifiers → `use_mesh_modifiers=True`. Default. Aplica Smooth by Angle, Weighted Normal y Mirror.
- Smoothing → `mesh_smooth_type='OFF'` ("Normals Only"). Default. Exporta las normales por esquina. [probado: default]
- Export Subdivision Surface → `use_subsurf=False`. Default.
- Loose Edges → `use_mesh_edges=False`. Default.
- Triangulate Faces → `use_triangles=True`. Recomendado para que la triangulación sea la tuya y no la del importador. Default False. [inferencia, apoyada en "No N-gons"]
- Tangent Space → `use_tspace=True` si hay normal map. Requiere tris o quads. [inferencia, apoyada en la doc de MaterialVariant]
- Vertex Colors → `colors_type='SRGB'`. Default. `prioritize_active_color=False`.

**Armature**
- Add Leaf Bones → `add_leaf_bones=False`. Default True. [doc]
- Primary Bone Axis → `primary_bone_axis='Y'`. Default.
- Secondary Bone Axis → `secondary_bone_axis='X'`. Default.
- Only Deform Bones → `use_armature_deform_only=False`. Default; actívalo si hay bones de control.

**Bake Animation**
- `bake_anim=False` para props. Default True. [doc]
- Avatar animado: `bake_anim=True`, `bake_anim_use_nla_strips=False`, `bake_anim_use_all_actions=False`, `bake_anim_force_startend_keying=False`, `bake_anim_simplify_factor=0.0`. [doc character-bodies/export]

**Path**
- Path Mode → `path_mode='COPY'`. Default AUTO. [doc]
- Embed Textures → `embed_textures=True`. Default False. [doc]

### B. glTF 2.0 (alternativa sin problema de escala)

Parámetros `bpy.ops.export_scene.gltf`, defaults de Blender 5.3 [probado].
- Format → `export_format='GLB'`. Un archivo con texturas embebidas evita el bug histórico de rutas relativas. [devforum 2320761]
- Include > Limit to Selected → `use_selection=True`.
- Transform > +Y Up → `export_yup=True`. Default.
- **Mesh > Apply Modifiers → `export_apply=True`.** Default False, y sin él las aristas duras se pierden. [devforum 2612421 + probado]
- Mesh > Normals → `export_normals=True`. Default.
- Mesh > Tangents → `export_tangents=True` si hay normal map. Default False.
- Mesh > Vertex Color → `export_vertex_color='ACTIVE'` cuando el color no está conectado a un material. Default 'MATERIAL'; con `export_active_vertex_color_when_no_material=True` (default) también se exporta si no hay material.
- Materials → `export_materials='EXPORT'`. Default.
- Images → `export_image_format='AUTO'` (PNG/JPEG). Default.
- Animation: desactívala para props (`export_animations=False`). [inferencia]
- Skinning: 4 influencias por vértice (default glTF `export_influence_nb=4`). [probado: nombre y default existen en 5.3]

### C. OBJ
- Solo para una malla simple sin rig ni PBR. El tamaño es 1:1 en BU. [doc 3d-importer, devforum snippet]
- Forward -Z, Up Y. Triangulate o dejar quads. Exportar el .mtl y la textura junto al .obj. [inferencia]

### D. Blender antes de exportar
- Scene > Units: Unit System None, Rotation Degrees. Cosmético en FBX [probado], pero lo pide la doc.
- Ctrl+A > All Transforms. Origen en el pivote deseado.
- Shift+N para recalcular normales. Merge by Distance.
- Separar por material. Un solo UV map.
- Principled BSDF con Image Texture conectadas: Base Color, Metallic, Roughness, Normal Map (Non-Color).

### E. Import en Studio (File > Import)
- File General:
  - Import Only As Model ON (o OFF si quieres assets separados para reutilizar).
  - Upload to Roblox OFF mientras iteras.
  - Insert Using Scene Position ON si importa la posición de Blender.
  - Set Pivot to Scene Origin según el caso.
- File Transform: World Forward = Front, World Up = Top.
- File Geometry: **Scale Unit = Stud**, Merge Meshes OFF, Invert Negative Faces OFF (ON solo si llegan caras invertidas).
- Object Geometry: Make Double Sided OFF salvo "cards". Ignore Vertex Colors OFF si usas paleta por vértice.
- Después en Studio:
  - MeshPart.Color = 255,255,255 si hay vertex color.
  - CollisionFidelity = Box/Hull.
  - RenderFidelity = Automatic.
  - Anchored para la escenografía.
- Fuente: studio/importer, art/blender [leído].

---

## Para verificar en Blender (headless)

1. **Tamaño FBX = studs esperados.**
   - Export con `FBX_SCALE_UNITS`. Parsear con `io_scene_fbx.parse_fbx`.
   - `Vertices` × `Lcl Scaling` (ausente = 1) debe dar las dimensiones del objeto en BU.
   - Assert de que no hay `Lcl Scaling` de 100 en ningún Model.
   - Ya probado con un cubo 2×3×4: OK.
   - Repetir con jerarquías (padre-hijo), armatures y objetos con escala sin aplicar, para ver dónde acaba la escala.
2. **El default All Local mete Lcl Scaling = 100** (la causa del ×100). Ya probado: OK.
3. **Unit System = None no altera el FBX**: archivo idéntico salvo cabeceras. Ya probado con UnitScaleFactor/Lcl: OK. Falta un diff byte a byte.
4. **glTF POSITION min/max = dimensiones en BU con Y-up.** Ya probado: OK.
5. **Triángulos ≤ 20.000** tras evaluar modificadores: `obj.evaluated_get(depsgraph).to_mesh()` y luego `loop_triangles`.
6. **Vértices de render ≤ 65.535.** Contar vértices únicos por (posición, normal por esquina, UV, color) tras la triangulación. Esa es la cuenta que haría Roblox [inferencia]. También se puede leer del FBX exportado: los índices de `PolygonVertexIndex` combinados con las capas Normals/UV por polígono-vértice.
7. **Dimensiones ≤ 2.048 BU por eje** y ≥ 0,05 en piezas con colisión: `obj.dimensions` tras aplicar escala.
8. **Transforms aplicados**: `obj.scale == (1,1,1)`, `rotation == 0`, y ninguna escala negativa (`matrix_world.determinant() > 0`).
9. **Normales hacia fuera**: tras `bmesh.ops.recalc_face_normals`, comprobar que ninguna cara cambió. Malla manifold y sin caras de área cero.
10. **Sin n-gons** (`len(poly.vertices) <= 4`) o malla triangulada si `use_triangles`.
11. **Un material por objeto**: `len(obj.material_slots) <= 1`. Un solo UV map: `len(mesh.uv_layers) == 1`. Todas las UV en [0,1].
12. **Skinning**: cada vértice con 4 grupos o menos de peso > 0. Sin peso en el bone `Root`. Bones en rest con scale 1. FBX sin leaf bones: ningún nodo `*_end`.
13. **Normales duras llegan al FBX**: exportar un cubo con Smooth by Angle a 30° y contar normales distintas por posición en la capa `Normals` del FBX (esperado: 3 por esquina). Hacer lo mismo en glTF con `export_apply=False` y `True`, para demostrar la pérdida de aristas duras sin Apply Modifiers.
14. **Vertex color en el FBX**: que exista la capa `LayerElementColor` con los valores sRGB esperados. En glTF, que exista el atributo `COLOR_0` con `export_vertex_color='ACTIVE'`.
15. **Texturas embebidas**: el FBX con `embed_textures=True` y `path_mode='COPY'` contiene nodos `Video` con `Content` no vacío.
16. **Orientación** (headless solo a medias): exportar un prop con su "frente" en -Y de Blender usando `axis_forward='-Z'` y `'Z'`, y anotar el signo del eje del frente en el archivo. El resultado final hay que comprobarlo en Studio: cuál queda mirando a Front (-Z de Roblox).
17. **Nombres ≤ 50 caracteres** y únicos entre los objetos exportados.

**No se puede verificar headless.** Requiere Studio:
- si Studio respeta las custom split normals y Weighted Normal;
- qué eje Forward deja el frente correcto;
- el umbral exacto de decimado (20k frente a 21.845);
- si el importador parte las mallas multi-material.
