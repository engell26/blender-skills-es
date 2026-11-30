# Avatares R15, accesorios y UGC

Léela al preparar un cuerpo, ropa o un accesorio. `roblox_check.py --avatar` mide el presupuesto por nombre; `--ugc` aplica los límites de accesorio. Todo `[fuente: character-bodies]` salvo indicación.

## Cuerpo R15

- 15 mallas `*_Geo`: UpperTorso, LowerTorso, Left/Right UpperArm, LowerArm, Hand, UpperLeg, LowerLeg, Foot, y Head.
- Jerarquía `Root > HumanoidRootNode > LowerTorso > UpperTorso > Head` con brazos y piernas. LowerTorso y Root en 0,0,0. Pose I, A o T.
- Mira a +Z y está de pie en +Y. Congela transforms y pivotes en 0,0,0; bones con escala 1 y rotación 0.
- Advanced R15: hasta 37 bones opcionales (dedos, clavículas, spine, chest, toes). 19 attachments `_Att` (FaceCenter, Hat, Hair, Neck, Root…), `Root_Att` en 0,0,0.
- Alturas: classic ~4,75; Rthro Normal ~5,75–6,5; Rthro Slender ~5,25–6,25 studs `[fuente: rigid-accessories]`.

| Pieza | Máximo de triángulos |
|---|---|
| DynamicHead | 4.000 |
| Torso | 1.750 |
| Cada brazo | 1.248 |
| Cada pierna | 1.248 |
| **Total** | **10.742** |

Caja total mínima 1×4×0,5 y máxima 8×10×4 studs; cada parte ocupa al menos el 50% de su caja. Truco de conteo: quads × 2 = triángulos.

## Skinning

≤ 4 influencias por vértice, sin pesos en Root, simetría cuando se pueda `[fuente: modeling-specs]`. Máximo de bones por malla: no documentado (los personajes custom están "limitados solo por rendimiento") `[fuente: onboarding-artists]`. Animación facial por joints (FACS): no hay blend shapes ni simulación de tela. Export de avatar: Include > Custom Properties ON, Add Leaf Bones OFF, NLA Strips OFF, All Actions OFF, Force Start/End Keying OFF, Simplify 0.0; timeline FACS de 0 a 330 `[fuente: character-bodies-export]`. Una animación por FBX `[fuente: modeling-specs]`. Una malla skinned que se mueve en un Model sin Humanoid reconstruye los FastClusters: añade un Humanoid `[fuente: improve]`.

## Accesorios rígidos

Una malla, ≤ 4.000 triángulos, watertight. Textura de Marketplace hasta 2048². **Contradicción:** la página de texturas dice que 256×256 es el máximo para los mapas no-albedo de los rígidos; usa 256 en esos mapas. Cajas máximas (studs): Normal sombrero 1,87×2,5×1,87; Classic sombrero 3×4×3; Normal espalda 9,86×8,59×4,87. Material Plastic, Transparency 0, VertexColor 1,1,1. El attachment lo crea el Accessory Fitting Tool, no el DCC. `[fuente: rigid-accessories]` `[fuente: texture-specs]`

## Accesorios en capas (layered clothing)

Una malla, ≤ 4.000 triángulos; ropa en una caja de hasta 8×8×8; cejas y pestañas 1,5×0,5×0,5; textura hasta 2048²; skin a R15 con ≤ 4 influencias. Cages `<Malla>_InnerCage` y `<Malla>_OuterCage` desde la plantilla: no borres vértices ni toques UV; solo se edita el outer cage. Studio convierte por sufijo `_OuterCage` → WrapTarget, `_InnerCage` + `_OuterCage` → WrapLayer, `_Att` → Attachment. `[fuente: layered-accessories]` `[fuente: meshes-doc]`

## Validación UGC

Revisa presupuesto de triángulos, caja, área de superficie, que esté centrado en el origen y no sea demasiado fino, watertight, **sin n-gons, sin vertex colors y sin triángulos de área cero**, triángulos coplanares que se intersectan y resolución de textura. Errores típicos: "Mesh data is not centered", posición fuera de ±10.000 studs, UV de cage que no coinciden con la plantilla. `[fuente: validation-system]`

## Avatar Setup

Tras importar con Upload to Roblox OFF, Avatar Setup añade rig R15, skinning, FACS, cages, partición en 15 partes y attachments. `[fuente: avatar-setup]`
