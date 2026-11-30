# Fuentes: blender-game-rigging

Etiquetas:
- `[medido: lab R*]`: `lab/rig_lab.py` (tablas en `mediciones.md`).
- `[probado: Studio]`: Roblox Studio por MCP con el oso de prueba.
- `[derivado]`: conclusión nuestra a partir de lo medido.
- `[consenso]`: práctica común sin medición publicada.

Investigación completa: `research/rigging/roblox-r15.md` y `research/rigging/fundamentos.md`.

| Etiqueta | URL | Nota |
|---|---|---|
| Roblox character-bodies specifications | https://create.roblox.com/docs/avatar/character-bodies/specifications | Jerarquía R15, 15 `*_Geo`, ≤ 4 influencias, nada en Root |
| Roblox specifications | https://create.roblox.com/docs/art/modeling/specifications | ≤ 4 influencias y Root sin pesos |
| Roblox 3D Importer | https://create.roblox.com/docs/art/modeling/3d-importer | Rig Type R15/Custom/No Rig; Rig Scale |
| Roblox testing / Calisthenics Tool | https://create.roblox.com/docs/art/characters/testing · https://create.roblox.com/docs/art/modeling/calisthenics-tool | Poses de prueba (sin ángulos publicados) |
| Roblox Validation Tool | https://create.roblox.com/docs/art/avatar/validation-tool | Plugin de Blender |
| Plantilla de rig | https://create.roblox.com/docs/art/modeling/rig-a-humanoid-model | Rig_and_Attachments_Template.blend |
| Humanoid API | https://create.roblox.com/docs/reference/engine/classes/Humanoid.md | Fórmula de HipHeight |
| AvatarJointUpgrade | https://devforum.roblox.com/t/avatar-joint-upgrade-for-physically-simulated-character-movement-is-now-live/4298561 | Snippet. AnimationConstraint en los R15 que spawnean |
| Importar animación | https://create.roblox.com/docs/avatar/emotes/import | Animation Editor → Import FBX |
| Blender Bone Roll | https://docs.blender.org/manual/en/dev/animation/armatures/bones/editing/bone_roll.html | Snippet |
| Blender Weight Paint editing | https://docs.blender.org/manual/en/4.3/sculpt_paint/weight_paint/editing.html | Snippet. Normalize All, Clean, Limit Total |
| Bug Limit Total | https://developer.blender.org/T68668 | No reproducido en 5.3 (lab R3) |
| Unity skin weights | https://docs.unity3d.com/ScriptReference/SkinnedMeshRenderer-quality.html | Snippet |
| DQS, Kavan 2007 | https://users.cs.utah.edu/~ladislav/kavan07skinning/kavan07skinning.html | Snippet |
| Bone Heat, Baran & Popović 2007 | https://people.csail.mit.edu/ibaran/papers/2007-SIGGRAPH-Pinocchio.pdf | Snippet. Es el "Automatic Weights" de Blender |
| A-pose vs T-pose | https://blog.neural4d.com/comparisons/a-pose-vs-t-pose/ | Débil (blog de vendedor) |
| *Digital Creature Rigging* (Allen & Murdock), cap. 5 | https://www.oreilly.com/library/view/digital-creature-rigging/9780240823799/chapter05.xhtml | Solo índice |
