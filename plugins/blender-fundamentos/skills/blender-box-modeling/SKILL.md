---
name: blender-box-modeling
description: Reglas universales y concretas de box modeling / subdivision modeling en Blender 5.x para subir el nivel de cualquier modelo orgánico hecho desde primitivas — personajes, cabezas y caras, criaturas y animales, manos, ropa simple, props orgánicos. Cubre cómo pensar la jaula low-poly vs. el resultado subdividido, dónde y cuántos bucles poner (forma, articulación, soporte), densidad y polos, simetría con Mirror sin costuras, rasgos como islas vs. integrados, y un ciclo de verificación por vistas; incluye scripts bmesh headless. Úsala siempre que vayas a modelar algo orgánico con Mirror/Subsurf, bloquear una figura o una cara, agregar rasgos o detalles, o diagnosticar un modelo que se ve blando, plano, deforme, con pellizcos o con costura central. Complementa blender-core (ejecución) y blender-asset-qa (revisión final).
license: MIT
compatibility: Blender 5.2+ (probado en 5.3). Scripts headless con bmesh, sin 3D View.
metadata:
  version: "0.2.0"
  sources: "references/source-coronel-personaje-3d.md"
---

# Box modeling: reglas para modelar mejor

**Principio:** modelas una **jaula** low-poly y el Subdivision Surface la convierte en la superficie final. Cada decisión se toma pensando en cómo se verá la jaula **después** de subdividir. Lo que sigue aplica a cualquier forma orgánica. Los ejemplos concretos están en `references/`.

## 1. Forma antes que detalle

1. **Lo primero es la silueta.** Si el modelo no se reconoce en negro sólido desde frente, perfil y 3/4, ningún detalle lo arregla. Revísala en esas 3 vistas **después de cada bloque de trabajo**, no al final.
2. **Trabaja en tres niveles y en orden:** volúmenes primarios (masas grandes: torso, cráneo, cuerpo del animal), secundarios (extremidades, nariz, orejas, mandíbula) y terciarios (puños, párpados, arrugas, costuras). No bajes de nivel hasta que el anterior funcione en las 3 vistas.
3. **Mide en unidades del propio modelo**, no a ojo. Personajes: alturas de cabeza (realista ~7.5, heroico ~8, cartoon 3–5, chibi 2–3). Animales y props: elige una medida base (largo del cráneo, diámetro del tronco) y expresa todo en ella. Escribe las proporciones antes de modelar.
4. **El perfil delata la forma plana.** Las caras y los cuerpos hechos solo de frente salen planos. Cada volumen tiene que tener profundidad propia: la mandíbula va delante del cuello, la nariz es lo que más sobresale, el pecho y la espalda no son paralelos.
5. **Exagera en estilizado.** Si una forma "se ve bien" en la jaula, tras el Subsurf quedará tímida. Empuja las diferencias de tamaño (cabeza contra cuerpo, manos, nariz) más de lo que parece necesario.
5b. **Mira en Flat, termina en Smooth.** Mientras bloqueas, usa **sombreado plano (Flat)** y el Subsurf en 0–1, para ver las facetas y la topología. El *Shade Smooth* va **al final**. Ojo: Flat es una forma de **ver**, no de dejar la geometría plana (regla 5d).
5d. **En lo orgánico no hay superficies planas: cada sección es convexa.** Esta es la regla que más separa un modelo amateur de uno bueno.
    - ***Smooth Vertices* y el Subsurf no crean volumen, solo promedian.** Una cuadrícula plana promediada sigue plana; solo se redondean las esquinas. El resultado es una **caja con bordes redondos** (panza plana, muslos y brazos como tablas).
    - **La jaula de un volumen redondo es un octágono, no un cuadrado.** Torso, panza, pecho, cabeza, muslos, pantorrillas, brazos y hocico llevan secciones de **8 vértices**: **esquinas hacia adentro y centros de cara hacia afuera**, **repartidos parejos** (vértices amontonados funcionan como bucle de soporte y crean pliegues). Como el Subsurf encoge, pon la jaula **fuera** del contorno que quieres, según la proporción del segmento:
      - **Largo** (largo > 1.5× el diámetro: muslo, brazo): ~6 %.
      - **Medio:** ~12 %.
      - **Corto o aro** (largo < 0.5× el diámetro: puño, caña de bota, dobladillo, bulbo de manga): **20–25 %**. Los segmentos cortos encogen mucho más.
    - **Cuánto redondear** (sección como superelipse |x/a|ⁿ + |y/b|ⁿ = 1): n ≈ 2 da un óvalo (panza, cabeza, muslos cartoon); n ≈ 2.5–3 da algo redondo pero sólido (torso, brazos); n ≥ 4 ya es una caja (solo objetos duros).
    - **Abultar con caída, no mover un vértice.** La panza, el pecho, las nalgas, las pantorrillas y las mejillas se hacen empujando el **centro de la zona** hacia afuera, con caída suave hacia los bordes (*Proportional Editing* `O`, o *To Sphere* `Shift+Alt+S` con factor 0.3–0.6). Desplazamiento típico: 10–25 % del medio ancho de la zona.
    - **Gesto en el perfil:** a lo largo del volumen también hay curvas. La panza sale, la espalda baja entra y la nalga sale; el muslo engorda arriba y se afina en la rodilla; el brazo engorda en el bíceps. Un perfil de líneas rectas paralelas se lee como un tubo.
    - **Prueba:** de perfil y de frente, en Flat, **ninguna fila de caras del torso o de los miembros debe verse alineada en línea recta**. Si una se ve recta, ahí falta empujar el centro.
    - **Nunca hundas donde la referencia sale.** Las transiciones entre volúmenes (pecho → abdomen, abdomen → panza, hombro → brazo, nalga → muslo) se leen **convexas y continuas** salvo donde la referencia muestra una concavidad real (espalda baja, cuello, cintura de un cuerpo esbelto). Un hundimiento de 2–3 % de la altura en el frente del abdomen ya se nota como un "pellizco". Se produce al escalar o mover un anillo intermedio sin sus vecinos, o al suavizar una zona con poca geometría. **Compara los bordes por separado, con signo** (frente y espalda en el perfil; izquierda y derecha de frente): el ancho total puede coincidir aunque el frente esté hundido y la espalda salida. Toda fila donde el borde del modelo queda **adentro** de la referencia en una zona que debe ser convexa se corrige empujando ese anillo y sus vecinos con caída.
    - **Los planos sí importan, pero como transiciones:** un cambio marcado de dirección (pecho–costado, canto del pie, mandíbula) se sostiene con un bucle cercano. No es lo mismo que dejar caras planas.
