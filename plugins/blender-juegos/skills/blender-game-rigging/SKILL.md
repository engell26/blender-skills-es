---
name: blender-game-rigging
description: Rig y skinning de personajes de juego en Blender 5.x, sobre todo R15 de Roblox — jerarquía y nombres R15, orientación de huesos, pose de reposo (T, A, I) medida, dónde poner los pivotes, pesos para low poly (anillos rígidos frente a Automatic Weights), límite de 4 influencias, torsión sin twist bones, partir en 15 piezas sin grietas, importar en Studio y probar con poses de rango. Úsala al riggear, pintar pesos, partir un personaje en *_Geo o diagnosticar deformaciones. Incluye r15_rig.py y rig_audit.py.
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bpy/bmesh/numpy.
metadata:
  version: "0.1.0"
  sources: "references/fuentes.md"
---

# Rig y skinning para juegos (R15 primero)

**Principio:** un rig de juego deforma con LBS (Linear Blend Skinning: cada vértice es la media ponderada de las transformaciones de ≤ 4 huesos). Por eso los fallos son predecibles: pérdida de volumen al doblar, colapso al torcer y grietas entre piezas. Aquí cada uno se mide con números. Las etiquetas `[medido: lab R*]` salen de `lab/rig_lab.py` (tablas en `references/mediciones.md`); `[probado: Studio]`, de Roblox Studio por MCP con el personaje el oso de prueba. La bibliografía clásica (Allen & Murdock, *The Art of Rigging*) no se pudo leer entera; lo que viene de ella está marcado.

**Cuándo usar otra skill:**
- Cuántos bucles lleva cada articulación y el presupuesto del personaje: `blender-lowpoly-characters`.
- Exportar a Roblox (FBX, escala, ejes, `--avatar`): `blender-roblox`.
- Topología general: `blender-topology`.

## 1. Esqueleto

1. **R15: 15 huesos con nombres exactos, más Root y HumanoidRootNode.**
   - Jerarquía: `Root > HumanoidRootNode > LowerTorso > UpperTorso > Head`. Los brazos (`Left/Right` + `UpperArm > LowerArm > Hand`) cuelgan de UpperTorso; las piernas (`UpperLeg > LowerLeg > Foot`), de LowerTorso.
   - Las mallas se llaman `<Hueso>_Geo`. Root va en el suelo y no lleva pesos.
   - Fuentes: `[fuente: Roblox character-bodies specifications]` `[probado: Studio 2026-11-30]`. El oso de prueba llegó como Humanoid R15 con 15 AnimationConstraint con **el objeto armadura llamado `Root` y `HumanoidRootNode` como hueso superior sin padre** (no "HumanoidRootPart", como dice un hilo del foro). El hueso `Root` dentro de la armadura no hizo falta. `r15_rig.py` crea el hueso Root igualmente, como la doc. `rig_audit.py` acepta las dos formas.
   - Para cuerpos UGC hacen falta además attachments, cages y, en la cabeza dinámica, 17 poses FACS (`blender-roblox`, `references/avatar-ugc.md`).
2. **Orientación: en Roblox, huesos verticales (+Z) con roll 0. Funciona.**
   - El oso de prueba se riggeó así y, con la animación estándar de caminar, sus rotaciones relativas de hombro, codo, cadera y rodilla salieron idénticas a las de un R15 de Roblox en el mismo fotograma. `[probado: Studio 2026-11-30]`
   - Para Unity, Unreal o Rigify usa huesos a lo largo del miembro, con el eje de flexión de codo y rodilla consistente (roll recalculado con el mismo criterio en los dos lados). `[consenso]` `[fuente: manual de Blender, Bone Roll (snippet)]`
   - `r15_rig.py --bone-axis vertical|limb`.

## 2. Pose de reposo y pivotes

