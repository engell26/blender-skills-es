# Malla técnica game-ready (low-poly para tiempo real)

Investigación para skills de Blender 5.x. Fecha: 2026-11-29.
Etiquetas: **[leído]** = página abierta y leída; **[snippet]** = solo resultado de búsqueda (no verificado en la página).
Polycount, docs.blender.org y la doc UE3 (UDN) devolvieron 403: todo lo de esos sitios es [snippet].

---

## 1. Vértices de GPU frente a vértices y triángulos de Blender

### Qué divide un vértice
- La GPU guarda un solo normal, un solo UV (por canal) y un solo color por vértice. Si un punto tiene varios normales (borde duro), varios UV (costura) o varios colores, se duplica. "the vertex count you see in Unity is almost always different from the one displayed in 3D application". Recomendación: "Keep the number of UV mapping seams and hard edges as low as possible." — https://docs.unity3d.com/450/Documentation/Manual/OptimizeForIntegratedCards.html [leído]
- "any hard edge in the UVW Mapping will always cause a split in vertices"; también los smoothing groups dividen. — https://learn.microsoft.com/en-us/archive/blogs/torgo3000/performance-art-3-polygons-dont-matter [leído]
- Lista de lo que divide en el motor: costuras UV, **un segundo UV map (lightmap)** que corta donde están sus bordes, smoothing groups, sharp edges y custom normals. — https://godotengine.org/qa/35770/why-the-vertex-count-this-mesh-much-higher-godot-than-blender [snippet]
- Los bordes de material también dividen: cada material es un submesh o sección con su propio rango de índices, y un vértice no puede pertenecer a dos secciones con atributos distintos (ver §5). (Mecánica estándar; ver "Consenso sin fuente".)
- Las divisiones **no se suman**: si un borde duro coincide con una costura UV, ese duplicado sirve para las dos cosas. "If you have a UV seam [...] hard edges [...] do not add to the vert count, the UV seam already did that for you." — https://polycount.com/discussion/comment/2523620/ [snippet]; https://polycount.com/discussion/comment/1997291 [snippet]
- El exportador glTF de Blender lo dice explícitamente: "discontinuous UVs and flat-shaded edges may result in moderately higher vertex counts in glTF compared to Blender"; quads y n-gons se triangulan solos al exportar. — https://docs.blender.org/manual/en/4.0/addons/import_export/scene_gltf2.html [snippet]
- Unity, Weld Vertices (activo por defecto): fusiona vértices con la misma posición solo si comparten "all the same properties (including, UVs, Normals, Tangents, and VertexColor)". — https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/models/importing/fbximporter-model [leído]

### Ratios de sobrecoste observados
- Caja de 3ds Max con mapeo "face": 8 vértices de posición pero 36 vértices de textura (triángulos sueltos). Un modelo mal hecho puede acabar con "four times as many vertices as you intended". — torgo3000 [leído]
- Ejemplo de edificio de 1000 polígonos: mal UV y suavizado dan 2400 vértices (2,4 por polígono); bien hecho, 1200 (1,2 por polígono). Con búferes de 64k vértices, eso es pasar de 39 a 19 draw calls para 1000 instancias. — torgo3000 [leído]
- Caso real: 364 vértices en Maya y 620 en Unity (×1,70), causado por las divisiones UV. — https://discussions.unity.com/t/7k-10k-vertex-or-uvs/402163 [snippet]
- "you can up to triple the vertex count" con bordes duros más costuras. — https://forums.unrealengine.com/t/importing-a-model/2092232 [snippet]
- Caja peor caso: 24 vértices y 12 triángulos, porque las divisiones de suavizado y de UV coinciden. — https://polycount.com/discussion/comment/1997287 [snippet]
- meshoptimizer: el ACMR (invocaciones de vertex shader / triángulos) vale como mínimo 0,5 en rejillas regulares y como máximo 3; en mallas reales suele estar en **[0,5..1,5] "depending on the amount of vertex splits"**. — https://cdn.jsdelivr.net/gh/zeux/meshoptimizer@master/README.md [leído]
- **Contradicción o matiz:** Kerbl et al. (HPG 2018) sostienen que las GPU modernas usan lotes, no una caché FIFO clásica, así que optimizar el ACMR no se traslada 1:1. — https://www.realtimerendering.com/blog/tag/mesh/ [snippet]

### Por qué importan más los vértices que los triángulos
- "Polygons don't matter anymore [...] vertices do": la geometría llega a la GPU por búferes de vértices, y el límite por búfer o draw call es de vértices. — torgo3000 [leído]
- Android/Arm: "It's expensive to process vertices. The fewer vertices, the better". El máximo habitual por malla en móvil es **65.535 vértices**, porque solo los índices de 16 bits están garantizados en todas las GPU. — https://developer.android.com/games/optimize/geometry [leído]
- Unity, Index Format 16 bit: "If the mesh is larger, then Unity splits it into <64k vertex chunks". Recomienda dejar 16 bit por ancho de banda y memoria. — Unity FBXImporter-Model [leído]
- Unity, dynamic batching: solo mallas con **≤300 vértices y <900 atributos de vértice**. Las divisiones de vértices pueden sacar un prop pequeño del batching. — https://unity.com/how-to/mobile-game-optimization-tips-part-2 [leído]
- **Matiz:** "vertex count matters more for memory than for raw performance" (comentario de Polycount). — https://polycount.com/discussion/comment/1678030 [snippet]
- Las herramientas que muestran el recuento real del motor son Marmoset Toolbag y UberVertCount (MaxScript). — Polycount [snippet]

---

## 2. Suavizado y bordes duros