5c. **Lo que no se lee en la silueta no existe.** Un detalle menor a ~3 % de la altura total (dedos, pulgar, cejas finas) desaparece a la distancia de la vista completa. O lo exageras, o lo validas en un acercamiento aparte. Las puntas de las extremidades tienen que leerse como lo que son (mano, pie, pezuña) desde el frente y el perfil, no como un tapón.

## 2. La jaula y el Subsurf

6. **El Subsurf encoge y redondea.** La jaula debe ser más grande y más cuadrada que la forma final. Un cubo solo, con Subsurf, se convierte en una bola.
7. **Hay tres razones para poner un bucle, y solo tres.** Cada corte tiene que justificarse con una:
   - **Forma:** la superficie cambia de dirección ahí (una curva, un cambio de sección, el borde de un volumen).
   - **Deformación:** se va a doblar. En cada articulación van **3 bucles**: uno en el eje y uno a cada lado. Aplica a codo, rodilla, muñeca, tobillo, dedos, cuello, cintura y mandíbula.
   - **Soporte:** quieres que algo se vea plano o con canto. Pon un bucle **paralelo y cerca** del borde. A más cerca, más filo: 5–10 % del largo del segmento da un canto marcado y 20–30 % un redondeo suave. Así se aplanan puntas de extremidades, suelas, la base de un objeto y el borde de un párpado.
