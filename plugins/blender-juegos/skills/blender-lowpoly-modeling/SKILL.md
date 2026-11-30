---
name: blender-lowpoly-modeling
description: Presupuesto y silueta para modelos low poly de juegos. Cubre el presupuesto de triángulos por frame y por tipo de asset (móvil, Switch, PC, VR, Roblox; props, personajes, armas, edificios), dónde gastar polígonos (silueta frente a interior), cuántos lados llevan cilindros y esferas según los píxeles en pantalla, qué detalle va en geometría y cuál en textura o normal map, caras ocultas, triángulos muy pequeños o finos y el flujo blockout → low poly final; incluye budget_check.py y screen_size.py. Úsala al decidir cuántos triángulos gastar y dónde.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Low poly: presupuesto y silueta

**Principio:** un triángulo se gasta donde cambia la silueta, la deformación o una sombra visible. El resto va a textura o a normal map. El presupuesto se fija por frame, se reparte por asset y se **mide** en triángulos de la malla evaluada. Cada regla lleva su etiqueta de origen (`references/fuentes.md`).

**Cuándo usar otra skill:** forma y silueta en blanco y negro → `blender-form-blockout`. Cilindros de mid-poly, bevel y Weighted Normal → `blender-hard-surface`. Vértices GPU, costuras, export por motor → `blender-game-mesh`. Roblox (límites y export) → `blender-roblox`. LODs, colisión y bake → `blender-lod-collision`. Bucles de articulación y personajes → `blender-lowpoly-characters`. Estilo facetado y kits → `blender-lowpoly-style`. Poles y bucles → `blender-topology`. QA final → `blender-asset-qa`.

## 1. Presupuesto por frame

1. **Fija el total de la escena y reparte hacia abajo.** Móvil 100 k–210 k tris por frame (Unity ≤ 100 k vértices; Azur 100–150 k; Arm 210 k a 30 fps). Quest 2: 0.75–1 M. PC-VR: 1–2 M. Roblox: 1 M tris y 1 000 draw calls es el techo oficial; apunta a 500 k y 500. Porque todos los assets comparten el mismo frame. `[fuente: Unity, Android/Arm, Azur, Meta, Roblox doc]`
   - Las fuentes mezclan "polígonos", "caras" y "tris" y Unity cuenta vértices tras dividir normales y UV. Compara siempre en triángulos de la malla evaluada. `[fuente: Unity manual]`
   - Switch no tiene cifras oficiales: Epic lo trata como móvil, usa la fila de móvil. `[fuente: Epic Fortnite]`
   - Cada slot de material es un draw call: 1 por prop en móvil, Switch y Roblox. `[fuente: Epic Fortnite, Unity 4.6]`

## 2. Presupuesto por asset

2. **Props (Epic, LOD0, jugador de 192 cm).** Polígonos máximos: pequeño 400 / 700 / 1 200, mediano 900 / 2 000 / 4 000, grande 2 500 / 6 000 / 9 000 (simple / media / compleja). Vértices máximos: 1 000 / 3 000 / 5 000. Más de 20 000 vértices sin LODs es un aviso. `[fuente: Epic Fortnite]`
   - Una malla debe quedar por debajo de 65 535 vértices GPU (índices de 16 bits). `[fuente: Android/Arm]`
   - Edificio: ~9 000 (grande compleja); un rascacielos móvil ~7 000 en LOD0. `[fuente: Epic Fortnite, Azur]`