### La regla "borde duro ⇒ costura UV"
- "To avoid artifacts, you must split your uvs where you use hard edges. You do not however, NEED to use hard edges wherever you split your uvs." — hilo "Making sense of hard edges, uvs, normal maps and vertex counts", https://polycount.com/discussion/comment/1688437 [snippet]
- Marmoset: si usas bordes duros sin cortar el UV, "you will get seam artifacts as each face will try to bake onto the hard edge line". Poner bordes duros en las costuras UV "can create less extreme smoothing on the low poly", y el bake aguanta mejor en mips bajos y en LODs. — https://docs.marmoset.co/?p=1383 [leído]
- Manual de artistas 3D: "A smoothing split always needs a UV split, but a UV split doesn't always need a smoothing split." — https://sidney-eliot.github.io/3d-artists-handbook/texturing/uv-mapping [leído]
- Flujo práctico: bake con bordes duros en todas las islas UV, revisar, y añadir bordes duros solo donde haya problemas. — https://polycount.com/discussion/comment/2394373 [snippet]
- **Contradicción:** según el hilo de EarthQuake, con una malla de proyección promediada (cage) "the use of hard edges is completely irrelevant to the baked end result" frente a toda la malla suave. Otros responden que una low-poly completamente suave funciona si el bake está sincronizado. Marmoset, en cambio, defiende los bordes duros en las costuras por la calidad en mips y LOD. — Polycount 1688437 [snippet] y Marmoset [leído]
- Sin borde duro hace falta un bake con tangent basis sincronizado: "If you want to use one smoothing group [...] you're going to have to have a synched bake". — https://polycount.com/discussion/comment/2210097 [snippet]

### Umbrales de ángulo
- Unity, generador de UV de lightmap: **Hard Angle = 88°** por defecto ("after which Unity considers it a hard edge and creates a seam"). 180 = todo suave. — https://docs.unity3d.com/ru/2018.4/Manual/LightingGiUvs-GeneratingLightmappingUVs.html [leído]
- Modo: el ejemplo usa un umbral de 80° para endurecer bordes de unos 90°. Conviene bajar un poco de 90° para atrapar los bordes que miden 89,x°. — https://learn.foundry.com/modo/12.0/content/help/pages/uving/vertex_normals.html [snippet]
- Blender 4.1+: Auto Smooth se sustituyó por el modificador o node group "Smooth by Angle". El estado base de una malla equivale a Auto Smooth a 180°. Valor típico heredado: **30°**. — https://developer.blender.org/docs/release_notes/4.1/modeling/ [snippet]; https://projects.blender.org/blender/blender/issues/116922 [snippet]
- Unity Smoothing Angle: "Higher values typically produce fewer vertices"; solo se aconseja para modelos orgánicos suaves o high-poly. — Unity FBXImporter-Model [leído]
- **Contradicción o rango:** 30° (Blender por defecto), 80° (ejemplo de Modo) y 88° (lightmap de Unity). No hay un número universal; el umbral depende de si se prioriza la forma (30°) o el recuento de vértices y el bake (~80–88°, solo cantos de caja).

### Gradientes de sombreado low-poly y cómo evitarlos
- Una cara grande y plana que comparte normales con biseles pequeños genera degradados. Face Weighted Normals da más peso a las caras grandes. Ventajas citadas: "Lower vertex counts. Keeping the entire model [in] one smoothing group keeps the game engine from breaking verts at hard edges" y "Normal maps render much nicer with less gradients leads to better compression". — https://polycount.com/discussion/comment/2459736 [snippet]
- Workflow mid-poly: biseles finos de 1 segmento solo en cantos duros, con pesado por área. Los biseles grandes que cambian la silueta no se pesan. — https://polycount.com/discussion/comment/2587543/ [snippet]
- Weighted Normal en Blender: Weight = 50 pesa todas las caras por igual; por debajo de 50 reduce la influencia de las caras grandes y por encima la aumenta. Threshold: si dos áreas o ángulos difieren menos que el umbral, reciben el mismo peso. Los manuales ≤2.91 exigían Auto Smooth; los nuevos no. — https://docs.blender.org/manual/en/5.1/modeling/modifiers/normals/weighted_normal.html [snippet]
- **Contradicción o pendiente:** el snippet dice que el modo por defecto es "angle"; mi recuerdo es "Face Area". Verificar en laboratorio.
- Bug: el bake de Blender ignoraba los face weighted normals de la low-poly (T59362). Verificar en 5.x. — https://developer.blender.org/T59362 [snippet]
- Android/Arm: usar smoothing groups o custom normals para definir la dureza del borde; "it must be exported from the 3D software and imported into the engine". — Android geometry [leído]
- Marmoset: en superficies curvas, añadir lados "reduces waviness" y es "more effective" que añadir biseles. — Marmoset [leído]

### Exportación de normales
- Unreal, Normal Import Method: Compute Normals descarta los smoothing groups del FBX; Import Normals calcula las tangentes en el motor; Import Normals and Tangents no calcula nada. Normal Generation Method: MikkTSpace o Built-in. — https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-import-options-reference-in-unreal-engine [leído]
- Unity, Normals: Import (por defecto; calcula si faltan), Calculate o None. Normals Mode por defecto: Area and Angle Weighted. Smoothness Source: Prefer Smoothing Groups / From Smoothing Groups / From Angle / None. — Unity FBXImporter-Model [leído]
- FBX de Blender: "Normals Only" es lo más preciso si el importador acepta custom split normals. Con "Face" se escriben smoothing groups. Unreal avisa "No smoothing group information" si no se exporta Smoothing=Face. — https://docs.blender.org/manual/en/4.5/addons/import_export/scene_fbx.html [snippet]; https://forums.unrealengine.com/t/exporting-custom-vertex-normals-from-blender-into-fbx/101143 [snippet]
- Receta habitual para Unreal: Smoothing=Face, Tangent Space activado, y en Unreal "Import Normals and Tangents". Alternativa: GLB/glTF, que conserva normales y tangentes. — https://forums.unrealengine.com/t/how-to-preserve-normals-and-tangents-in-ue5-from-blender/2337520 [snippet]
- Bug: custom normals combinados con "Triangulate Faces" en el FBX dan normales incorrectos (T100334). Hay que triangular antes con un modificador, no con la opción del exportador. — https://developer.blender.org/T100334 [snippet]
- La opción Tangent Space del FBX aborta con n-gons: "Tangent space can only be computed for tris/quads". — snippet del tracker de Blender [snippet]