8. **Menos es más.** Usa la menor cantidad de geometría que sostenga la forma. Cada bucle extra es más difícil de mover limpio y produce ondulaciones. Sube la densidad solo donde hay curvatura o deformación; en zonas planas y anchas, quads grandes.
9. **La densidad debe ser pareja dentro de cada zona.** Los quads cuadrados (proporción cercana a 1:1) subdividen bien; los muy alargados o muy chicos junto a grandes producen pellizcos y ondas.
10. **Solo quads.** Un triángulo o un n-gon sobre una zona curva o que deforma crea un pellizco visible. Si aparecen, resuélvelos con un corte o moviéndolos a una zona plana y oculta.
11. **Polos** (vértices con 3 o 5 aristas). Son inevitables al sacar extremidades o rasgos. Ubícalos en zonas **planas y que no deforman** (pecho, espalda, costado del cráneo), nunca sobre una articulación ni en el punto de brillo de una curva.
12. **El flujo de aristas sigue la forma.** Los bucles deben rodear lo que se dobla o se abre (ojos, boca, articulaciones) y correr a lo largo de los volúmenes (brazo, cuello). Si un bucle cruza en diagonal un volumen sin motivo, la forma se lee mal.
13. **Resolución local antes que global.** Si un corte atraviesa todo el modelo para resolver un problema local, mejor córtalo solo en esa región, o usa inset o extrusión. Los cortes globales llenan de bucles inútiles las zonas que ya estaban bien.
14. **Nivel de Subsurf:** 1 en el viewport y en juegos, 2 en render. Cada nivel multiplica las caras ×4. *Shade Smooth* da casi la misma suavidad visual sin costo; no subas niveles para "suavizar".

## 3. Construir: extruir, cortar, suavizar

15. **Antes de extruir, prepara una cara del tamaño de la sección que quieres.** Un brazo sale de una cara del tamaño del hombro y una oreja de una cara del tamaño de su base. Si la cara no existe, créala primero con cortes.
16. **Separa antes de extruir.** Dos piernas, dos dedos o dos cuernos necesitan dos caras distintas. Si extruyes una sola cara, sale un solo miembro.
17. **Extruye en segmentos, no en un tramo.** Cada miembro necesita un segmento por articulación más uno, para tener bucles donde doblar y donde cambiar el grosor. Escala la tapa para afinar la punta.
18. **Sección transversal:** usa **8 lados** en todo volumen que deba verse redondo, sea cartoon o no: torso, cabeza, muslos, brazos, cuello grueso, hocico (regla 5d). Con 4 lados y Subsurf sale un cuadrado con esquinas redondas. Deja 4 lados solo para piezas delgadas o lejanas (dedos, antenas, correas) y haz la transición de 4 a 8 en una zona que no se vea.
19. **Suaviza por zonas y con geometría suficiente.** *Smooth Vertices* sobre un bloque sin bucles intermedios lo deforma. Agrega 1–2 cortes por eje antes de suavizar. Usa factor ~0.5 y repite, en lugar de un valor alto de una vez.
20. **Inset para cavidades y salientes** (cuencas de los ojos, orejas, boca, ombligo, bocas de tubos): inset y luego extruir hacia adentro o hacia afuera. Así el rasgo queda rodeado de un bucle que lo contiene y no deforma el resto.

## 4. Simetría sin costuras

21. **Modela una mitad.** Mirror en X con **Clipping + Merge**, construido desde el origen del objeto. Trabaja solo en +X.
22. **Ni vértices en −X ni caras sobre x=0.** Un vértice cruzado se duplica del lado equivocado. Las caras sobre el plano central producen una línea o sombra en la mitad al hacer Shade Smooth. El interior queda **hueco**.
23. **Activa Clipping antes de suavizar o de mover cerca del centro.** Sin Clipping, el suavizado abre la costura.
24. **La asimetría va al final**, cuando ya aplicaste el Mirror: pelo, cicatrices, expresión, pose.

## 5. Rasgos: ¿isla o integrado?

25. **Isla** (un cubo nuevo dentro del mismo objeto, que hereda Mirror y Subsurf y solo se apoya o se intersecta con la base). Úsala cuando el rasgo es rígido y estilizado: nariz, cejas, bigote, orejas, cuernos, botones, uñas, hombreras. Es rápida, deja la topología base limpia y cada rasgo se ajusta por separado.
26. **Integrado** (sacado de la malla base con inset o extrusión). Úsalo cuando el rasgo **deforma o se abre** (boca que habla, párpados que parpadean, articulaciones) o cuando necesitas una sola superficie continua (export a ciertos motores, impresión 3D).
27. **Islas centradas** (cruzan x=0): córtalas a la mitad y borra la mitad −X. **Islas laterales:** nunca cerca de x=0, porque se fusionan con su espejo.
28. **Cada rasgo nuevo se valida en 3 vistas.** Un rasgo que se ve bien de frente puede estar flotando o hundido de perfil.