3. **La pose de reposo es donde la deformación es perfecta: elígela en el centro del rango que usan las animaciones.** En Roblox los brazos cuelgan casi siempre (idle, caminar, correr): usa **A30**. Si el juego levanta mucho los brazos, usa T. Nunca I. `[medido: lab R4]` `[derivado]`

   Medido: sección del hombro respecto al reposo, con el brazo llevado a cada ángulo absoluto (0° = horizontal).

   | Reposo | −80° (colgando) | −45° | 0° | +45° | +90° (arriba) |
   |---|---|---|---|---|---|
   | T | 0,85 | 0,95 | 1,00 | 0,95 | **0,81** |
   | **A30** | **0,93** | 0,99 | 0,97 | 0,85 | 0,66 |
   | A45 | 0,96 | 1,00 | 0,94 | 0,78 | 0,57 |
   | I | 1,00 | 0,98 | 0,86 | 0,70 | **0,21** |

   Con brazos enormes que chocarían con la cadera en A30 (como el oso de prueba), abre más el brazo, no lo cierres: a I todo empeora por encima de la horizontal. Los riggers profesionales citan A ~45° o "riggear en T y pasar a A" `[fuente: blogs (débil)]`.
4. **Pivotes en el centro de la sección de la articulación.**
   - Codo: desplazar el pivote hacia dentro del pliegue (−0,25 r) gana volumen (0,98 frente a 0,95 a 90°), pero estira la piel exterior un 36 % en vez de un 27 %. Desplazarlo hacia fuera (+0,5 r) conserva la longitud exterior (+9 %) y pierde volumen (0,89). `[medido: lab R6]`
   - Con un atlas de paleta (sin textura que se estire) usa −0,25 r. Con textura de rayas o vendas, el centro.
   - Rodilla con una leve flexión en reposo `[consenso]`. `rig_audit.py` reporta el offset en múltiplos de r.

## 3. Pesos

5. **Low poly con 2 bucles por articulación: cada bucle al 100 % de su hueso (anillos rígidos), no Automatic Weights.**
   - Con los 2 bucles a ±0,4 r (`blender-lowpoly-characters` regla 3), los anillos rígidos dan sección 0,55 a 90° y 135°. Bone Heat (el "With Automatic Weights" de Blender) da 0,47 y 0,41, con más volumen perdido (0,93 frente a 0,95). `[medido: lab R1]`
   - En mallas densas, usa un gradiente de semiancho ~1,2 r: es el más estrecho sin auto-intersección a 90°. Más estrecho conserva más volumen (0,99 frente a 0,95) pero la piel se cruza. Bone Heat (≈ 1,4 r efectivo) queda a un 3–6 % del óptimo. `[medido: lab R1]`
   - `r15_rig.py --weights rigid|gradient|auto`. `rigid` asigna por segmento de miembro y por planos en el torso: en la demo acierta el 100 % de los vértices. Con `--guess`, en lugar de pivotes dados, acierta el 88,6 %, así que revisa los pivotes. `auto` falla con cascarones separados que solo se tocan (46 %): usa Bone Heat solo en mallas continuas.
6. **≤ 4 influencias, normaliza siempre y 0 en Root.**
   - Recortar a las 4 mayores y renormalizar no cambia nada medible (0,000 % de error). Recortar a 2 desplaza hasta 0,45 % de la diagonal. `[medido: lab R3]`
   - Con 15 huesos, Bone Heat no pasó de 3 influencias, y `Limit Total 4` + `Normalize All` dejaron 0 vértices con más de 4 (el bug T68668 no se reprodujo). `[medido: lab R3]`
   - Roblox exige ≤ 4 y nada en Root `[fuente: Roblox specifications]`; Unity usa 1, 2, 4 o Auto `[fuente: Unity docs (snippet)]`.
7. **Torsión sin twist bones: no gires la mano más de ~60° sobre el eje del antebrazo.**
   - Con LBS, la sección en la muñeca vale cos²(θ/2): 0,48 a 90°, 0,15 a 135° y 0 a 180° (el "envoltorio de caramelo"). `[medido: lab R2]` (coincide con el analítico)
   - Repartir pesos a lo largo del antebrazo no lo arregla (0,49 a 90°): LBS mezcla el ángulo completo. `[medido: lab R2]`
   - R15 no tiene twist bones, así que limita la torsión en tus animaciones.
   - En motores con huesos libres: 1 twist bone con la mitad del giro deja 0,84 a 90°, y 2 (1/3 y 2/3) dejan 0,92. `[medido: lab R2]`
