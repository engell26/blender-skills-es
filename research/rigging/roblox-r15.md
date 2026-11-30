# Investigación: rig R15 para Roblox (2026-11-30)

GAP = no encontrado. [S] = snippet; [W] = fuente débil.

1. **Esqueleto:** Root > HumanoidRootNode > LowerTorso > UpperTorso > (Head, brazos); las piernas salen de LowerTorso. Root y LowerTorso en 0,0,0. 15 `*_Geo` mirando a +Z (ejes de la plantilla), Y arriba, transforms congelados y pivotes en 0,0,0. Attachments: Root_Att, Hat_Att, Hair_Att, FaceCenter_Att, LeftShoulder_Att, RightGrip_Att… con tablas de bounding box en studs. https://create.roblox.com/docs/avatar/character-bodies/specifications. GAP: pivotes de codo y rodilla, y roll.
2. **Skinning (obligatorio):** ≤ 4 influencias, nada en Root, simetría si es posible. GAP: normalización y costuras entre piezas.
3. **3D Importer:** Rig Type R15/Custom/No Rig (se detecta por el skinning); Rig Scale Default/Rthro/Rthro Narrow; "Keep Zero Influence Bones" apagado por defecto. https://create.roblox.com/docs/art/modeling/3d-importer
4. **Joints:** con AvatarJointUpgrade, los R15 que spawnean llevan AnimationConstraint en vez de Motor6D; los NPC ya colocados en la escena no; la Fase 2 (H2 2026) lo activa por defecto [S] https://devforum.roblox.com/t/avatar-joint-upgrade-for-physically-simulated-character-movement-is-now-live/4298561. `Humanoid:BuildRigFromAttachments` empareja los `*RigAttachment` [W].
   - Medido el 2026-11-30: El oso de prueba, subido por Open Cloud, llegó con 15 AnimationConstraint.
5. **HipHeight:** altura = 0,5 × RootPart.Size.Y + HipHeight. https://create.roblox.com/docs/reference/engine/classes/Humanoid.md. GAP: BodyScale y proporciones no humanas.
6. **Cara dinámica (UGC):** 17 poses FACS, outer cage y 3 landmarks [S] https://create.roblox.com/docs/art/characters/head-specifications
7. **Animación:** Animation Editor → Import → From File (FBX); los emotes son CurveAnimation; los 60 fps son práctica de la comunidad [W]. https://create.roblox.com/docs/avatar/emotes/import
8. **Herramientas oficiales:**
   - Calisthenics Tool https://create.roblox.com/docs/art/modeling/calisthenics-tool
   - Blender Validation Tool (Blender 3.5.1+) https://create.roblox.com/docs/art/avatar/validation-tool
   - Checklist de test (frame 0 neutro, atributo RootFaceJoint) https://create.roblox.com/docs/avatar/character-bodies/test-blender
   - Plantilla Rig_and_Attachments_Template.blend https://create.roblox.com/docs/art/modeling/rig-a-humanoid-model
9. **Errores:** un foro dice que HumanoidRootNode debe llamarse HumanoidRootPart; contradice la doc [W]. El oso de prueba usó HumanoidRootNode y funcionó (Studio creó la Part HumanoidRootPart).
10. **Medible en Studio:** hijos del Humanoid, tipo de joint, HipHeight frente a RootPart.Size.Y, influencias en el MeshPart importado.