### Carácter: que la cara no parezca un kit de calcomanías (28a–28e)

28a. **Primero la masa de la cara, después los rasgos.** El carácter está en la **forma de la cabeza**: pera (cráneo chico, mandíbula y papada grandes), bloque, huevo invertido (cráneo grande), frijol. Esa masa se bloquea y se valida de frente y de perfil **antes** de agregar un solo rasgo. Mide en la referencia el ancho del cráneo contra el de la mandíbula y cuánto cae la papada sobre el cuello o el pecho. Unos rasgos perfectos sobre la masa equivocada no se parecen.
28b. **Los rasgos se meten y se superponen; no son calcomanías.**
   - Cada isla penetra **30–50 % de su grosor** en la cabeza: lo que se ve es lo que sobresale, no la pieza entera apoyada encima.
   - Los rasgos vecinos **se tocan o se montan**: la nariz nace del entrecejo y queda bajo la ceja, el bigote nace **bajo** la nariz (su raíz queda tapada por la punta de la nariz), la ceja tapa parte del párpado y el párpado tapa parte del ojo.
   - **Prueba:** si puedes recortar mentalmente cada rasgo como una calcomanía con contorno limpio alrededor, están flotando. Debe haber zonas donde no se sabe dónde termina uno y empieza el otro.
28c. **Grueso en la raíz y fino en la punta.** Ningún rasgo orgánico tiene grosor uniforme: nariz, bigote, cejas, orejas, dedos y cuernos son gruesos donde nacen y se afinan hacia el extremo. Escala las tapas finales a **0.4–0.7** y usa 3–4 segmentos para que la transición sea gradual. Un rasgo de grosor parejo se lee como tubo de plástico.
28d. **La expresión sale de los ángulos.** Escribe en el plan la expresión buscada (gruñón, alegre, cansado, sorprendido) y su receta de ángulos:
   - **Cejas:** extremo interior abajo = enojo o gruñón; interior arriba = tristeza o preocupación; las dos altas y arqueadas = sorpresa.
   - **Párpados superiores:** bajos y pesados = cansancio, desconfianza o vejez; abiertos = alerta.
   - **Comisuras y bigote:** caen hacia afuera y abajo = gruñón o triste; suben = alegre.
   - Una cara con todos los rasgos horizontales y simétricos no expresa nada. Valida la expresión en el acercamiento de 3/4: es la vista donde más se lee.
28e. **Cejas cartoon = masas pesadas, no rectángulos.** Una ceja de personaje es un volumen que **sale de la frente y tapa** parte del ojo o del párpado, con la raíz fundida en la frente. **Si parecen lentes o un antifaz** (dos rectángulos redondeados con contorno limpio y frente plana alrededor), están mal: hay que meterlas en la frente (28b), afinarlas hacia afuera (28c) y darles ángulo (28d).

## 6. Cómo trabajo yo (agente) con estas reglas

