---
name: blender-lowpoly-characters
description: Personajes low poly para juegos en Blender — presupuesto por tier (PS1, móvil, estilizado, Roblox R15), lados de brazos y piernas, bucles de codo, rodilla, hombro y cadera para deformar con pocos polígonos (medido con una prueba de poses), manos (manopla, 3 o 5 dedos) y su coste, cara en geometría o en textura, estilo (expresión, brazos no tubulares, pelo en cuñas), reparto de triángulos por parte, silueta e influencias por vértice. Úsala al modelar o auditar un personaje de juego, al decidir cuántos bucles lleva una articulación o al correr un test de poses. Incluye scripts headless.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh/bpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Personajes low poly para juego

**Principio:** con pocos triángulos cada bucle debe ganar su sitio por silueta, por deformación o por animación facial. Se mide con una prueba de poses, no a ojo. Cada regla lleva su etiqueta de origen (`references/fuentes.md`). Los números de articulaciones salen del laboratorio M2 (tabla completa en `references/mediciones-m2.md`); el reparto por parte es dato débil (regla 8).

**Cuándo usar otra skill:**
- Presupuesto de escena y de props, píxeles en pantalla, cuántos lados por cilindro: `blender-lowpoly-modeling`.
- LOD, decimate, collision, bake: `blender-lod-collision`.
- Exportar a Roblox (FBX, escala en studs, R15, UGC, cages): `blender-roblox`.
- Topología general, polos, bucles faciales (regla 15): `blender-topology`.
- Silueta, proporciones, canon de cabezas: `blender-form-blockout`.
- Facetado, paleta de color, estilo PS1, kits: `blender-lowpoly-style`.
- Qué sale al exportar (vértices GPU, UV, shading): `blender-game-mesh`. Revisión final: `blender-asset-qa`.

## 1. Presupuesto

1. **Elige el tier primero y mide triángulos totales del personaje completo.** `[fuente: Android/Arm; Unity PS1 thread; itch 32-bit jam; Tuts+ Ninja y Kila; Polycount]`

   | Tier | Triángulos |
   |---|---|
   | Retro PS1 | 300–800 (media histórica 200–600) |
   | Móvil / estilizado | 1 000–3 000 (héroe hasta 5 000) |
   | Multitud móvil | ~360 por soldado (Arm) frente a 11 000 del protagonista único |
   | Moderno con normal map | ≥ 10 000 (Kila: ~10 000 polígonos) |
   | Roblox R15 (avatar de plataforma) | 10 742 en total: cabeza 4 000, torso 1 750, cada brazo 1 248, cada pierna 1 248 `[fuente: Roblox character-bodies]` |

   Las fuentes se contradicen en PS1: 200–400 (FAQ Polycount), "500 es generoso" (hilo Unity), ~600–732 (Snake, Crash). El techo real está más cerca de 500–800. Los rangos de arriba no cubren 5 000–10 000: ahí no hay tier en las fuentes. `char_budget.py` etiqueta el tier y avisa con `--tier`.
2. **Lados de brazos y piernas: 8 a ~1 200 tris; 6 (o 4) en antebrazo y pantorrilla bajo 800 tris; 7–8 en el torso.** Usa número par para que el espejo caiga en aristas. Porque cada lado extra añade 2 tris por segmento del tubo `[derivado]` y el ninja de 1 200 tris usa cilindros de 8 vértices. `[fuente: Tuts+ Ninja; Polycount 1381136 (snippet)]` `[consenso]` (par)

## 2. Articulaciones

