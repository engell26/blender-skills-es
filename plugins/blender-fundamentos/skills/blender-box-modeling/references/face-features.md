# Cabeza, cara y rasgos con box modeling

Sale del timelapse final del video (25:05–25:36), donde el personaje base pasa a ser un viejito cartoon: cejas pesadas, nariz grande, bigote en herradura, orejas y botas. Se generaliza a cualquier cara estilizada.

## Idea central: rasgos como islas

Cada rasgo es un **cubo nuevo agregado en edit mode** (`Shift+A` con la malla del cuerpo en edición). Por eso:

- Es parte del mismo objeto y **hereda Mirror + Subsurf**. Un cubo de 8 vértices ya sale redondeado y simétrico.
- No hace falta que esté conectado a la cabeza. Basta con que se **intersecte o apoye** en ella. Con Subsurf y Shade Smooth se lee como una sola pieza, y la topología de la cabeza queda simple.
- Para seleccionarlo entero, pon el mouse sobre uno de sus vértices y presiona `L` (o `add_island`, que devuelve sus vértices).

Hay dos tipos:

| Tipo | Ejemplos | Cómo |
|---|---|---|
| **Centrada** (cruza x=0) | Cejas en una pieza, nariz, bigote, boca, mentón | Créala en el centro, córtala a la mitad y borra la mitad −X, igual que el cuerpo. Si no, se duplica encima de sí misma |
| **Lateral** (no toca x=0) | Orejas, ojos, cejas separadas, mejillas | Pon el cursor 3D a un lado (`Shift+clic derecho`) y créala ahí. El Mirror la copia al otro lado. **No la acerques al centro**, porque se fusiona con su espejo. Para volver: `Shift+S` → *Cursor to World Origin* |

En bpy: `add_island(obj, "cube", location, size)`. Si es centrada la corta sola. Si es lateral y está demasiado cerca de x=0, lanza un error.

## 1. Primero la cabeza (silueta), después los rasgos

- Parte del bloque de la cabeza del paso 4 del flujo. Agrega **2 cortes verticales y 1 horizontal** antes de suavizar. Sin ellos, el *Smooth Vertices* hace formas raras.
- Suaviza hasta tener una **cápsula o frijol**. En el video la cabeza queda alta y estrecha, y la **mitad inferior se empuja hacia adelante** (volumen de hocico o mandíbula donde van la nariz y el bigote). Revísala **de perfil**: ahí se nota si la cara tiene volumen o es plana.
- La parte de arriba de la cabeza queda lisa y simple, porque el detalle va en las islas.
- **Cabeza en pera con papada** (el viejito final del video, y en general los personajes mayores, gruñones o pesados):
  - **Cráneo:** el tercio superior es angosto, ~70–80 % del ancho de la mandíbula.
  - **Mandíbula y papada:** el tercio inferior se ensancha y **cae por delante y por los lados del cuello**. El cuello casi desaparece y la papada se apoya sobre el pecho o el cuello de la camisa.
  - **Jaula:** anillos de la cabeza de 8 vértices. Escala más los anillos de abajo que los de arriba. Empuja hacia abajo y hacia adelante los vértices frontales del anillo inferior (`bulge` con caída) para la papada.
  - **Perfil:** la línea de la cara va **hacia afuera** de la frente a la mandíbula, no vertical. Si de perfil se ve un bloque recto, falta pera.
  - **Validar antes de los rasgos** (regla 28a).

## 2. Cejas y frente

- **Dos piezas laterales** (una por lado; el Mirror hace la otra), no una barra centrada. En el modelo final del video son dos masas separadas por el entrecejo, de donde nace la nariz.
- **Son masas, no rectángulos** (regla 28e):
  - **Raíz:** la cara interna penetra 30–50 % en la frente.
  - **Forma:** gruesas junto a la nariz y afinándose hacia la sien (tapa exterior ×0.5–0.7). Siguen la curva de la cabeza: los extremos van hacia atrás.
  - **Encaje:** tapan el borde superior del párpado.
  - **Si parecen lentes, están mal.**
- **Ángulo según la expresión** (regla 28d): interior abajo = enojo; interior arriba = tristeza o preocupación; altas y arqueadas = sorpresa. En el modelo final del video están **casi horizontales y pesadas**: el gesto gruñón sale de que **tapan los ojos**, no de una inclinación fuerte. Mide el ángulo en la referencia antes de suponerlo.
- **Párpados pesados:** islas laterales **bajo la ceja y metidas en ella**, medio cerradas sobre el ojo. Dan carácter sin modelar el ojo completo.