29. **Plan antes de tocar Blender.** Escribe proporciones, la lista de volúmenes por nivel, dónde irán los bucles de articulación y qué rasgos serán isla o integrados.
30. **Pasos cortos y verificables.** Haz un bloque (por ejemplo, extremidades), renderiza 3 vistas (`render_views.py`), **mira las imágenes** y corrige antes de seguir. No encadenes muchas operaciones sin mirar.
31. **Mide, no supongas.** Después de cada bloque reporta `stats` (conteo base y subdividido), `seam_report` y las caras que no son quads. Compara las dimensiones contra las proporciones del plan.
32. **Diagnostica con la tabla de abajo antes de improvisar.**
33. **Si replicas una referencia (imagen, video, concept), la referencia manda, no "que se vea bien".** Antes de modelar, saca de ella vistas de frente y perfil y **mide en píxeles** las proporciones clave (alto total en cabezas, ancho de hombros, cadera, largo de brazo y pierna, tamaño de manos y pies, ancho y alto de cabeza). Escríbelas en el plan en unidades del modelo. Después de cada bloque, arma una imagen **lado a lado con la referencia en la misma vista** y corrige hasta que la silueta coincida. Una diferencia de silueta visible lado a lado es un error, aunque las métricas de malla estén limpias.
    - **Compara la misma etapa:** el mismo sombreado (Flat contra Smooth), el mismo nivel de Subsurf y la misma pose que la referencia. Comparar un bloqueo facetado contra un modelo suavizado engaña en ambos sentidos.
    - **Mide la malla evaluada, no la jaula.** El Subsurf encoge (regla 6). Las proporciones se comparan con `obj.evaluated_get(depsgraph).dimensions` y en el render, y la jaula se sobredimensiona hasta que el resultado coincida.
    - **Un porcentaje global alto no basta.** El IoU global puede pasar con una zona muy mal (una cabeza 28 % más angosta pasó con IoU 0.85). Cada zona de `worst_rows` con más de **15 %** de diferencia se corrige o se justifica por escrito.
    - **Referencias limpias:** prefiere frames **ortográficos** (*Front/Right Orthographic*), porque los de perspectiva inflan lo cercano. Recorta o tapa los overlays (cámara, carteles, grid, gizmos, caja de selección). Verifica que el frame muestre el cuerpo completo antes de medir.
34. **Selecciona por partes, no por coordenadas fijas.** Las cajas `bbox` con números absolutos se rompen en cuanto cambian las proporciones. Calcula las bbox a partir de las medidas del plan (todo en función de H) y guarda los índices de caras que devuelve `extrude` para encadenar operaciones sobre "la mano" o "la cabeza", no sobre "lo que haya en x 0.5–0.7".

## Síntoma → causa → arreglo

| Síntoma | Causa | Arreglo |
|---|---|---|
| Se ve "blando" o como un globo | Faltan bucles de soporte y forma; la jaula es muy chica o muy redonda | Bucles de soporte en los bordes; jaula más cuadrada y más grande (reglas 6–7) |
| Se ve plano de perfil | Se modeló solo de frente | Volúmenes con profundidad propia (regla 4) |
| Pellizco o hundimiento puntual | Triángulo, n-gon o polo en una zona curva | Muévelo a una zona plana o resuélvelo con un corte (10–11) |
| Ondas en la superficie | Densidad desigual, quads alargados | Iguala el espaciado de los bucles (9) |
| Línea o sombra en la mitad | Caras en x=0 o vértices duplicados en el espejo | `seam_check.py --fix` (22) |
| Se abre el centro al suavizar | Clipping apagado | Clipping y repetir (23) |
| Membrana entre miembro y cuerpo (axila, entrepierna) | Falta un bucle en la unión | Corte pegado a la unión y mover los vértices de la unión (7) |
| Puntas en pico, bases redondas | La tapa no tiene soporte | Bucle cerca del extremo (7, soporte) |
| La articulación colapsa al doblar | Menos de 3 bucles | 3 bucles por articulación (7) |
| Suavizado con formas raras | Falta geometría intermedia o el factor es muy alto | 1–2 cortes por eje, factor 0.5 con repeticiones (19) |
| Un rasgo se pega al espejo | Isla lateral cerca de x=0 | Sepárala, o trátala como centrada (27) |
| Todo parece tubos inflados o plastilina, sin transiciones | Se suavizó todo por igual | Bucles cerca de los cambios de dirección (pecho–costado, mandíbula), y suaviza solo los volúmenes redondos (5b, 5d) |
| **Panza o pecho planos; brazos y piernas como tablas; "caja con bordes redondos"** | Secciones de 4 lados, caras centrales en un mismo plano; el suavizado solo redondeó las esquinas | Secciones de 8, esquinas adentro y centros afuera, y abultar el centro de la zona con caída (5d, 18) |
| Los rasgos parecen calcomanías pegadas; las cejas parecen lentes o antifaz | Islas apoyadas encima sin penetrar, sin superponerse, de grosor uniforme y horizontales | Meterlas 30–50 %, montar la nariz bajo la ceja y el bigote bajo la nariz, afinar las puntas a 0.4–0.7 y darles ángulo (28b–28e) |
| La cara tiene todos los rasgos pero "no se parece" | La masa de la cabeza (pera, papada, cráneo) es otra | Rebloquea la masa antes que tocar los rasgos (28a) |
| Pliegues verticales finos que ningún chequeo detecta | Caras volteadas al extruir una región en "L" o no convexa | Revisa `stats()["flipped_faces"]`; extruye por partes simples (regla 34) |
| "Pellizco": el contorno se mete donde la referencia sale (por ejemplo, al inicio del abdomen) | Un anillo intermedio quedó escalado o movido hacia adentro, o el suavizado sin geometría lo hundió | Compara bordes por separado con signo; empuja ese anillo y sus vecinos con caída hasta que el contorno sea convexo y continuo (5d) |
| Perfil de líneas rectas, se lee como tubo | Sin gesto a lo largo del volumen | Panza afuera, espalda baja adentro, muslo y bíceps más gruesos (5d) |
| Proporciones correctas en la jaula pero el resultado sale más chico o angosto | El Subsurf encoge | Mide la malla evaluada y sobredimensiona la jaula (6, 33) |
| La mano o el pie se ven como un tapón | Detalle demasiado chico para la vista | Exagéralo o valídalo en un acercamiento (5c) |
| El IoU pasa pero "no se parece" | Error local escondido en el promedio | Revisa `worst_rows` y corrige toda zona con más de 15 % (33) |