3. **Bisagras (codo, rodilla): 2 bucles a ±0.4 r del pivote, con el pivote del hueso entre ellos.** `[medido: lab M2]` Tubo de 8 lados, doblado 90° / 135°:

   | Config | Volumen | Sección mínima (× r) | Pares auto-intersecados a 90° |
   |---|---|---|---|
   | 1 bucle en el pivote | 0.916 / 0.856 | 0.27 / 0.15 | 0 |
   | **2 bucles a ±0.4 r** | **0.954 / 0.922** | **0.47 / 0.41** | 8 |
   | 3 bucles (±0.5 r y centro) | 0.960 / 0.932 | 0.27 / 0.15 | 12 |
   | 3 bucles + cuña | ≈ 3 bucles | ≈ 3 bucles | ≈ 3 bucles |

   - Elige 2 bucles con presupuesto bajo: dan más volumen y la mejor sección. Elige 3 solo si importa más el volumen que el pellizco interior: la sección colapsa igual que con 1 bucle porque el bucle central cae sobre el eje `[derivado: M2, ambas dan 0.2706]`.
   - Las fuentes dicen 3 bucles (Tuts+ Ninja, Polycount 2642421: "todas las articulaciones") o mínimo 2 (Polycount 1635141); no medían. Con 6 lados la tendencia es la misma. `[fuente: Tuts+ Ninja; Polycount 2642421, 1635141 (snippets)]`
   - **Qué no cubre M2:** un solo tubo de radio uniforme, un solo eje de giro, pesos automáticos. No mide hombro ni muñeca ni mallas de una pieza. El umbral de sección 0.3 r de `pose_test.py` es nuestro `[derivado: M2]`.
   - La mala flexión viene a menudo de los pesos, no de la falta de bucles. Pinta o revisa pesos antes de añadir geometría. `[fuente: blenderartists 1653202 (snippet)]`
4. **Hombro y cadera: 1–2 bucles extra y prueba con el brazo elevado 90° y 180°.** Porque con 1 hueso por vértice los bucles colapsan a 180° y los vértices superiores entran en el torso; la axila es el punto crítico. `[fuente: Polycount 1975780, 1210451 (snippets)]` Un bucle de hombro inclinado desde la axila ayuda a elevar el brazo `[consenso]`. Sin medida propia: corre `pose_test.py` con `--angles 90 180` (el giro es sobre el eje X local del hueso; ajusta el roll del hueso si el brazo sube por otro eje).

## 3. Manos y cara

5. **Mano según presupuesto.** `[fuente: Tuts+ Ninja; Polycount 2058074; TurboSquid; CGTrader]` (los tres últimos son snippets)
   - Menos de 2 000 tris totales: manopla + pulgar, 150–250 tris por mano, dedos pintados en la textura.
   - Estilizada de 3–4 dedos: 230–310 (el guante de 3 dedos mide 226 polígonos y el de 4, 306; polígonos, no tris).
   - 5 dedos riggeable: ~400 tris (424 y 393 en dos modelos).
   - En móvil exagera el tamaño de la mano para que se lea. `[fuente: Android/Arm]`
6. **Cara.** Sin animación facial: ojos y boca en la textura, 0 bucles faciales. Con animación: bucles cerrados alrededor de ojos y boca y flujo nariz–boca (`blender-topology` regla 15). Mantén las zonas alrededor de los ojos lo más curvas posible. `[fuente: Polycount 1666258; blenderartists 623607 (snippets); Tuts+ Kila]`

## 4. Silueta y reparto

7. **La silueta se arregla con geometría; el normal map no la salva.** Mírala con las luces apagadas, girando el modelo, desde ≥ 3 vistas (`blender-form-blockout/silhouette.py`). `[fuente: Tuts+ Kila]`
8. **Reparto por parte: mide el tuyo con `char_budget.py` y mantén cabeza + manos ≤ ~40 % salvo que el estilo pida más.** `[consenso]` **Dato débil:** las cifras publicadas se contradicen. Vendedor: 40 % cabeza, 30 % manos/arma, 30 % cuerpo. StudyRaid (poco fiable): torso 35–45 %, brazos 15–20 %, piernas 10–15 %. Dota 2 Legion Commander (con armadura): cabeza 19 %, hombros 19 %, espalda 19 %, arma 16 %, piernas 16 %, brazos 10 %. Nosotros no medimos modelos CC0, así que el 40 % es un aviso, no un límite. Gasta densidad donde mira el jugador: cara, manos y arma; menos en espalda y suelas. `[fuente: Tripo3D (vendedor); StudyRaid; Dota 2 workshop]`

