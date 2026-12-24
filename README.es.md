<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/banner-movil.es.svg">
    <img src="assets/banner.es.svg" alt="PLAYLIST — generador de playlists por encargo, by 3spC0d3x" width="100%">
  </picture>
</p>

<p align="center">
  <img alt="autor" src="https://img.shields.io/badge/BY-3spC0d3x-ffffff?style=for-the-badge&labelColor=000000">
  <img alt="versión" src="https://img.shields.io/badge/VERSION-1.0.1-2b2b2b?style=for-the-badge&labelColor=000000">
  <img alt="python" src="https://img.shields.io/badge/PYTHON-3.10%2B%20%C2%B7%20STDLIB-2b2b2b?style=for-the-badge&labelColor=000000">
  <a href="https://github.com/3spC0d3x/GhostPlaylist/actions/workflows/ci.yml"><img alt="tests" src="https://img.shields.io/github/actions/workflow/status/3spC0d3x/GhostPlaylist/ci.yml?branch=main&label=TESTS&style=for-the-badge&labelColor=000000&color=2b2b2b"></a>
  <a href="https://github.com/3spC0d3x/GhostPlaylist/actions/workflows/codeql.yml"><img alt="codeql" src="https://img.shields.io/github/actions/workflow/status/3spC0d3x/GhostPlaylist/codeql.yml?branch=main&label=CODEQL&style=for-the-badge&labelColor=000000&color=2b2b2b"></a>
  <img alt="licencia" src="https://img.shields.io/badge/LICENCIA-ALL%20RIGHTS%20RESERVED-2b2b2b?style=for-the-badge&labelColor=000000">
</p>

<p align="center"><a href="README.md">English</a> · <b>Español</b></p>

Generador de playlists para encargos: pones **de 1 a 5 canciones de ejemplo**, dices
**para qué es** ("altavoz de un bar de tapas, tranquilo por la tarde") y **cuántas
canciones o minutos** quieres, y la app arma una lista de canciones relacionadas,
ajustada a ese uso y ordenada para que fluya.

Funciona en local, sin cuentas y gratis. Sin dependencias: solo Python 3.10+.

<p align="center">
  <img src="assets/captura.png" alt="GHOST//PLAYLIST generando una lista para una cafetería" width="900"><br>
  <sub><code>CAPTURA CON ARTISTAS Y CANCIONES INVENTADOS (datos de prueba)</code></sub>
</p>

<p align="center">
  <img src="assets/demo.gif" alt="Demo animada" width="820"><br>
  <sub><code>DEMO · DATOS INVENTADOS</code></sub>
</p>

## Cómo elige las canciones

Spotify ya no deja a las apps nuevas usar sus recomendaciones (desde noviembre de 2024),
así que la app hace lo mismo con fuentes abiertas:

1. **Busca tus semillas** en Deezer (texto `Artista - Canción`, o enlace de Spotify o Deezer).
2. **Junta candidatas** de varias fuentes por cada semilla:
   la *radio del artista* de Deezer (mezcla de artistas parecidos), los éxitos de
   *artistas relacionados*, otras del mismo artista y, si pones una clave gratuita,
   *canciones similares de Last.fm* (lo que escucha la misma gente, lo más parecido al
   "recomendado" de Spotify).
3. **Puntúa**: más puntos si varias semillas distintas apuntan a la misma canción o artista.
4. **Ajusta al uso** con el perfil: tempo (BPM), popularidad, época y letras explícitas.
5. **Elige con variedad** (máximo de canciones por artista) y **ordena** según el flujo:
   plana (fondo), ola (sube y baja), subida (gimnasio, fiesta) o bajada. Nunca dos
   seguidas del mismo artista.

Perfiles incluidos: general, bar, restaurante, cafetería, tienda, peluquería, gimnasio,
fiesta, boda, cumpleaños, relax/spa, trabajo, terraza, coche. El texto del encargo
los ajusta: *tranquilo*, *animado*, *sin tacos*, *conocidas*, *descubrir*, *años 80*,
*actuales*, *2 horas*, *40 canciones*, *que vaya subiendo*...

## Cómo se usa

**App:** doble clic en `PLAYLIST.cmd` (abre el navegador en `127.0.0.1:8660`).
Puedes escuchar 30 s de cada canción, cambiar una por otra parecida, quitar,
reordenar, sacar otra versión, copiar la lista y guardarla en TXT, CSV (Excel),
M3U, JSON y una **ficha HTML** para mandar al cliente.

**Línea de comandos:**

```bat
python playlist.py crear -s "Queen - Don't Stop Me Now" -s "ABBA - Dancing Queen" ^
    -u "bar de tapas, animado, canciones conocidas" -n 40 --cliente "Bar Paco"
python playlist.py crear --semillas-archivo semillas.txt -u "cena tranquila" --minutos 120 --json
python playlist.py entender "boda en la playa, años 80, 3 horas"
python playlist.py perfiles
```

Las playlists se guardan en `playlists/` y el historial en `datos/historial/`.

### Pasarla a Spotify

Copia la lista (botón **COPIAR LISTA** o el `.txt`) y pégala en un importador gratuito
como TuneMyMusic o Soundiiz. La exportación directa a Spotify necesita una app de
desarrollador de Spotify propia; queda como mejora futura.

### Last.fm (opcional)

Crea una clave gratis en <https://www.last.fm/api/account/create> y pégala en
**AJUSTES** (o `python playlist.py lastfm TU_CLAVE`). Se guarda en `config.local.json`,
que no se sube a GitHub.

## Pruebas

`PRUEBAS.cmd` o `python -m unittest discover -s tests -t .` (usa un Deezer falso, no necesita internet).
Se ejecutan solas en **GitHub Actions** (Windows y Linux, Python 3.10 y 3.13) con cada cambio; la insignia
**TESTS** de arriba muestra el resultado. Historial de versiones en [CHANGELOG.md](CHANGELOG.md).

## Datos de terceros

Metadatos, carátulas y avances de 30 s: [Deezer API](https://developers.deezer.com/).
Similitud opcional: [Last.fm API](https://www.last.fm/api). La app respeta su límite
de peticiones y guarda caché local para no repetir consultas.

## Licencia

Todos los derechos reservados. Ver [LICENSE](LICENSE).