---

## 3. Triangulación

### Cuándo y por qué
- "There are no standard solutions to convert Quad/N-Gons into triangles". Los bakers no triangulan igual que el motor, y si la triangulación cambia después del bake aparecen artefactos negros: "update the mesh and/or rebake". — https://experienceleague.adobe.com/en/docs/substance-3d/bakers/guides/triangulating-before-baking [leído]
- Marmoset: "Make sure to triangulate your mesh before importing it into Toolbag". Los quads sin triangular causan errores de suavizado en X por desajuste del tangent basis. En Maya hay que bloquear normales antes, porque cambian al triangular. — Marmoset [leído]
- Godot (flujo ESCN antiguo): añadir el modificador Triangulate y Apply Modifiers. Docs nuevas: triangular en Blender antes de exportar. — https://docs.godotengine.org/en/4.0/tutorials/assets_pipeline/importing_scenes.html [snippet]
- Opción "Triangulate Faces" del FBX de Blender (2022): se añadió para "consistent normal map baking in third party software". — https://lists.blender.org/pipermail/bf-extensions-cvs/2022-March/010843.html [snippet]
- **Matiz:** triangular antes no siempre basta. Substance Painter re-triangula al importar, y "Compute tangent space per fragment" puede seguir sin coincidir con Unreal. — https://community.adobe.com/bug-reports-58/substance-painter-tangent-space-triangulation-still-doesn-t-match-with-unreal-1186613 [snippet]

### Dirección de corte del quad
- Modos del modificador Triangulate de Blender: Beauty ("slower method that splits quads into nicer triangles"), Fixed (vértices 1-3), Fixed Alternate (2-4), Shortest Diagonal y Longest Diagonal (preferido para tela). — https://docs.blender.org/api/dev/bpy_types_enum_items/modifier_triangulate_quad_method_items.html [snippet]
- En un quad no plano, la diagonal decide si el pliegue es convexo o cóncavo, y cambia la silueta y el sombreado. "choosing the shorter diagonal is sort of approximating the right solution, but it is not going to be the right choice every time". Alternativa: elegir la diagonal que siga la curvatura principal. — https://lists.openscad.org/empathy/thread/2XA5WA7KNRZ7JX7CCCZU754X542GN6QE [snippet]; https://gamedev.net/forums/topic/719783-shader-interp-problem [snippet]
- Softimage: "the placement of internal edges affects the shading [...] as well as the silhouette of non-planar polygons". — https://download.autodesk.com/global/docs/softimage2014/en_us/files/poly_shading_ControllingPolygonTessellation.htm [snippet]

### Triángulos largos y finos, quad overdraw
- La GPU sombrea en quads de 2×2 píxeles (a veces en tiles de 8×8). "the triangle count itself is actually not a problem very often. It's much more important to avoid small and thin and long triangles." "Try to keep polygons big and even in screen space." — https://unrealartoptimization.github.io/book/pipelines/pixel [leído]
- Android/Arm, umbrales: micro-triángulo = **<1–10 px de área en pantalla**. Key Point: "**Keep triangles above 10 pixels in area**". Triángulo largo y fino = "smaller than 10 pixels in one dimension and span far across the screen". "try to keep all triangles close to equilateral". En objetos brillantes, los triángulos finos parpadean al mover la cámara. — Android geometry [leído]
- Humus, "Triangulation" (2009): en un círculo, el abanico desde el centro es "a very bad way to do it" y la tira también. El método **max area** (triángulo equilátero central y luego, recursivamente, el de mayor área) es casi óptimo. Con 4×AA, abanico y tira empeoran más, y max area casi no se ve afectado. — http://www.humus.name/index.php?page=News&ID=228 [leído]
- Fatahalian et al. 2010: con triángulos del tamaño de un píxel, fusionar quad-fragments reduce el sombreado unas 8×. Es decir, sin fusión, los micro-triángulos pueden costar ~8× más de sombreado. — https://www.microsoft.com/en-us/research/?p=159994 [snippet]
- Android LOD: reducir **50 % de triángulos por nivel**. No hacer LOD de objetos simples ni con cámara y objetos estáticos. — Android geometry [leído]
- **No encontré** un umbral numérico de aspect ratio (por ejemplo, lado mayor/altura) en fuentes de motor. El único criterio cuantitativo es el de Android (<10 px en una dimensión). Lo marco para medir en laboratorio.

---

## 4. UVs para juegos

