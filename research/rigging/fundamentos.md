# Investigación: fundamentos de rigging y skinning (2026-11-30)

No se pudo abrir ningún libro clásico ni charla GDC: no hay capítulos citados. [S] = solo snippet; [W] = fuente débil.

## Hechos con fuente
- **Roll:** rotación alrededor del eje Y del hueso. Recalculate Roll tiene modos local, tangente y global [S] https://docs.blender.org/manual/en/dev/animation/armatures/bones/editing/bone_roll.html
- **Codo y rodilla:** giran solo en su eje de flexión [S] Pluralsight "Rigging Guideline for the Artist". La rodilla se deja un poco flexionada en reposo [W] Autodesk.
- **A-pose:** ~45° desde neutro frente a ~90° desde T; afecta a hombro y axila [W] https://blog.neural4d.com/comparisons/a-pose-vs-t-pose/. Hay quien riggea en T y pasa a A antes del skinning [W]. Sin un rango 30–45° respaldado.
- **Twist bones:** 1–2 por segmento; giro de 0,5× desde la mano [W] (Polycount, curso Autodesk). Sin medición del candy wrapper.
- **Pesos en Blender:**
  - Normalize All deja la suma en 1 (los grupos bloqueados no cambian); Clean quita los pesos bajo Limit [S] https://docs.blender.org/manual/en/4.3/sculpt_paint/weight_paint/editing.html
  - Bug: Limit Total 4 puede dejar 5 grupos [S] https://developer.blender.org/T68668
- **Límites por motor:**
  - Roblox: ≤ 4 influencias y 0 en Root [S] https://create.roblox.com/docs/art/modeling/specifications
  - Unity: 1, 2, 4 o Auto [S] https://docs.unity3d.com/ScriptReference/SkinnedMeshRenderer-quality.html
  - Unreal: 4 u 8 por plataforma; Interchange glTF trunca a 4 [S] https://dev.epicgames.com/documentation/en-us/unreal-engine/skeletal-mesh-rendering-paths-in-unreal-engine
- **Papers:**
  - DQS (Kavan 2007) arregla el candy wrapper pero abomba al doblar [S] https://users.cs.utah.edu/~ladislav/kavan07skinning/kavan07skinning.html
  - Bone Heat, el "Automatic Weights" de Blender (Baran & Popović 2007) [S] https://people.csail.mit.edu/ibaran/papers/2007-SIGGRAPH-Pinocchio.pdf
  - BBW (Jacobson 2011) [S] https://homes.cs.washington.edu/~jovan/papers/jacobson-2011-bbw.pdf
- **Pruebas de deformación:**
  - Roblox: poses de test y revisión visual, sin ángulos [S] https://create.roblox.com/docs/art/characters/testing
  - Poses propuestas: brazos a 45° y 90°, giro de antebrazo, rodilla profunda y torsión de columna [W]
- **Retargeting:** Unreal conserva proporciones [S]. Con mocap estilizado no se escala la cadera [W].
- *Digital Creature Rigging* cap. 5 trata la colocación de huesos (solo el índice de O'Reilly).

## Para el laboratorio
Gradiente de pesos de 1, 2 o 3 bucles frente al volumen; twist 0/1/2 frente al candy wrapper; LBS frente a DQS; 8→4 influencias; T frente a A30/A45 en el hombro; Limit Total frente a Clean; normalizar o no.