## 3. Nariz

- Es una isla centrada. Un cubo alargado en Z y en Y (hacia el frente, −Y), colocado entre los ojos y el bigote.
- **La raíz nace del entrecejo, bajo las cejas** (regla 28b), con el puente ancho. No es un tubo de grosor parejo pegado en medio de la cara.
- **Punta bulbosa:** con un corte cerca de la punta, escala la tapa ×1.3–1.6. Para una nariz caricaturesca, que sea grande, que caiga hacia abajo y que **monte sobre el bigote**, tapando su raíz.
- **Aletas:** son parte de la punta (escala en X el anillo de la punta), no bolitas sueltas a los lados.
- Revisa el perfil: la nariz es lo que más sobresale de la cara.

## 4. Bigote o boca en herradura

- Es una isla centrada, y la construcción se ve en el video (25:15–25:19):
  1. Una barra horizontal bajo la nariz (cubo centrado, aplanado).
  2. Extruye las caras laterales del extremo **hacia afuera y hacia abajo en 3–4 segmentos**, rotando un poco cada uno para que formen una U invertida alrededor de la boca. En bpy: `extrude_idx` seguido de `bend_cap(obj, cap, axis="Y", angle≈25–35°)` en cada segmento. No muevas la tapa sin girarla, porque colapsa.
  3. Engrosa la parte de arriba y adelgaza las puntas (regla 28c). Escala las tapas finales a ×0.4–0.7.
  4. **La raíz va bajo la nariz:** la punta de la nariz tapa el centro del bigote (regla 28b). Las puntas caen por los lados de la boca y pueden apoyarse en la papada.
- El mismo método sirve para **labios, barba en arco o cuernos**: es una barra con segmentos que siguen una curva. Más segmentos dan una curva más suave con el Subsurf.

## 5. Orejas

- Es una isla lateral pegada al costado de la cabeza, más o menos a la altura de la nariz o los ojos.
- Aplana el cubo en X. Luego haz **inset (`I`) en la cara que mira hacia afuera y extrúyela hacia adentro** (profundidad negativa): sale la cavidad y la oreja toma forma de "C".
- Gírala un poco hacia atrás y separa el borde superior. Vista desde atrás, la cavidad debe verse hueca (25:21).

## 6. Ojos

- **Cartoon simple:** islas laterales con forma de esfera (`kind="uvsphere"`) o cubos suavizados, metidos a medias en la cara.
- **Integrados en la malla** (si el personaje va a parpadear): haz inset en la cara del ojo y húndela. Necesitas bucles alrededor del ojo; para eso ve a `character-artist` → `facial-topology.md`.

## 7. Ropa y extremidades con el mismo método (del timelapse)

- **Puños, mangas, dobladillo de camisa y caña de bota:** 2 cortes juntos rodeando el miembro. Selecciona el anillo de caras entre ellos y **escálalo o extrúyelo hacia afuera**. Sale un aro grueso (25:30–25:33).
  - **Para que el aro se lea**, pon **bucles de soporte muy juntos** a cada lado (5–10 % del ancho del aro). Si no, el Subsurf lo derrite en un bulto.
  - Los aros son segmentos **cortos**: sobredimensiona la jaula **20–25 %** (regla 5d).
- **Hombreras o mangas abombadas:** escala el anillo del hombro ×1.3–1.5.
- **Camisa sobre la barriga:** el mismo anillo, pero a la altura de la cintura y desplazado un poco hacia abajo y afuera, para que "cuelgue".
- **Mano que señala:** desde la tapa del brazo, extruye un bloque plano (palma). En la cara frontal de la palma haz 2 cortes, extruye el índice en 2–3 segmentos y el pulgar desde la cara lateral. Los demás dedos van cerrados como un bloque.
- **Botas:** el pie extruido hacia adelante, con la suela aplanada por un corte bajo, más un aro en la caña.

## Orden recomendado para una cara

Masa de la cabeza: pera, papada, cráneo, validada de frente y de perfil (28a) → cejas → nariz (nace del entrecejo) → bigote o boca (bajo la nariz) → orejas → párpados u ojos → revisión de **superposición** (28b), **afinado** (28c) y **expresión** (28d) en el acercamiento de 3/4 → revisión en 3 vistas → Shade Smooth → `seam_check --fix`.

Después de cada rasgo, renderiza frente, perfil y 3/4. Un rasgo que se ve bien de frente puede estar flotando de perfil.