## 5. Rig

9. **≤ 4 influencias por vértice y 0 pesos en el hueso Root.** Porque Roblox lo exige y el Unity móvil usa 4 por defecto. Pon los bucles de articulación exactamente sobre el pivote del hueso (el bucle central o la pareja centrada en él). `[fuente: Roblox modeling specifications]` `[consenso]` (Unity)

Para el rig completo (esqueleto R15, pose de reposo, pesos rígidos, partir en piezas sin grietas) usa `blender-game-rigging`.

## 6. Estilo: cara, brazos y pelo

Las reglas 10–12 salen de rehacer un oso luchador R15 de v1 a v2, midiendo antes y después. La investigación casi no encontró números publicados (`research/personajes-estilizados/`). Son una sola prueba: tómalas como punto de partida, no como ley.

10. **La expresión va en geometría y en 4 piezas: visera de cejas, ojos hundidos, bloque de hocico y boca.**
    - Cejas en cuña gruesa, inclinadas hacia el centro y metidas en la frente, cuya cara inferior hace de visera sobre los ojos.
    - Ojos pequeños, facetados (blanco + iris) e inclinados.
    - Hocico como un bloque con el plano frontal plano, separado de las mejillas por un cambio de plano visible.
    - Si hay gruñido, dientes en geometría (8 superiores con colmillos en la prueba).
    - Coste: cabeza completa con casco, orejas y 4 mechones por mejilla en 1.332 tris (tope R15: 4.000).
    - Para una cara que se anima en Roblox, la cabeza dinámica pide 17 poses FACS y la boca en el segundo bucle desde la apertura `[fuente: Roblox dynamic heads]`.
    - `[derivado: prueba oso v1→v2]` `[consenso]`
11. **Brazos y piernas no son tubos: sección ovalada con aspecto ≥ 1,3, masa donde el estilo la pone y estrechamiento en las uniones.**
    - En la v1, con sección casi circular (aspecto 1,04), los brazos se leían como tubos. En la v2 el aspecto subió a 1,45: antebrazo 1,45× más grueso que el brazo (estilo "brawler"), muñeca a 0,84 del antebrazo y deltoides marcado.
    - Mide el aspecto (ancho / fondo) en el centro del segmento.
    - Los bucles de articulación de la regla 3 se mantienen; el óvalo va entre ellos.
    - `[derivado: prueba oso v1→v2]`
12. **El pelo va en pocas cuñas grandes que siguen el flujo, no en muchos picos pequeños.**
    - Cuñas de 4–5 caras que caen hacia abajo y atrás.
    - Collar de 10–14 picos en zigzag en el cuello.
    - Mechones en las zonas que rompen la silueta: mejillas, codo, antebrazo, nuca y tobillos.
    - Los mechones pequeños se leen como púas `[fuente: DevForum (débil)]`.
    - Las alpha cards y los shells no sirven en Roblox (un material opaco por pieza, ≤ 20k tris).
    - Prueba: la v2 entera, con pelo, quedó en 4.822 tris.
    - `[derivado: prueba oso v1→v2]`