## Herramientas: GUI → bmesh (`scripts/boxmod.py`)

| GUI | bmesh |
|---|---|
| Cubo → corte central → borrar mitad → Mirror (Clipping) + Subsurf | `new_half_cube(name, size, location)` |
| `Ctrl+R` corte en bucle (opcionalmente en una región o parte) | `loop_cut(obj, axis, positions, bbox=None, part=None)` |
| `E` extruir en segmentos y afinar la punta | `extrude_idx(obj, face_indices, offset, segments, scale, part)`; por región: `extrude(obj, faces_bbox, normal, offset, ..., part)` |
| `I` inset (+ profundidad) | `inset_idx(obj, face_indices, thickness, depth, part)` → índices de las caras **interiores** |
| Partes (regla 34) | `tag_part(obj, idx, name)`, `faces_of(obj, name)`, `verts_of(obj, name)`, `select_faces(obj, part, normal, min_dot, bbox)`. Las caras nuevas heredan la parte. Los **índices solo valen hasta la siguiente operación que parta o borre caras**: para encadenar, usa partes |
| Mover / escalar / ajustar anillos | `move_verts(..., part=)`, `scale_verts(..., part=)`, `fit_ring(obj, axis, value, targets, part)`, `fit_faces`, `set_coord` |
| *Smooth Vertices* con clipping (relaja, **no** crea volumen) | `smooth(obj, bbox, factor, repeat)` |
| *To Sphere* para dar volumen (5d) | `round_sections(obj, axis, part, bbox, n=2.5, oversize=None, even=False)`: proyecta cada anillo sobre una superelipse. Con `oversize=None` lo calcula por la proporción del segmento (aro 1.22, medio 1.12, tubo 1.06). Con `even=True` primero reparte los vértices. Avisa si un anillo tiene 4 verts (regla 18) |
| Repartir parejos los vértices de un anillo (*LoopTools → Space*) | `even_rings(obj, axis, part, mode="angle"\|"arc")` |
| Rotar una parte / doblar una tapa sin colapsarla | `rotate_part(obj, part, axis, angle_deg, pivot)` (una parte centrada solo rota sobre X); `bend_cap(obj, face_idx, axis, angle_deg, pivot="edge")`. Para curvas: `extrude_idx` + `bend_cap` repetido (bigote en herradura, cuernos, cola) |
| *Proportional Editing* (abultar con caída, 5d) | `bulge(obj, center, radius, offset, falloff="smooth"\|"sphere"\|"linear", part)` |
| `Shift+A` en edit mode (isla) | `add_island(obj, kind, location, size, part=)` → `{"faces": [...], "verts": n}` |
| Revisar costura / conteo / topología | `seam_report`, `fix_seam`, `stats` (incluye `non_quads`, `nonmanifold_eval` y `flipped_faces`; build y seam_check fallan si alguno es > 0) |
| Extruir con seguridad | `extrude_idx` rechaza regiones no conexas, con normales dispersas o en "L" (`ValueError` que dice cómo partirla). `allow_nonconvex=True` solo si sabes por qué |
| Comparar contra la referencia (regla 33) | `compare_ref.py`: IoU, `worst_rows`, **bordes con signo** (`edge_rows`), `concavities` (pellizcos), `ok` e imagen [ref \| modelo \| overlay] con las filas malas marcadas |