### Densidad de texel (px/m)
- Maxon C4D, valores de ejemplo por cámara: **primera persona 10,24 px/cm (1024 px/m); tercera persona 5,12 px/cm (512 px/m); top-down ≤2,56 px/cm (256 px/m)**. "the closer the camera is to the asset, the higher the texel density should be." — https://help.maxon.net/c4d/en-us/Content/html/Texel_Density.html [leído]
- Crytek (CRYENGINE 3): "we aim to have the majority of our assets fit within the region of **512 Texels per Meter** (as was the case with our Crysis 3 and Ryse games)". Presets: 256 para "lower-end platforms" o fondos, y 1024 para localizar hero assets. Los hero assets (personajes principales, cinemáticas, vehículos) llevan más densidad. — https://www.cryengine.com/docs/static/engines/cryengine-3/categories/1114113/pages/21267831 [leído]
- Modo: a 512 px/m, 1 m ocupa 2 UV con una textura de 256² y 0,5 UV con una de 1024². — https://learn.foundry.com/modo/content/help/pages/uving/texel_density.html [leído]
- Manual de artistas 3D: escala px/cm para 1 m = 1 UDIM: 1,28 / 2,56 / 5,12 / 10,24 / 20,48 (128 a 2048 px). Aplicar la escala antes de desplegar, porque la escala sin aplicar falsea la densidad. — handbook [leído]
- Polycount: "most common texel density for the games are 5.12 for TPP and 10.24 FPP". — https://polycount.com/discussion/comment/2755312 [snippet]
- Stefan Groenewoud: son bases, no absolutos. Las armas hero de un FPS AAA pueden pasar de **20 px/cm**, y la arquitectura de fondo rondar **5**. — https://stefangroenewoud.artstation.com/blog?page=2 [snippet] (la página dio 403)
- Stray Spark (blog de vendedor): móvil/VR 256–512 px/m; FPS 1024–2048 px/m. — https://www.strayspark.studio/blog/texture-resolution-guide-games-512-1k-2k-4k [snippet]
- RebusFarm: 5,12 px/cm para props de fondo y 10,24 para hero, como ejemplo de estándar de estudio. — https://rebusfarm.net/blog/texel-density-basics-every-artist-should-know [snippet]
- **Contradicción:** "FPS" significa 1024 px/m para Maxon y Polycount, pero 1024–2048 para Stray Spark, y más de 2048 en armas hero según Groenewoud. 512 px/m es "TPP" para Maxon, pero "la mayoría de assets" en Crysis 3, que es un FPS. Conclusión: 512 px/m como base de entorno y ×2 por cada escalón de cercanía o importancia.
- Error común: invertir las unidades. 1024 px sobre 4 m = 2,56 px/cm, no cm/px. — https://forums.unrealengine.com/t/resolution-texel-density/387342 [snippet]

### Padding y margen por resolución y mip
- Maya: margen mínimo de **2 px al borde y 4 px entre islas**. "every LOD/Mipmap step requires **double** the shell spacing". Para una textura de 2048 con 3 escalones (hasta 512): ≥16 px entre islas y 8 px al borde. — https://help.autodesk.com/cloudhelp/2017/ENU/Maya/files/GUID-1CEF8A5B-1051-40F1-ACFE-F29AD066F56F.htm [leído]
- Manual de artistas 3D, padding **por isla** (el hueco entre islas es el doble): 4096 → 16–32 px; 2048 → 8–16; 1024 → 4–8; 512 → 2–4; 256 → 1–2; 128 → 0,5–1. Al borde de la textura basta 1 px. — handbook [leído]
- Plarium: fórmula padding = (ResBase / ResMínima) × PaddingEnMínima, con potencias de 2. Ejemplo propio: base 1024, mínima 256 y 1 px → 4 px. — https://company.plarium.com/en/articles/pixel-padding-and-bleeding-detection-in-3d-modeling [leído]
- Polycount: elige el mip mínimo que debe verse limpio; a 128² hacen falta ≥2 px con UVs alineados a píxel, lo que da **16 px a 1024²**. — https://polycount.com/discussion/191707/padding [snippet]
- Gamedev.net: el padding mínimo son los píxeles de interpolación en el mip más grueso, multiplicado por 2^n en los mips mayores. — https://nene.gamedev.net/forums/topic/699809-uv-maps-with-linear-filtering-problem [snippet]
- Unity (legacy): el hueco entre islas debe ser ≥2× el edge padding. — https://docs.unity3d.com/462/Documentation/Manual/HOWTO-alphamaps.html [snippet]
- Lightmaps: Unity, Pack Margin por defecto **4 px suponiendo un lightmap de 1024²**, rango 1–64; las islas deben estar "at least two full texels apart". Unity Angle Error 8 % y Area Error 15 % por defecto. — Unity 2018.4 lightmap UVs [leído]
- UE3: 4 texels para evitar todo sangrado, por la compresión DXT (bloques de 4×4). UE4: 1 px de padding por lado en la rejilla manual (rejilla = 1 / resolución del lightmap). — https://docs.unrealengine.com/udk/Three/LightMapUnwrapping.html [snippet, 403]; https://docs.unrealengine.com/4.26/WorkingWithContent/Types/StaticMeshes/LightmapUnwrapping [snippet]
- **Contradicción:** al borde, 1 px (handbook) frente a 2 px (Maya). Entre islas a 2048, entre 8–16 px por isla (16–32 de hueco, handbook) y 16 px de hueco (Maya). Las cifras dependen de si se mide el padding por isla o el hueco total, así que hay que fijar la definición en la skill.
- Substance Painter: el padding es una dilatación después del bake que extiende píxeles hasta la isla vecina o el borde. — https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/technical-support/workflow-issues/export-issues/texture-dilation-or-padding [snippet]

### Orientación y enderezado de islas
- Con resoluciones bajas se prefieren bordes de isla horizontales o verticales para evitar escalones; las diagonales muestran más. — https://polycount.com/discussion/comment/2809197 [snippet]
- Razón LOD: con islas rectas, quitar loops en los LODs no rompe la textura; "the more its curved the more visible this will become". — https://polycount.com/discussion/comment/2792169 [snippet]
- BeamNG: enderezar los bordes de panel para biseles limpios "without anti-aliasing artifacts". Misma densidad en todos los paneles para que el bisel tenga el mismo ancho. Mover juntos los vértices de borde e interiores. Solapar formas similares. — https://documentation.beamng.com/modding/vehicle/vehicle-art/uv-unwrapping/making-edges-straight/ [leído]
- La mayoría de los empaquetadores rotan solo en pasos de 90°, lo que reduce los bordes dentados. Enderezar introduce algo de distorsión. — handbook [leído]

