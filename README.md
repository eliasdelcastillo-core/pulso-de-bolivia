# Pulso de Bolivia

Observatorio de prensa digital en React y Vite. Noticias y Analítica usan el mismo corpus de publicaciones originales.

## Recolección y publicación

El recolector usa la biblioteca estándar de Python 3.12 o posterior. El catálogo de doce medios está en `scripts/fuentes.json`. Consulta los canales, mapas y listados públicos de cada medio, aplica sus reglas de `robots.txt` y deduplica por URL dentro de cada fuente. Registra las rutas con problemas para poder revisar la cobertura. Una fecha sin hora conserva precisión de día.

```sh
python scripts/recolectar.py --from-date 2026-11-16 --to-date 2026-11-29
python scripts/recolectar.py --daily
python scripts/recolectar.py --assess-existing
```

La ejecución diaria usa fechas de Bolivia y vuelve a revisar el día anterior para recuperar las publicaciones posteriores al corte. El recolector guarda el corpus completo en `data/noticias.json` y genera el archivo `public/datos/noticias.json` que consume la web. El archivo público contiene titulares, enlaces, fechas, metadatos de clasificación y resultados de la minería. El cuerpo de las noticias, sus bajadas y los diagnósticos de recolección se guardan en el corpus privado.

El sitio se construye con `pnpm build` y el workflow `publicar.yml` despliega el directorio `dist` en GitHub Pages. El workflow `deploy/recolectar.yml` se instala como `.github/workflows/recolectar.yml` en el repositorio privado. La recolección está programada para las 23:30 de Bolivia. Al terminar, guarda el corpus completo en el repositorio privado y sincroniza `public/datos/noticias.json` con el repositorio público mediante una clave de despliegue guardada en el secreto `PULSO_PUBLIC_DEPLOY_KEY`. Ese cambio activa GitHub Pages. La opción manual `publish_only` permite volver a publicar el corpus guardado.

## Arranque local

Con Node.js 22.12 o posterior y pnpm:

```sh
pnpm install
pnpm run dev
```

La dirección es `http://localhost:5000`. `pnpm build` genera la versión estática en `dist/`.

En Windows, Node.js y pnpm deben estar disponibles en el `PATH` de tu usuario. Si acabas de instalarlos, cierra VS Code por completo y vuelve a abrirlo para que la terminal integrada herede el cambio.

## Dimensiones de Analítica

Los agregados usan todas las publicaciones que coinciden con los filtros globales. Los selectores dentro de los gráficos acotan la vista correspondiente. El recolector usa reglas para temas, menciones, territorio y encuadres. Para el sentimiento exige expresiones valorativas en el cuerpo del artículo y deja sin evaluar las señales ambiguas o contradictorias. El posicionamiento exige una postura explícita y un referente inequívoco en columnas y editoriales. Las citas atribuidas quedan fuera de ambas evaluaciones.

- **Período personalizado.** La fecha inicial y la final se incluyen. El rango se aplica desde el filtro principal y las series se grafican dentro del período disponible en el corpus.
- **Volumen de cobertura.** Cuenta notas por día, semana de lunes a domingo o mes calendario en `America/La_Paz`. Los grupos inicial y final pueden ser parciales según las fechas seleccionadas. Los días sin coincidencias aportan cero.
- **Agenda mediática.** Ordena los temas y compara su participación en las últimas dos ventanas consecutivas de igual duración, de hasta siete días cada una. Un tema es emergente si aparece en la ventana reciente y tenía cero notas en la anterior. La pérdida de relevancia indica una caída en puntos porcentuales de participación. La comparación requiere publicaciones en ambas ventanas.
- **Actores.** La frecuencia cuenta una vez cada actor por publicación. Una coocurrencia cuenta una nota que menciona a los dos actores. La matriz desglosa las frecuencias por tema.
- **Territorio.** Lista las publicaciones de los nueve departamentos según la ubicación principal del acontecimiento y los filtros globales. Cada departamento muestra cero cuando no hay coincidencias.
- **Sentimiento y posicionamiento.** El sentimiento se asigna al texto completo. El posicionamiento se registra por pareja de publicación y referente. Ambos calculan proporciones sobre sus propias evaluaciones. Una nota sin clasificación queda fuera de ese cálculo. Cada emoción cuenta una vez por nota. El catálogo de referentes está disponible con cualquier filtro.
- **Narrativas y encuadres.** Cada nota puede tener varios encuadres. Los porcentajes usan como denominador las publicaciones con al menos uno identificado.