Scripts CLI (cada uno expone `run(**kw) -> dict` e imprime `@@JSON@@{...}`):

```bash
blender -b --factory-startup --python-exit-code 1 -P S/build_base_character.py -- --stage blockout --save out.blend  # ejemplo
blender -b out.blend --factory-startup -P S/seam_check.py -- --fix --save out.blend
blender -b out.blend --factory-startup -P S/render_views.py -- --out //views --levels viewport --shading flat   # ábrelas con Read
blender -b out.blend --factory-startup -P S/compare_ref.py -- --ref ref_front.png --view front \
    --ref-threshold 128 --levels viewport --shading flat --out cmp_front.png                     # ok / iou / concavities
```

- **`compare_ref.py`:**
  - Umbraliza la referencia (modelo claro sobre fondo oscuro). Mide el gris del fondo para elegir `--ref-threshold`.
  - `--ref-bbox` recorta, `--ref-open` quita líneas finas del grid y `--align centroid` sirve para perfiles asimétricos. `--model-zrange a,b` compara solo una franja de alturas.
  - `ok` exige IoU ≥ `--min-iou` (0.85 por defecto), ninguna fila de ancho con más de 15 % de diferencia y **ninguna concavidad**. Solo se excluye una fila con `--ignore-rows "a,b"` cuando un overlay de la referencia la contamina, y hay que justificarlo.
  - Usa siempre `--levels viewport --shading flat` cuando la referencia es un bloqueo (regla 33, misma etapa).
- **Igualar la cámara de la referencia** (`render_views` y `compare_ref`): `--camera ortho|persp --ortho-scale S --center x,y,z --fov F --azimuth A --elevation E --distance D --res WxH`. El azimut 0 es el frente (−Y) y 90 la derecha (+X). Úsalo para comparar contra frames en perspectiva o acercamientos a la cara.
- **`clean_ref.py`** (Python normal, no Blender) convierte un frame en máscara limpia: `python3 -I S/clean_ref.py frame.png --out mask.png --threshold N --bbox x0,y0,x1,y1 --mask-rect "x0,y0,x1,y1;..." --mirror left|right|none --fill-holes --open K --close K`. Tapa la cámara del presentador, los carteles y los gizmos, y espeja la mitad bien iluminada.
- **`--stage blockout|final`:** blockout deja el sombreado Flat y final aplica Shade Smooth (regla 5b).
- **`build_final_character.py`** (`--stage 1..5`) reproduce el viejito final del video. **Ojo:** su cara es anterior a las reglas 28a–28e. Las cejas parecen lentes y los rasgos están apoyados sin penetrar. Sirve como ejemplo de cuerpo, ropa, `bend_cap` y `rotate_part`, **no como modelo de cara**.
- **`build_base_character.py`** es **un ejemplo** de las reglas aplicadas a un humanoide cartoon: partes, secciones de 8, `round_sections` y `bulge`. Sus referencias limpias y los comandos exactos para reproducirlo están en `examples/coronel/`. Para otro modelo, importa `boxmod` y sigue el plan de la regla 29.

## Referencias

- `references/face-features.md`: cabeza, cara y rasgos (cejas, nariz, bigote, orejas, ojos), ropa simple y manos.
- `references/applications.md`: cómo se aplican estas reglas a un humanoide, una cabeza, un cuadrúpedo y un prop orgánico.
- `references/source-coronel-personaje-3d.md`: de dónde sale cada regla aprendida de video (con timestamps).