### UVs solapados y espejados frente a normal maps
- Espejar UV invierte el tangent space y produce costuras o iluminación invertida. Antes del bake se sacan los UV espejados fuera de 0–1 (offset +1) y solo se hornea la mitad "frontal". Aun así queda una costura leve con mucho gloss o metal. — https://answers.unrealengine.com/questions/42813/normal-map-with-mirror-uv.html [snippet]; Polycount 2552070 [snippet]
- Un UV con solapes no sirve como lightmap ("shadows will bake on top of each other"). El lightmap necesita otro canal sin solapes. — Polycount [snippet]; Unreal "Generate Lightmap UVs" crea "unique, non-overlapping" UVs [leído en la referencia de importación FBX de Unreal]
- Espejar al exportar duplica el espacio útil. No pongas costuras a ambos lados del espejo, y deja un loop en la línea central para poder deshacer el espejo. — handbook [leído]
- Maya: apilar islas idénticas ("Stack Shells") para espejados en juegos. — Maya UV tips [leído]
- Torgo: soldar los vértices UV de caras solapadas (si las 4 caras son iguales, soldarlas), porque si no se duplican vértices. — torgo3000 [leído]

### Trim sheets, atlas y paletas
- Trim sheets: la densidad entre trims cuesta mantenerla consistente, y a veces se sube a propósito para que no pixele. — https://polycount.com/discussion/comment/2800746 [snippet]
- TrimForge (herramienta): alinea las tiras a los mips, añade padding y avisa de tiras **<16 px** o de resoluciones que no sean potencia de 2. — https://superhivemarket.com/products/trimforge--trim-sheet-workflow/versions [snippet]
- Ejemplo de tiras a 5,12 px/cm: un plano de 400 cm a 2048 px y uno de 200 cm a 1024 px. — https://medium.com/@legacykraft/trim-sheet-detailed-breakdown-bd35c78d16c3 [snippet]
- Paleta de color: los UV de cada cara apuntan al **centro** de un píxel o celda de la paleta, con 1 material y 1 draw call para toda la malla. Textura sin compresión, sin mipmaps e interpolación Closest. Un degradado cabe en una textura de 6×2 px. — https://www.blendernation.com/2020/05/21/texturing-low-poly-art-with-color-palettes/ [snippet]; https://forum.godotengine.org/t/tiny-texture-size-for-color-palette-recommended/130174 [snippet]; https://www.gamedev.net/blogs/entry/2264805-dynamic-color-palettes/ [snippet]

---

## 5. Materiales y draw calls
- Fortnite/UEFN: "Minimizing the number of material slots on a mesh is one of the best ways to reduce draw calls". "Ideally, you should have 1 material per mesh." 10 mallas × 5 materiales = 50 draw calls; 100 mallas = 500. Un escritorio con objetos sueltos cuesta 11–12 llamadas, y fusionado con un solo material, 1. Nanite: 1 draw call por material para todas las mallas Nanite. Los LOD autogenerados mantienen el número de materiales. — https://dev.epicgames.com/documentation/fortnite/reducing-draw-calls-in-fortnite [leído]
- Unreal móvil: las draw calls dependen de las mallas únicas y de los "unique material IDs each mesh is using". Objetivo: **~700 draw calls en Galaxy Tab S6 y <500 en gama baja**; proyectos HMI ~100 (mejor <50). Ejemplo de coche: 5–6 mallas con un material cada una. — https://dev.epicgames.com/documentation/en-us/unreal-engine/optimization-and-development-best-practices-for-mobile-projects-in-unreal-engine [leído]
- Unity: el batching solo agrupa objetos con el mismo material, así que hay que compartir materiales. Static batching usa búferes de hasta 64.000 vértices. Para variar por objeto, MaterialPropertyBlock en vez de materiales distintos. — https://docs.unity3d.com/Manual/DrawCallBatching.html [snippet]
- Unity, personajes: 1 SkinnedMeshRenderer por personaje (dos mallas pueden doblar el coste). "two or three Materials per character should be sufficient in almost all cases"; solo más si hace falta otro shader (por ejemplo, ojos). Unos 30 huesos en móvil (versiones antiguas). — https://docs.unity3d.com/2019.3/Documentation/Manual/ModelingOptimizedCharacters.html [snippet]
- Guía móvil (terceros): 1 material para props y 1–2 para personajes. — https://cursa.app/en/page/asset-optimization-for-mobile-games-size-memory-and-quality-trade-offs [snippet]
- Torgo: agrupar piezas repetidas (ventanas, puertas) con una textura y un material comunes, para que quepan en una sola draw call. — torgo3000 [leído]
- **Contradicción:** según Fortnite, cada slot es una draw call (2 slots = 2 llamadas). Un foro de UE dice malla + 1 por material (5 materiales = 6 llamadas). — https://forums.unrealengine.com/t/how-expensive-is-it-to-use-2-3-material-slots-per-mesh-should-i-bake-all-of-my-textures-to-uv-maps-instead/828380 [snippet]. Prima la fuente oficial (1 por sección), sin contar sombras ni pases extra.

---

## 6. Exportación a Unity, Unreal, Godot y glTF

