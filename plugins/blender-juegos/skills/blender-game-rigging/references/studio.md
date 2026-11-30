# Probar un rig R15 en Studio por MCP (receta usada con el oso de prueba)

1. Sube el FBX (Open Cloud `POST /assets/v1/assets`, `assetType: Model`) desde una carpeta aprobada. En Vinegar o Wine, la ruta aprobada es la de Wine: `C:/users/<u>/Documents/...`. Inserta con `insert_asset`.
2. Inspecciona: `Humanoid.RigType` (R15), número de `AnimationConstraint`/`Motor6D`, `MeshPart` con `SurfaceAppearance.ColorMap` y tamaño mundial.
3. Comprueba el frente: el punto más lejano de la cabeza (hocico o nariz) a lo largo de `HumanoidRootPart.CFrame.LookVector` debe ser positivo, y `RightUpperArm` debe quedar a lo largo de `RightVector`.
4. Comparación de animación (en Play, datamodel Server):
```lua
local Players = game:GetService("Players")
local dummy = Players:CreateHumanoidModelFromDescription(Instance.new("HumanoidDescription"), Enum.HumanoidRigType.R15)
dummy.Parent = workspace; dummy.HumanoidRootPart.Anchored = true
local a = Instance.new("Animation"); a.AnimationId = "rbxassetid://507777826" -- caminar R15
local function track(m) local an = m.Humanoid:FindFirstChildOfClass("Animator") or Instance.new("Animator", m.Humanoid)
  local t = an:LoadAnimation(a); t:Play(0); return t end
local t1, t2 = track(dummy), track(workspace.Personaje)
task.wait(0.2); t1:AdjustSpeed(0); t2:AdjustSpeed(0); t1.TimePosition = 0.17; t2.TimePosition = 0.17; task.wait(0.1)
-- compara m[a].CFrame:ToObjectSpace(m[b].CFrame):ToOrientation() para UpperTorso->RightUpperArm, RightUpperArm->RightLowerArm, LowerTorso->LeftUpperLeg, LeftUpperLeg->LeftLowerLeg
```
   El oso de prueba (huesos verticales, A suave) dio exactamente las mismas rotaciones relativas que el dummy.
5. Al terminar, detén el Play: lo creado en Play no queda en el place.