8. **DQS (Preserve Volume) solo fuera de Roblox.**
   - Recupera volumen (+1,5 a +4 %) y arregla la torsión (0 → 0,63 a 180°) sin abombar en estas pruebas. `[medido: lab R5]`
   - Roblox deforma con LBS: no lo uses para juzgar un rig de Roblox.

## 4. Piezas, importación y pruebas

9. **Las 15 piezas comparten el anillo de la junta con posición Y pesos idénticos.** Si no, se abren al doblar. `r15_rig.py --split` parte una malla única así, y `rig_audit.py` empareja los bordes y mide el hueco en cada pose (ERROR si > 0,1 % de la altura). `[derivado]` Las tapas interiores son opcionales y van ocultas dentro.
10. **En Studio:**
    - **Llegada:**
      - El personaje entra girado 180° en Y, sin anclar y por debajo del suelo. Gíralo, apóyalo y ancla el HumanoidRootPart si es decorado. `[probado: Studio 2026-11-30]`
      - HipHeight: altura = 0,5 × RootPart.Size.Y + HipHeight `[fuente: Humanoid API]`.
      - Los R15 que spawnean usan AnimationConstraint (AvatarJointUpgrade) `[fuente: DevForum (snippet)]`.
    - **Animaciones:** se importan en el Animation Editor (Import → From File, FBX) `[fuente: Roblox emotes/import]`.
11. **Prueba con poses de rango (ROM) antes de exportar y otra vez en Studio.**
    - Poses: brazos −80/−45/0/+45/+90°, codo 90/135°, cadera 45/90°, rodilla 90/120°, columna 20°, muñeca girada 45/90°. Es nuestra lista, resumida de las "calisthenics" `[fuente: Roblox testing, Calisthenics Tool]` `[derivado]`. `rig_audit.py` las ejecuta.
    - En Studio, pon una animación estándar al personaje y a un R15 de Roblox, congela las dos en el mismo fotograma y compara las rotaciones relativas por articulación: deben coincidir (receta en `references/studio.md`).

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Codo o rodilla se afina al doblar | Bone Heat o gradiente ancho en low poly | Anillos rígidos (5) |
| La piel del codo se cruza | Gradiente demasiado estrecho en malla densa | Semiancho ~1,2 r (5) |
| Antebrazo aplastado al girar la mano | LBS sin twist bones | Torsión ≤ 60° o twist bones fuera de Roblox (7) |
| Hombro hundido con el brazo pegado | Reposo T | A30 (3) |
| Hombro colapsado al levantar el brazo | Reposo I | A30 o T (3) |
| Grietas entre piezas al animar | Anillos de junta distintos | `--split` con anillos compartidos (9) |
| Roblox rechaza el skin | > 4 influencias o peso en Root | Top-4 + normalizar + quitar Root (6) |
| El personaje entra tumbado, girado o enterrado | Llegada normal del importador | Gira, apoya y ancla (10) |

## Cómo verifico (scripts)

Cada script imprime una línea `@@JSON@@{...}`; `verdict` trae líneas ERROR/WARN/INFO con el nº de regla. `S` = carpeta `scripts/`.

```bash
# Crear el esqueleto R15, pesar y partir en 15 *_Geo (reglas 1-6, 9)
blender -b f.blend -P S/r15_rig.py -- --mesh Cuerpo (--joints-json j.json | --from-empties | --guess) \
    [--bone-axis vertical|limb] [--weights rigid|gradient|auto] [--blend-width 0] [--split] [--apply]
blender -b --factory-startup -P S/r15_rig.py -- --demo
# Auditar un rig: nombres, jerarquía, influencias, reposo, pivotes, juntas y poses de rango (reglas 1-11)
blender -b f.blend -P S/rig_audit.py -- --armature Armature [--meshes A_Geo B_Geo ...] [--no-rom]
blender -b --factory-startup -P S/rig_audit.py -- --demo [clean|bad]
```