### Escala, ejes, transformaciones y pivote
- **glTF:** "right-handed coordinate system", "+Y as up, +Z as forward, and -X as right; the front of a glTF asset faces +Z". "The units for all linear distances are meters." — https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html [leído]
- **Unity:** "Unity's physics system expects 1 m in the game world to be 1 unit in the imported file". Bake Axis Conversion hornea la conversión de ejes en los vértices; si está desactivado, la compensa en el Transform raíz. — Unity FBXImporter-Model [leído]
- Blender → Unity por FBX: Scale 1,00 y Apply Scalings = "FBX Units Scale" (o "FBX All"). **Contradicción** en los ejes: unos usan Y Forward / Z Up, otros -Y Forward / Z Up, y otros rotan -90° en X y aplican. Apply Transform (experimental) "does not work properly" según unos y funciona según otros; falla con jerarquías de más de 2 niveles y con armatures. — https://discussions.unity.com/t/blender-fbx-export-settings/661419 [snippet]; https://weisl.github.io/exporter_guide_unity [snippet]; https://www.katsbits.com/codex/unity-blender-fbx-scale [snippet]
- **Unreal:** "Convert Scene Unit" convierte a la unidad de UE, centímetros; "Force Front XAxis" usa X como frente en vez de -Y. — Referencia de importación FBX de UE [leído]
- Blender → Unreal: con escala de unidad 1 las static meshes salen bien (UE escala ×100), pero las skeletal no; muchos usan Unit Scale 0,01. **Contradicción:** los devs de Blender advierten de que una escala de unidad ≠1 rompe otras partes de Blender. — https://forums.unrealengine.com/t/blender-fbx-export-transform-issues/149525 [snippet]; https://developer.blender.org/T51704 [snippet]
- Pivote en Unreal: "The pivot point is always located at the origin (0,0,0) when exporting". Modelar en el origen, idealmente con una esquina en el origen para que encaje en la rejilla. Los LODs deben estar "aligned and occupying the same space with the same pivot point". — https://dev.epicgames.com/documentation/en-us/unreal-engine/fbx-static-mesh-pipeline-in-unreal-engine [leído]
- Godot: aplicar la transformación en el DCC antes de exportar. Apply Root Scale aplica la escala a la malla y deja la raíz en (1,1,1). — https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/import_configuration.html [leído]
- Godot: glTF 2.0 es el formato "recommended". .blend llama a Blender para exportar a glTF, y todo el equipo necesita Blender. FBX usa ufbx desde 4.3. Blender exporta los materiales con backface culling desactivado (activarlo en el material). — https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/available_formats.html [leído]

### Convenciones de nombres
- **Unreal, colisión:** `UBX_[RenderMesh]_##` caja (prisma rectangular; mover vértices la rompe); `UCP_` cápsula; `USP_` esfera (~8 segmentos bastan, se convierte en una primitiva real); `UCX_` convexo ("any completely closed convex 3D shape"). El nombre debe ser idéntico al de la malla render, con sufijos _00, _01… Esferas y cajas fallan con escala no uniforme. Los convexos funcionan mejor sin intersectarse (dejar hueco). Van en el mismo FBX, y si hay varias mallas solo se importa la colisión de la primera. — UE FBX static mesh pipeline [leído]
- **Unreal, LOD:** la doc oficial no documenta la detección de `_LOD0`/`_LOD1`. Requiere un LOD Group en el FBX, "Import LODs" activado y, en Maya/Max, exportar animación. **Contradicción:** según un foro, Foo_LOD0/Foo_LOD1 se ordenan por el nombre; según otros, se importan como mallas separadas o en orden invertido (Blender 2.80), y el importador solo mira el "LodIndex". Desde Blender: un Empty con la custom property `fbx_type = LodGroup`. — https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-static-mesh-lods-using-fbx-in-unreal-engine [leído]; https://forums.unrealengine.com/t/automatic-lods-import-and-setup-from-a-single-fbx-file-exported-from-blender/67139 [snippet]; https://forums.unrealengine.com/t/blender-2-80-and-exporting-static-mesh-with-lods-how/130391 [snippet]
- **Unity, LOD:** `Nombre_LOD0` (el más detallado), `_LOD1`, `_LOD2`… agrupados bajo un padre; Unity crea el LOD Group automáticamente. — https://docs.unity3d.com/es/Manual/importing-lod-meshes.html [leído]
- **Godot, sufijos** (separador `-`, `$` o `_`): `-col` (colisión trimesh estática, precisa y lenta, para niveles), `-convcol` (convexa), `-colonly` / `-convcolonly` (borra la malla y deja solo la colisión), `-occ` / `-occonly` (occluder), `-navmesh`, `-rigid`, `-vehicle`, `-wheel`, `-noimp` (no importar), `-alpha`, `-vcol`, `-loop` / `-cycle` (animación). Se recomiendan primitivas antes que trimesh o convexos. — https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html [leído]
- **Contradicción en Godot:** la doc estable dice que los sufijos "are case-insensitive"; la doc 4.2 dice "case-sensitive". Usar minúsculas siempre. — 4.2: https://docs.godotengine.org/en/4.2/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html [snippet]
- **Godot, LOD:** no hay sufijo de LOD. Los LOD se generan automáticamente al importar con meshoptimizer ("Generate LODs"). Para LODs hechos a mano: visibility ranges (HLOD). — https://docs.godotengine.org/en/stable/tutorials/3d/mesh_lod.html [snippet]; import configuration [leído]

