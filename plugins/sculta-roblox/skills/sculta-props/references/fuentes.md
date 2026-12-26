# Fuentes de sculta-props

## Medido en local (Sculta 0.4.7, npm `sculta-3d`, 2026-12-21)

- **lab S1:** escenas de prueba evaluadas con `sculta eval --strict --scene` y leídas en el GLB.
  - Escala y ejes: `box(2, 3, 4, z0=0)` → POSITION min (−1, 0, −1.5), max (1, 4, 1.5). Una parte en y=+4 de Sculta queda en z=−4 del glTF: (x, y, z) → (x, z, −y). El asset lleva `extras.sculta_unit = "m"` y no escala las posiciones.
  - Caras frente a triángulos: la caja imprime `F=6` y el GLB tiene 12 triángulos.
  - Suavizado por defecto: un `cyl(..., segs=12)` sin `flat()` sale con 48 vértices (lados lisos); la caja, con 24 (aristas duras).
  - Color: `vcolor(color=...)` escribe `COLOR_0` y la primitiva queda sin material. `mat(...)` con `faces=` en una parte genera 3 primitivas con 3 materiales en una sola malla.
  - Pivote: `pivot("base")` deja la malla con su base en el origen local y la posición en `node.translation`.
  - Esferas: `sphere(r, segs=8, rings=6)` = 80 triángulos.
- **benchmark 1 (2026-12-21):** el mismo encargo (espada y barril low poly) a dos agentes sin skills, uno con Sculta y otro con Blender 5.3 headless. Sculta: 33 564 tokens, 7 178 de salida, 56 s, 0,27 s por ejecución. Blender: 31 175 tokens, 12 171 de salida, 108 s, 2,6 s por ejecución. Calidad parecida. Lecciones que pasaron a reglas: pomo a escala real ilegible (9), quiebre por una sección intermedia en el `loft` (10), aro `pipe` con relieve desigual sobre 12 lados (11) y el operador `**` inexistente.

## De otras skills del repo

- `blender-roblox`: escala en studs, límites de MeshPart, colores de material que no llegan a Studio, multimaterial gris, vertex color y `MeshPart.Color`, pivotes. Probado en Studio el 2026-11-30 con FBX y el 3D Importer.
- `blender-lowpoly-modeling`: tabla de presupuestos de props (Epic Fortnite) y tabla M7 de lados por píxeles.
- `blender-hard-surface`: ancho legible y máximo del bisel.
- `blender-lowpoly-style`: coste en vértices GPU del facetado (lab L1).

## Externas

- **Sculta** (GPL-3.0): https://github.com/wrong-nebula/sculta. Referencia del lenguaje con `sculta spec`; la recomendación de solapar uniones ~0,02 está en el `SKILL.md` del paquete npm.

## Probado en Studio (2026-12-21, Vinegar en Linux, place sin publicar, File > Import 3D)

Archivos en `lab/sculta-studio/`: `sculta_test.glb` (espada unida en 1 parte con `vcolor` + flecha roja asimétrica a +X apuntando a −Y de Sculta) y `blender_atlas_lantern.glb` (farol de Blender con atlas de paleta embebido). Importer: Scale Unit = Stud, World Forward = Front, World Up = Top. Medido por MCP (`execute_luau`, `EditableMesh`, `screen_capture`).

- **Escala:** `Size` 0,95 × 3,93 × 0,26 (espada) y 1,1 × 2,4 × 1,1 (farol), iguales al GLB.
- **Partes:** 1 malla = 1 MeshPart (`Model > <nombre>_Node > MeshPart`), `Anchored` = false, `MeshPart.Color` = 163,162,165.
- **Frente:** la punta de la flecha (vértice único en el extremo) apunta a (0, 0, −1) en mundo = LookVector. La flecha, a +X de la espada en Sculta, queda a −X en Studio: giro de 180° en Y respecto a glTF, sin espejo.
- **Vertex color:** el `EditableMesh` trae 3 colores en la espada, iguales al `COLOR_0` lineal del GLB (acero 0,47/0,52/0,60). Se ve aun con `Color` gris (multiplicado, más oscuro). Studio lo muestra sin convertir: guarda G/R 0,61, B/R 0,13 en píxeles (lineal esperado 0,57/0,06; sRGB pedido 0,78/0,26). Una copia con los colores pasados a sRGB dentro de Studio dio G/R 0,88, B/R 0,30, como el render de Sculta. Con `rbx()` en el script, el GLB guarda (0,85, 0,66, 0,22) exactos.
- **Atlas en GLB (Blender):** llega como `MeshPart.TextureID` (sin SurfaceAppearance) y se ve bien.
