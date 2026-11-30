# Investigación: personajes estilizados low/mid poly (2026-11-30)

Evidencia numérica escasa. 80.lv y Blender Studio devolvieron 403 o páginas vacías. [S] = solo snippet; [W] = fuente débil.

## Hallazgos útiles
- **Roblox dynamic heads (leída):** FACS por joints, 17 poses mínimas (LeftEyeClosed, JawDrop, Pucker…), 3 landmarks de cage (ojo izquierdo, ojo derecho, boca), y la boca en el segundo loop desde la apertura. https://create.roblox.com/docs/en-us/avatar/dynamic-heads/specifications.md
- **Roblox cuerpos:** 10.742 tris (cabeza 4.000, torso 1.750, brazo y pierna 1.248 cada uno); ≤ 4 influencias; textura ≤ 2048; 15 mallas; cada parte llena ≥ 50 % de su caja; opaco 100 %. https://create.roblox.com/docs/en-us/art/characters/specifications.md
- **Loops** de ojos, boca, cejas y mandíbula para que la deformación sea predecible; masa de la cabeza en planos primero [S] https://www.qualitydigest.com/user/128804
- **Blender Studio:** blendshapes básicos y sin detalle de multires en ojos y boca [S] https://studio.blender.org/training/stylized-character-workflow/
- **Pelo:** shells [S] https://www.hhoppe.com/fur.pdf y Lengyel [S]. Mejor mechones grandes y pocos, porque los pequeños se ven como púas [W] https://devforum.roblox.com/t/feedbacksuggestions-on-creating-fur-on-low-poly-animalscreatures/2874173
- **Color:** paleta de 3–4 colores con al menos 1 neutro (Natacha Nielsen, Blizzard) [S] https://www.pressreader.com/australia/imagine-fx/20180615/283502206708541
- **Silueta:** "70 % silueta / 30 % detalle", regla de pulgar [W] https://rocketbrush.com/blog/shape-language-in-game-character-design-how-to-make-characters-readable-and-consistent. Pruebas: escala de grises, distancia y movimiento.
- **Libros:** *Creating Stylized Characters* (3DTotal, ISBN 9781909414747).

## No encontrado (lo mide el laboratorio)
Tris de cabeza en Fortnite, Overwatch o Brawl; aspecto de la sección del antebrazo; coste del pelo por técnica; detalle que sobrevive a 100–300 px; regla 70/20/10; degradado oscuro→claro.