Color sin ruido y estructura de valores: `blender-lowpoly-style` reglas 9 y 10.

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Brazos o piernas parecen tubos | Sección circular (aspecto ~1) | Sección ovalada ≥ 1,3, masa y estrechamiento en las uniones (11) |
| Cara sin expresión | Rasgos pintados o planos | Visera de cejas, ojos hundidos, bloque de hocico y boca en geometría (10) |
| El pelo parece púas | Muchos picos pequeños | Pocas cuñas grandes que siguen el flujo (12) |
| Codo o rodilla se pellizca por dentro al doblar | 1 o 3 bucles: la sección colapsa (0.27 r) | 2 bucles a ±0.4 r del pivote (3) |
| Codo pierde volumen (< 0.9) | Sin bucle cerca del pivote | Añade la pareja de bucles (3) |
| Vértices del hombro entran en el torso a 180° | 1 hueso por vértice, sin bucles extra | 1–2 bucles y reparte pesos con la clavícula (4) |
| Doblez feo con buena topología | Pesos mal pintados | Revisa pesos antes de añadir bucles (3) |
| Cabeza y manos se llevan > 40 % | Detalle donde no se mira | Baja segmentos de la cabeza o pinta rasgos en textura (6, 8) |
| Manos de 300+ tris con < 2 000 tris totales | Dedos modelados | Manopla + pulgar, dedos pintados (5) |
| Roblox rechaza el skin | > 4 influencias o peso en Root | Limita y normaliza; quita Root (9) |
| Silueta ilegible a distancia de juego | Geometría pequeña sin exagerar | Engorda la forma; el normal map no ayuda (7) |

## Cómo verifico (scripts)

Cada script imprime una línea `@@JSON@@{...}`; `verdict` trae líneas ERROR/WARN/INFO con el nº de regla. `S` = carpeta `scripts/`.

```bash
# Reparto de tris por grupo/parte, lados de cada miembro, bucles en cada articulación, influencias (reglas 1, 2, 3, 5, 8, 9)
blender -b f.blend -P S/char_budget.py -- --obj Body [--armature Arm] [--tier ps1|crowd|mobile|hero|modern|r15]
blender -b f.blend -P S/char_budget.py -- --armature Arm      # o --obj A B C: personaje de varias piezas (R15)
blender -b --factory-startup -P S/char_budget.py -- --demo [clean|bad|r15] [--tier crowd]
# Test de poses: gira cada hueso sobre su X local y mide volumen, sección en la articulación y auto-intersecciones (reglas 3, 4)
blender -b f.blend -P S/pose_test.py -- --obj Body --armature Arm [--bones LowerArm.L LowerLeg.R] [--angles 90 135] [--exclude-rigid]
blender -b f.blend -P S/pose_test.py -- --armature Arm      # o --obj A B C: varias piezas
blender -b --factory-startup -P S/pose_test.py -- --demo [trend|adversarial|r15]
```

- `char_budget.py` lee la malla evaluada sin el modificador Armature (pose de reposo). Un triángulo pertenece al grupo con más peso sumado en sus 3 vértices. Los lados salen de las aristas del hueso que cruzan el plano a media longitud; los bucles de articulación, de los anillos (≥ 3 vértices) dentro de ±r de la cabeza del hueso. Es una aproximación: un torso con tapas puede variar ±1 lado. Con varias mallas (`--obj A B C` o `--armature Arm`) une copias evaluadas en espacio mundo, funde los vértices de las juntas (1e-5 × diagonal) y casa los pesos por nombre de grupo. Si el hueso difiere > 30° del eje cabeza → cabeza del hijo (huesos R15 verticales) usa el eje del hijo (`axis_source: "child"` en el JSON). Los anillos se agrupan por plano ajustado (PCA), así que dos bucles inclinados en un codo doblado no se funden.
- `pose_test.py` restaura la pose de reposo al terminar. El volumen se mide sobre los componentes conectados que llevan peso del hueso y es `null` si no están cerrados; en un cuerpo de una sola pieza el volumen se diluye, fíate de la sección. `--demo` reproduce el tubo de M2 (1 frente a 2 bucles); `--demo adversarial` añade 0 y 3 bucles. Con huesos verticales (eje del hijo) el giro es perpendicular al miembro, sobre el eje X del mundo, hacia adelante y hacia atrás (el veredicto lee el sentido natural); la región solo cuenta vértices dominados por el hueso o su padre y `--exclude-rigid` ignora las piezas sin deformación. `--demo r15` es un humanoide de 15 piezas con huesos verticales y codo doblado 30° (2 bucles inclinados, sección ≥ 0,3 r a 90°).