### Tangent space (MikkTSpace)
- glTF: "When normals are not specified, client implementations MUST calculate flat normals". "When tangents are not specified, client implementations SHOULD calculate tangents using default MikkTSpace algorithms". TANGENT.w debe valer ±1,0, y el bitangente = cross(normal, tangent.xyz) × w. NORMAL normalizado. — glTF 2.0 spec [leído]
- Blender (normal map de glTF): el nodo Normal Map debe quedarse en Tangent Space, el único tipo soportado por glTF. Convención +Y (OpenGL). — Blender glTF manual [snippet]
- Unity: Tangents = Import / Calculate Legacy / Calculate Legacy - Split Tangent / **Calculate Mikktspace** (por defecto con Normals=Calculate) / None. Sin tangentes no funcionan los shaders con normal map. — Unity FBXImporter-Model [leído]. Unity usa MikkTSpace desde 5.3 (otro post dice 5.4: contradicción menor). — https://discussions.unity.com/t/unity-5-3beta5-is-now-compatible-with-xnormal-and-several-other-bakers-mikktspace-standard/604370 [snippet]
- Godot: "Ensure Tangents" genera tangentes con MikkTSpace si faltan, pero se recomienda que las genere el DCC al exportar. — Godot import configuration [leído]; Godot 4.0 importing scenes [snippet]
- Substance: per-fragment desactivado = compatible con xNormal y Unity 5.3+; per-fragment activado o `mikkunrealtspace` = compatible con "Unreal Engine 4, Blender and Unity HDRP". — https://experienceleague.adobe.com/en/docs/substance-3d/bakers/features/tangent-space [leído]
- Canal verde: Unity, Blender, Maya, Marmoset y glTF/Godot usan OpenGL (Y+); UE4/5, CryEngine y 3ds Max usan DirectX (Y−). — https://lists.blender.org/pipermail/bf-committers/2017-April/048312.html [snippet]. **Contradicción:** un blog dice que Unity voltea los mapas DirectX solo, y un usuario de Polycount lo niega. — https://www.strayspark.studio/blog/directx-vs-opengl-normal-maps-explained [snippet]; https://polycount.com/discussion/comment/2795014 [snippet]
- Para que el bake de Blender cuadre en UE: exportar el FBX con tangentes y bitangentes de Blender (MikkTSpace) e importar con "Import Normals and Tangents"; o voltear el verde. — https://forums.unrealengine.com/t/normal-maps-baked-in-blender-are-incorrectly-rendered/291743 [snippet]
- Mapa sincronizado = mismo tangent basis + misma triangulación + mismos normales en el baker y en el motor. Voltear el verde solo arregla la convención, no un tangent basis distinto. — https://www.seeles.ai/features/tools/dcc-normal-map-format-tangent-space-guide [snippet]

---

## Consenso sin fuente
(Práctica común o aritmética; no la encontré escrita en una fuente fiable durante esta sesión.)
- Euler para una malla triangular cerrada de género 0: V ≈ T/2 + 2. Vértices GPU / triángulos ≈ 0,5 si no hay divisiones y llega a 3,0 en triángulos sueltos (flat shading total). Un cubo: 8 posiciones, 12 tris; con flat shading o 6 islas UV, 24 vértices GPU (ratio 2,0).
- Una malla con N materiales se parte en N secciones; los vértices del borde entre materiales se duplican (un búfer de índices por sección).
- Texel density: subir o bajar en escalones ×2 (256 / 512 / 1024 / 2048 px/m) para que el mip resultante cuadre.
- Padding en múltiplos de 4 px por los bloques de 4×4 de BCn/DXT, y potencias de 2 en tamaños de textura.
- Triangular con un modificador Triangulate (Beauty o Shortest Diagonal) al final del stack, y hornear y exportar desde esa misma malla.
- Origen del UV en glTF: (0,0) arriba a la izquierda, mientras que Blender usa abajo a la izquierda; el exportador hace el flip V. Origen del pivote: base del objeto en props de suelo, bisagra en puertas.
- Prefijos de colisión en Unity: no hay convención oficial; se usan MeshCollider o primitivas a mano.
- Hard edge en todos los bordes ≥ ~80–90° y en todas las costuras UV de islas planas; suave en curvas.
- Las mallas espejadas en Blender con Mirror sin aplicar exportan bien si se aplican los modificadores. Los UV espejados se dejan apilados encima del original solo si el bake ignora el duplicado (offset +1 durante el bake).

---