3. **Personajes por era y plataforma:** PS1 ~500–1 000, PS2 4–7 k, PS3/360 5–12 k, moderno 25–80 k; móvil 300–8 000. Cuantos más personajes en pantalla, menos tris cada uno (Arm: 11 000 con uno solo, 360 en multitud). Detalle y tiers → `blender-lowpoly-characters`. `[fuente: PlayStation Blog, Unity 4.6, CryEngine 3, Overwatch, Azur, Android/Arm]`
   - **Conflicto:** Overwatch LOD0 = 30 k según GosuGamers (cita del estudio) y 45 k según el 3D Artist's Handbook. Usa 30 k. `[fuente: GosuGamers, 3D Artist's Handbook]`
4. **Arma en primera persona:** objetivo 20 k, tope 30 k (AAA PC y consola). El arma de mundo es ~la mitad (Overwatch 15 k). No hay cifra fiable para móvil. `[fuente: 80.lv]`

## 3. Dónde gastar

5. **Un detalle gana geometría solo si cambia la silueta ≥ 1–2 px a la distancia de juego más cercana, o proyecta una sombra visible.** 1 px en metros = diámetro del objeto / px en pantalla (un personaje de 1.8 m en 450 px: 1 px ≈ 4 mm; un relieve de 2 mm va al normal map). Si no llega, va a textura o normal map. En VR las formas macro (tornillos, juntas) se quedan en geometría. `[fuente: Simplygon, Polycount]` `[derivado]`
   - El normal map solo capta cambios de dirección y nada menor a 1 texel. `[fuente: Marmoset]`
6. **Lados de cilindros y esferas por píxeles.** Mide el diámetro H en pantalla y toma N de esta tabla: el menor N sin ningún píxel con error > 50 %.

   | H (px) | 20 | 50 | 100 | 200 |
   |---|---|---|---|---|
   | N | 10 | 16 | 24 | 36 |

   `[medido: lab M7]` Para low poly estilizado acepta 2–4 px de error: H=100 → 12 (tol 2) u 8 (tol 4). `[fuente: Simplygon, Godot]`
   - La fórmula de sagita (`cyl_segments.py` de `blender-hard-surface`, tol 0.5 px) coincide hasta 50 px y queda corta 1–4 lados arriba (H=200: fórmula 32, medido 36). Con tol 1 px es optimista (H=100: 16). Usa la tabla medida o `screen_size.py`. `[medido: lab M7]`
   - Redondea N hacia arriba a múltiplo de 4 (H=20: 10 → 12) y usa el mismo N en cilindros que se cruzan (`blender-hard-surface`). `[derivado]`
   - Pasar un miembro de 6 a 10 lados cuesta solo ~10 tris. `[fuente: Polycount 1559950]`
7. **Cada bucle interior debe justificarse** por silueta, deformación o sombreado. Arm quitó los bordes que no tocan la silueta (584 frente a 704 tris, −17 %) sin cambio visible. `[fuente: Android/Arm]`
8. **Reduce primero las zonas planas y protege el contorno.** `[fuente: Android/Arm, Epic LOD]`
9. **Densidad donde mira el jugador:** cara, manos y arma en personajes, mira trasera en armas FP, parte trasera del coche en carreras. Atrás y abajo, menos. El reparto cara/cuerpo cambia por juego (Kratos: 21 % PS2, 9 % PS3, 40 % PS4): no hay fracción universal. `[fuente: 80.lv Overwatch, Simplygon/Forza, PlayStation Blog]`
10. **Caras nunca visibles.**
    - Bórralas en props estáticos o instanciados en móvil, y hornea después de borrar. `[fuente: Android/Arm]`
    - Consérvalas si el prop puede voltearse (una mesa sin base no se vuelca) o si bloquean luz o sombra (una caja sin fondo deja pasar la luz). `[fuente: Android/Arm, foros Unreal y Blender Artists]`
    - **Conflicto:** Android dice "borra lo que nunca se ve"; los foros dicen que el ahorro es marginal salvo en móvil o con cientos de instancias. Elige por plataforma y por si el objeto se mueve.
11. **Triángulos ≥ 10 px² de área y ninguno con una dimensión < 10 px** a la distancia típica. Si no se cumple, quita el detalle o usa LOD. La GPU sombrea en quads de 2×2 px y los triángulos finos o pequeños desperdician trabajo. `[fuente: Android/Arm, Unreal Art Optimization]`
    - **Conflicto:** Nanite apunta a ~1 tri por píxel con un rasterizador por software. En el pipeline clásico, sobre todo móvil, vale ≥ 10 px. `[fuente: Karis, SIGGRAPH 2021]`
    - Las facetas de un cilindro cerca de la silueta salen finas en la vista lateral: es normal y no se arregla con más lados.
12. **Exagera las formas pequeñas importantes** (manos, armas) en vez de añadir tris. `[fuente: Android/Arm]`

## 4. Flujo

13. **Blockout → low poly final**, en este orden: `[fuente: 80.lv low-poly, Sketchfab silueta]`
    1. Blockout grande → mediano → pequeño (`blender-form-blockout`).
    2. Test de silueta: relleno negro, 3 vistas, al tamaño de juego (`blender-form-blockout/scripts/silhouette.py`). Arreglado el contorno, sigue.
    3. Low poly: conserva solo el detalle que cambia la silueta.
    4. Cuenta contra el presupuesto: `budget_check.py`.
    5. Auditoría de pantalla: `screen_size.py`.
    - Prueba en el dispositivo destino, no solo en el monitor. `[fuente: Android/Arm]`

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Prop sobre el tope de su clase | Detalle que no cambia la silueta | Mide con `screen_size.py`; quita bucles interiores (7), reduce planos (8) |
| Columna facetada a distancia de juego | N bajo para sus píxeles | Tabla M7 (6) |
| Demasiados lados en algo pequeño | N pensado a cámara cercana | Calcula H en px y baja N (6) |
| Parpadeo en biseles largos lejanos | Triángulos finos < 10 px | Quita el bisel o haz LOD (11) |
| Tornillos y remaches que no se ven | Detalle < 2 px | A textura o normal map (5) |
| Mesa sin base que se ve rara al volcar | Cara inferior borrada | Consérvala en props movibles (10) |
| GPU verts ≫ triángulos | Aristas duras, costuras o flat (→ `blender-game-mesh`) | Revisa shading y costuras antes de culpar al conteo (2) |
| Personaje cargado en la cara, débil en la silueta | Densidad mal repartida | Mueve tris de piernas y espalda a manos y cara (9) |

## Cómo verifico (scripts)

Todos imprimen `@@JSON@@{...}` (`run(**kw) -> dict`) y un `verdict` con el número de regla. `S` = `scripts/`.

```bash
blender -b f.blend -P S/budget_check.py -- --obj Crate Barrel --class small --platform mobile   # --all, --complexity simple|medium|complex
blender -b f.blend -P S/screen_size.py -- --obj Prop --px 400 [--view front|side|top] [--radius 0.05]
blender -b f.blend -P S/screen_size.py -- --obj Prop --distance 6 --fov 60 --res 1920x1080      # o --camera Camera
blender -b --factory-startup -P S/budget_check.py -- --demo
blender -b --factory-startup -P S/screen_size.py -- --demo
```

- **`budget_check.py`:** clases `small|medium|large|character|weapon_fp|building|vehicle`, plataformas `mobile|switch|pc|vr|roblox`. Da triángulos evaluados, vértices GPU (definición L1), slots de material y el veredicto (OK / over by X %) por objeto, y el total frente al presupuesto de frame. Las tablas están en el script con su fuente.
- **`screen_size.py`:** da píxeles de alto y metros por píxel. Calcula N de cada cilindro (lee el N actual del anillo en eje Z) con la tabla M7. Da el % de triángulos con área < 10 px² y con altura < 10 px, los 5 peores con su posición y las piezas sueltas < 2 px. Proyecta ortográfico (frente, lado, arriba) o con la cámara de la escena (`--camera`); solo cuenta triángulos de cara al observador.
- Las dos son heurísticas: confirma con un render al tamaño de juego.

## Referencias

- `references/tablas.md`: tablas completas (props, frame por plataforma, personajes por era, conflictos). Léela al fijar el presupuesto de un proyecto.
- `references/fuentes.md`: URLs y origen de cada etiqueta.