## Conectar el backend

Crea `.env.local` y configura `VITE_API_BASE_URL=/api` cuando el mismo servidor atienda la web y la API. En desarrollo puede apuntar a la URL del backend, que deberá permitir el origen `http://localhost:5000` si usa otro puerto. Reinicia Vite después del cambio. Las variables `VITE_` son públicas y solo deben contener configuración del cliente.

El adaptador de `src/data/observatory.js` consulta `GET /api/v1/overview` con `page` y `limit`, más los filtros presentes `q`, `days`, `from`, `to`, `source`, `topic` y `department`. `days` es una ventana de días calendario contada hacia atrás desde el último día del corpus, en `America/La_Paz`. Para un período personalizado se envían `from` y `to` en formato `YYYY-MM-DD` y se incluyen ambos días en esa zona horaria. `days` se omite para un rango personalizado. El backend valida los parámetros, consulta PostgreSQL y devuelve:

| Campo | Contenido |
| --- | --- |
| `window` | Rango disponible `{ from, to }` en fechas ISO `YYYY-MM-DD`; `null` si el corpus está vacío. |
| `facets` | `{ sources, topics, departments }`. Los medios y temas proceden del corpus. Los departamentos corresponden a los nueve de Bolivia. |
| `articles` | Página ordenada por fecha descendente. Cada registro incluye `id`, `title`, `summary`, `source`, `topic`, `department`, `publishedAt` ISO con zona y un `url` HTTP(S) opcional. El titular enlaza directamente a esta URL cuando está disponible. |
| `total` | Cantidad de publicaciones que cumplen los filtros, antes de paginar. |
| `analytics` | Agregados detallados abajo, calculados sobre todas las coincidencias. |

| Campo de `analytics` | Contenido |
| --- | --- |
| `sourceCount`, `topicCount` | Conteos de medios y temas distintos. |
| `daily` | `{ date, count, topics, sentiment }` por día calendario en orden ascendente, incluidos los días con cero coincidencias. `topics` es un objeto con el conteo por tema. `sentiment` contiene los tres conteos de polaridad. |
| `topics`, `terms` | Listas `{ label, count }` en orden descendente de frecuencia. |
| `actors` | `{ mentions, cooccurrences }`. Cada mención agregada contiene `{ id, label, type, count, topics }`. Cada coocurrencia contiene `{ actors: [id1, id2], count }`. |
| `territory` | Nodos `{ label, count, children }` anidados. El nivel inicial es departamento, seguido por municipio y localidad. `children` está vacío en las hojas. |
| `sentiment` | `{ counts, emotions }` con los conteos de polaridad y una lista de emociones `{ label, count }`. |
| `positions` | Catálogo completo de referentes `{ id, label, type, counts, count }`, en orden alfabético por `label`. `type` identifica el tipo de actor o decisión. Los conteos reflejan solo las coincidencias filtradas y son cero cuando ninguna evalúa al referente. |
| `framing` | `{ assessed, frames }`. Cada encuadre contiene `{ label, count, topics }` y `assessed` es el total de publicaciones con al menos un encuadre. |

En las clasificaciones de polaridad, `counts` tiene la forma `{ positive, neutral, negative }`. En posicionamiento las claves representan posiciones favorable, neutral y desfavorable. Las listas con `count` siguen el orden descendente, salvo el catálogo de posicionamiento.

El backend puede resolver la página y los agregados en una misma consulta lógica, con búsqueda de texto completo e índices por fecha y facetas. El cliente cancela las solicitudes obsoletas. Sin `VITE_API_BASE_URL`, el adaptador lee el JSON de la publicación estática. En ese modo, la búsqueda y la frecuencia de términos usan los titulares y la búsqueda también incluye los metadatos de cobertura visibles.