## Candidatos a regla
1. **Mide vértices GPU, no vértices de Blender.** Un vértice GPU es una tupla única (posición, normal, UV de cada canal, color). Objetivo: GPU_verts / tris ≤ 1,0 en props low-poly con UV y ≤ 1,5 en mallas con muchas islas. Si pasa de 2,0 es una alarma. Base: ACMR real en [0,5..1,5] según las divisiones (meshoptimizer README [leído]); 364→620 = ×1,7 (Unity forum [snippet]); hasta ×3 (UE forum [snippet]).
2. **Haz coincidir siempre borde duro y costura UV.** Todo borde sharp debe ser costura UV; una costura no necesita ser sharp, pero marcarla sale gratis en vértices. Fuentes: Marmoset [leído], handbook [leído], Polycount [snippet].
3. **Umbral de borde duro: ≥80° (props, bakes) o 30° (low-poly facetado sin normal map).** Para bakes, endurece solo los cantos de ~90° (el Hard Angle de Unity es 88° por defecto [leído]; el ejemplo de Modo, 80° [snippet]). Para estilo plano, Smooth by Angle a 30° (por defecto heredado en Blender [snippet]).
4. **Sin normal map en hard surface: bisel de 1 segmento y Weighted Normal (Face Area, weight 50).** Evita gradientes en las caras grandes con un solo grupo de suavizado y 0 divisiones por borde duro (Polycount FWN [snippet]).
5. **Triangula antes de hornear y exporta exactamente la malla horneada.** Usa el modificador Triangulate, no la opción del FBX si hay custom normals (bug T100334 [snippet]). Fuentes: Adobe [leído], Marmoset [leído].
6. **Triángulos: ≥10 px de área y ≥10 px en la dimensión menor a la distancia de uso; casi equiláteros.** Si no se cumple, toca LOD. Fuente: Android/Arm [leído]; quads de 2×2 (unrealartoptimization [leído]).
7. **Tapas de cilindro y n-gons circulares: triangulación de área máxima, nunca abanico desde el centro.** Fuente: Humus [leído].
8. **LOD: −50 % de triángulos por nivel; no hagas LOD de props que ya son muy low-poly.** Fuente: Android [leído].
9. **Texel density por defecto: 512 px/m (5,12 px/cm) en entorno o tercera persona, 1024 px/m en primera persona o hero, 256 px/m en top-down o móvil bajo.** Tolerancia propuesta ±10 % dentro de un asset. Fuentes: Maxon [leído], CryEngine [leído], Polycount [snippet].
10. **Padding = 2 px × 2^(número de mips que deben verse limpios).** Equivale a un hueco entre islas de ≥16 px a 2048 si hay que bajar hasta 512 (Maya [leído]), y ≥16 px a 1024 si hay que bajar hasta 128 (Polycount [snippet]). Margen al borde ≥ la mitad del hueco. Fórmula: Plarium [leído].
11. **Lightmap UV (canal 2): sin solapes y con ≥2 texels entre islas a la resolución del lightmap.** Unity Pack Margin de 4 px @1024 por defecto [leído]; UE genera UVs "unique, non-overlapping" [leído].
12. **Islas rectas: endereza las islas de superficies planas y alinéalas con U o V; rota solo en pasos de 90°.** Fuentes: BeamNG [leído], handbook [leído].
13. **UV espejados: apila la mitad espejada exactamente encima y desplázala +1 en U durante el bake.** Prohibido en el canal de lightmap. Fuentes: Polycount y UE answers [snippet].
14. **Materiales: 1 por prop y 2–3 como máximo por personaje** (solo si cambia el shader). Cada slot es una draw call. Fuentes: Fortnite [leído], Unity personajes [snippet].
15. **Estilo low-poly sin texturas: un atlas de paleta común con UVs en el centro del píxel, sin compresión, sin mips y con filtro Closest; 1 material para todo el kit.** Fuentes: BlenderNation, Godot forum [snippet].
16. **Escala real: 1 BU = 1 m.** glTF en metros con +Y up [leído]; Unity 1 unidad = 1 m [leído]; Unreal en cm, con Convert Scene Unit [leído]. Aplica la rotación y la escala (1,1,1) antes de exportar.
17. **Pivote: el origen del objeto está en (0,0,0) del archivo exportado** (UE [leído]); colócalo en la base o en el punto de giro, y los LODs comparten el mismo pivote [leído].
18. **Nombres por motor:** UE `UCX_/UBX_/USP_/UCP_<Malla>_00`; Unity `<Malla>_LOD0..n`; Godot `<nombre>-col / -convcol / -colonly / -noimp` en minúsculas. Fuentes: docs de cada motor [leído].
19. **Tangent space: MikkTSpace en todo el pipeline.** Exporta tangentes desde Blender (FBX Tangent Space o glTF Tangents), importa sin recalcular (UE "Import Normals and Tangents"; Unity Tangents=Import o Calculate Mikktspace) y usa el verde Y+ salvo en Unreal (Y−). Fuentes: glTF spec [leído], Unity [leído], UE [leído], Adobe [leído].
20. **Mantén ≤65.535 vértices GPU por malla y sección** (índices de 16 bits). En móvil, ≤300 vértices para dynamic batching de Unity. Fuentes: Android [leído], Unity [leído].

---

## Para medir en laboratorio
1. **Ratio vértices GPU / tris en Blender:** script bmesh que cuente las tuplas únicas (posición, normal de loop, UV de cada canal). Comparar cubo flat (24 esperado), cubo smooth con 1 isla y 6 islas, y un prop real; validar contra el `vertex count` del glTF exportado (accessor POSITION.count).
2. **¿Se suman las divisiones?** Marcar sharp sobre costuras existentes y comprobar que el recuento GPU no sube.
3. **Coste de un segundo UV (lightmap):** medir cuántos vértices añade un canal UV2 con otras costuras.
4. **Defaults reales de Blender 5.x:** Weighted Normal (¿modo Face Area o Angle?, weight 50, threshold 0,01), ángulo de Smooth by Angle y método del modificador Triangulate (¿Beauty?). Leer los valores con bpy.
5. **Triangulación y bake:** hornear un normal map sobre un quad mesh, triangular después con Beauty frente a Fixed, y medir el error en píxeles (diferencia contra el render de referencia).
6. **Diagonal de quads no planos:** con Shortest frente a Longest frente a Beauty en un cilindro torcido, medir el cambio de silueta (IoU contra la high-poly).
7. **Bug T100334:** exportar FBX con custom normals y Triangulate Faces en 5.x; reimportar y comparar normales.
8. **Padding y mips:** hornear con 2/4/8/16 px a 2048, generar mips y medir en qué mip aparece sangrado de color en las costuras.
9. **Densidad de texel:** script que calcule px/m por isla (área UV × res² / área 3D) y la varianza dentro del asset; comprobar la tolerancia de ±10 %.
10. **Weighted Normal frente a bordes duros:** comparar el recuento de vértices GPU y el gradiente máximo de sombreado (render de una cara plana grande: desviación de luminancia) en una caja biselada.
11. **Ejes y escala glTF:** exportar un cubo de 1 m con "+Y Up" y comprobar en el JSON el accessor min/max (±0,5) y que el frente (−Y en Blender) sale como +Z.
12. **Sufijos de Godot:** comprobar si `-COL` (mayúsculas) funciona en Godot 4.x actual, que es la contradicción entre las docs 4.2 y stable.
13. **Triángulos finos:** script que marque triángulos con ratio arista mayor / altura > X y estime su tamaño en píxeles a una distancia y FOV dados (criterio Android de <10 px).
14. **Humus max-area frente a abanico** en tapas de 16/32/64 lados: medir la suma de perímetros de los triángulos (proxy de quad overdraw) y el ángulo mínimo.
