# Herramientas de preparación de capas

Requisitos: Python 3 con `numpy`, `scipy`, `shapely`, `rasterio` y `Pillow`, y [mapshaper](https://github.com/mbloch/mapshaper) (`npm install -g mapshaper`).

Los datos de Natural Earth se descargan del repositorio `nvkelso/natural-earth-vector` (carpeta `geojson/`).

## Países del mundo

```
python3 herramientas/paises.py ne_50m_admin_0_countries.geojson p50.geojson
mapshaper p50.geojson -dissolve2 id copy-fields=nombre -simplify 40% keep-shapes \
  -rename-layers paises -o format=topojson quantization=1e5 datos/mundo/paises-50m.json
python3 herramientas/paises.py ne_110m_admin_0_countries.geojson p110.geojson
mapshaper p110.geojson -filter 'id!="ATA"' -dissolve2 id copy-fields=nombre \
  -rename-layers paises -o format=topojson quantization=1e5 datos/mundo/paises-110m.json
mapshaper p50.geojson -dissolve -o tierra50.geojson
```

## Clima de Köppen para una región

El ráster mundial (`kmz_int_reshape.png`, 1986-2010, 100") está dentro del paquete `kgcpy`:

```
pip download kgcpy --no-deps && unzip kgcpy-*.whl
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png koppen.geojson \
  --bbox -32 28 70 76 --factor 4 --suavizado 3
mapshaper koppen.geojson -clip tierra50.geojson -simplify 25% keep-shapes \
  -filter-slivers min-area=30km2 -rename-layers clima \
  -o format=topojson quantization=1e5 regiones/<id>/capas/clima.json
```

Ajustad `--bbox` (oeste sur este norte) a la ventana de la región con algo de margen.

## Capas de Europa

```
python3 herramientas/europa_capas.py ne_10m_geography_regions_polys.geojson carpeta_temporal
mapshaper carpeta_temporal/relieve.geojson -clip tierra50.geojson -simplify 30% keep-shapes \
  -rename-layers relieve -o format=topojson quantization=1e5 regiones/europa/capas/relieve.json
cp carpeta_temporal/puntos.json regiones/europa/capas/
mapshaper ne_50m_rivers_lake_centerlines.geojson -clip bbox=-32,28,70,76 -filter 'featurecla=="River"' \
  -filter-fields name -simplify 40% -rename-layers rios -o format=topojson quantization=1e5 regiones/europa/capas/rios.json
mapshaper ne_50m_lakes.geojson -clip bbox=-32,28,70,76 -filter-fields name \
  -rename-layers lagos -o format=topojson quantization=1e5 regiones/europa/capas/lagos.json
```

`europa_capas.py` contiene la clasificación de las unidades de relieve por orogenia y las listas de ciudades, picos, cuencas sedimentarias y regiones industriales. Para otra región, copiadlo y cambiad las listas.

## Capas de Rusia y los Estados postsoviéticos

`rusia_capas.py` sigue el mismo esquema: clasifica las unidades de relieve en plataforma rusa, llanura de Siberia occidental, depresión aralo-caspiana, escudo siberiano, macizos hercinianos y cordilleras alpinas y recientes, y escribe las ciudades, picos, regiones industriales y yacimientos (petróleo, gas, carbón, metales) en `puntos.json`.

```
python3 herramientas/rusia_capas.py ne_10m_geography_regions_polys.geojson carpeta_temporal
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png koppen_a.geojson --bbox 18 34 180 82 --factor 6 --suavizado 3
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png koppen_b.geojson --bbox -180 60 -168 72 --factor 6 --suavizado 3
```

Los dos recortes de Köppen se unen con mapshaper (`-merge-layers`), se recortan con `tierra50.geojson` y se simplifican al 20 %. El segundo cubre el extremo de Chukotka al otro lado del antimeridiano.

## Capas de Norteamérica

`norteamerica_capas.py` agrupa las unidades de Natural Earth en las ocho grandes unidades de relieve de la figura 3.1 del manual y rellena los huecos que dejan dentro de Estados Unidos y Canadá (por celdas de 1°, con la unidad más próxima o con las zonas fijadas a mano según la figura). Escribe también `estados.geojson` (estados y provincias de Natural Earth admin-1, con su código ISO 3166-2) y `puntos.json` (picos, ciudades, regiones industriales de la figura 3.9 y recursos).

```
python3 herramientas/norteamerica_capas.py ne_10m_geography_regions_polys.geojson ne_50m_admin_1_states_provinces.geojson carpeta_temporal
mapshaper carpeta_temporal/relieve.geojson -clip tierra50.geojson -simplify 12% keep-shapes \
  -rename-layers relieve -o format=topojson quantization=1e5 regiones/norteamerica/capas/relieve.json
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png koppen.geojson --bbox -172 22 -50 84 --factor 6 --suavizado 3
```

Los datos por estado y provincia (`regiones/norteamerica/datos/estados.json`) proceden del U.S. Census Bureau (censos de 2000 y estimaciones Vintage 2025; ACS 2024 para la población nacida en el extranjero) y de Statistics Canada (censo de 2001, estimaciones a 1 de julio de 2025 y censo de 2021). Las áreas metropolitanas (`datos/metros.json`) suman los condados de la delimitación de la OMB de 2023 en todos los años y usan las estimaciones de Statistics Canada con los límites de 2021; las fuentes completas están en el propio archivo.

## Capas de Japón y Australia

`japon_australia_capas.py` prepara las capas de las dos partes de la región:

- **Relieve de Japón:** se clasifica en cuatro escalones de altitud (menos de 200 m, 200-500, 500-1.500 y más de 1.500 m) a partir de un modelo digital de elevaciones de 0,04° (`herramientas/dem_jp.npy`), obtenido de las teselas Terrarium de AWS (Mapzen/Nextzen, datos SRTM y otros, dominio público). Los polígonos se suavizan y se recortan con la tierra de Japón.
- **Relieve de Australia:** se agrupan las unidades de Natural Earth en las grandes unidades morfoestructurales de la figura 4.10 del manual (zócalo, zócalo recubierto, llanuras centrales y cordillera oriental). Los huecos se rellenan con la unidad más próxima por celdas de 1°.
- **Zonas agrarias de Australia (`agro_au.json`):** es un esquema propio que asigna a cada clima de Köppen un uso dominante (desierto, ganadería bovina, ovina, trigo, agricultura intensiva y plantación), inspirado en la figura 4.9.
- **Puntos y líneas:** picos y volcanes, cuencas, regiones industriales (figura 4.5), recursos, la Línea Tectónica Media, la Fosa Magna y las fosas oceánicas.
- **Prefecturas y estados (`estados.geojson`):** salen de Natural Earth admin-1 (10m).

```
python3 herramientas/japon_australia_capas.py ne_10m_geography_regions_polys.geojson adm1_ja.geojson dem_jp.npy carpeta_temporal
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png k_jp.geojson --bbox 122 24 146.5 46 --factor 4 --suavizado 3
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png k_au.geojson --bbox 112 -44 154.5 -9.5 --factor 6 --suavizado 3
```

Si `k_au.geojson` está en la carpeta temporal, el script genera también las zonas agrarias. Los datos por prefectura y estado (`regiones/japon-australia/datos/estados.json`) proceden de los censos de Japón de 2000 y 2025 (Statistics Bureau) y del censo australiano de 2001 y la población estimada de 2025 (ABS); las fuentes completas están en el propio archivo.

## Capas de Asia meridional y oriental

`asia_capas.py` prepara las capas del capítulo 5 en una rejilla de 10' (unos 18 km) sobre la ventana 24° E-152° E, 12° S-56° N:

- **Relieve (`relieve.json`):** grandes unidades morfoestructurales del apartado 1.1 del manual (cordilleras alpinas, altiplanos encerrados por ellas, fragmentos de zócalo, macizos paleozoicos de China y Mongolia, cuencas, loess y llanuras), a partir de las regiones físicas de Natural Earth 1:10 m pintadas por orden de prioridad. Las tierras de menos de 150 m que no están en una cordillera pasan a llanuras; las mesetas de Irán y del Tíbet se completan con la altitud, y los huecos toman la unidad más próxima. Las altitudes son las de ETOPO1 remuestreadas a 10' por [Fatiando a Terra](https://github.com/fatiando-data/earth-topography-10arcmin) (dominio público).
- **Altitud (`altitud.json`):** seis pisos (menos de 200 m, 200-500, 500-1.500, 1.500-3.000, 3.000-4.500 y más de 4.500 m).
- **Sistemas agrarios (`agro.json`):** esquema propio que asigna a cada tipo de Köppen, según la altitud y la posición, el sistema dominante del apartado 2 (desierto con oasis, estepa, agricultura mediterránea, costas húmedas del mar Negro y del Caspio, regadío del Indo, secano monzónico, arrozal, plantaciones ecuatoriales, China del trigo y alta montaña). La línea Qinling-Huai He y el regadío del Indo están trazados a mano.
- **Provincias y estados (`estados.json`):** China e India, de Natural Earth admin-1 (10m).
- **Puntos y líneas:** picos y volcanes, ciudades, rótulos, regiones industriales (figura 5.9 y apartados 5 y 6), recursos (apartados 4, 5.1 y 6.1.2), el frente del Himalaya, las fosas de la Sonda, Filipinas y Manila y la línea Qinling-Huai He. La línea Heihe-Tengchong (Hu Huanyong) está en `config.json`.

```
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png k_as.geojson --bbox 24 -12 152 56 --factor 8
python3 herramientas/asia_capas.py ne_10m_geography_regions_polys.geojson ne_10m_admin_1_states_provinces.geojson \
    paises_region.geojson earth-topography-10arcmin.nc k_as.geojson carpeta_temporal
python3 herramientas/asia_capas.py --puntos carpeta_temporal      # solo puntos.json, tras corregir una nota
```

En el Köppen de la península india, las pocas celdas del interior clasificadas como Cs se pasan a Cw antes de generar las capas: su aparente verano seco se debe al calendario del monzón. Las capas que salen de la rejilla se suavizan después sin romper la topología y se vuelven a simplificar:

```
python3 herramientas/suavizar_topojson.py relieve.json relieve_suave.json 2
mapshaper relieve_suave.json -simplify 15% keep-shapes -o format=topojson quantization=1e5 relieve.json
```

Los datos por provincia y estado (`regiones/asia-meridional-oriental/datos/estados.json`) proceden del *China Statistical Yearbook 2025* de la Oficina Nacional de Estadística de China (población a fin de 2024, población urbana, encuesta por muestreo de 2024 y PIB regional de 2024) y del censo de 2010; para la India, de los censos de 2001 y 2011, la proyección de población a 2023 del Ministerio de Sanidad, el producto neto estatal de 2022-23 (MoSPI) y la encuesta NFHS-5 (2019-2021). Las fuentes completas están en el propio archivo.

## Capas de África

`africa_capas.py` prepara las capas del capítulo 6 en una rejilla de 10' (unos 18 km) sobre la ventana 26° O-64° E, 36° S-38° N:

- **Relieve (`relieve.json`):** grandes unidades de la figura 6.1 del manual: Tierras Altas y Tierras Bajas, separadas por la línea de la figura (lista `LIMITE`); en las Tierras Bajas, mesetas y macizos del zócalo (más de 900 m) y cuencas sedimentarias; las mesetas basálticas de Etiopía y Lesoto y los grandes volcanes; las fosas del Rift (las partes de las regiones del Rift de Natural Earth más bajas que su entorno); el Atlas, la cordillera del Cabo y las llanuras de menos de 150 m. Las cuencas del Chad, el Níger, el Sudán, el lago Victoria y el Kalahari y la cordillera del Cabo están trazadas a mano (`A_MANO`). Altitudes de ETOPO1 remuestreadas a 10' por Fatiando a Terra.
- **Altitud (`altitud.json`):** seis pisos (menos de 200 m, 200-500, 500-1.000, 1.000-1.500, 1.500-2.500 y más de 2.500 m).
- **Formaciones vegetales (`vegetacion.json`) y regiones agrarias (`agro.json`):** esquemas propios que asignan a cada tipo de Köppen, según la altitud y la latitud, la formación de la figura 6.7 y la región agraria de la figura 6.10. Los regadíos (Nilo, Gezira, delta interior del Níger, valle del Senegal) y las grandes áreas de plantación están trazados a mano.
- **Puntos y líneas (`puntos.json`, `lineas.json`):** picos y volcanes, ciudades, cuencas, centros industriales (apartado 6.2 y figura 6.11), recursos (apartado 5 y figura 6.11), ejes del Rift, límite entre Tierras Altas y Bajas y línea del Camerún.

```
python3 herramientas/koppen_region.py kgcpy/kmz_int_reshape.png k_af.geojson --bbox -26 -36 64 38 --factor 8
python3 herramientas/africa_capas.py paises_africa.geojson earth-topography-10arcmin.nc k_af.geojson \
    ne_10m_geography_regions_polys.geojson ne_50m_rivers_lake_centerlines.geojson carpeta_temporal
python3 herramientas/africa_capas.py --puntos carpeta_temporal
python3 herramientas/suavizar_topojson.py relieve.json relieve_suave.json 2
mapshaper relieve_suave.json -simplify 3% keep-shapes -o format=topojson quantization=1e5 relieve.json
```

Las otras capas se simplifican igual (altitud, 2 %; vegetación y regiones agrarias, 4 %). El clima se recorta con la unión de los países africanos (`mapshaper paises_africa.geojson -dissolve`) y se simplifica al 25 %. Los datos de la región se generaron así:

- **Datos por país (`datos/paises.json`):** WPP 2024, WUP 2025, Banco Mundial (actualización del 11 de noviembre de 2026) y PNUD (Informe sobre Desarrollo Humano 2026), descargados con el navegador porque sus servidores no admiten descargas automáticas. Somalilandia lleva las tasas de Somalia, sin población, para que el mapa no quede en blanco. El Sáhara Occidental usa la superficie de la División de Estadística de la ONU (266.000 km²).
- **Climogramas (`datos/estaciones.json`):** normales 1991-2020 de la OMM publicadas por la NOAA. Solo 30 países africanos las tienen (faltan la RDC, Kenia, Etiopía, Angola, Mozambique y otros, y Nigeria y Camerún no tienen temperaturas): cuatro estaciones de la figura 6.5 se han sustituido por otras próximas (Duala por Makoua, Ibadán por Bohicon, Beira por Mahajanga y Tombuctú por Mopti).
- **Producción:** no se han añadido productos nuevos (mandioca, ñame, cacahuete, platino, diamantes, manganeso, cromo, fosfatos) porque la API de FAOSTAT no admite consultas desde el navegador. El platino se sustituye por el paladio del USGS, que sale de los mismos yacimientos.
- **Energía:** el Energy Institute solo desglosa el consumo de Sudáfrica, Egipto, Argelia y Marruecos; el resto se ve en el conjunto de África (`AFRICA`).
- **Población:** el agregado de América del Norte se llama ahora `AMN`, porque `NAM` es Namibia; `poblacion_wpp.py`, `poblacion.js` y la configuración de Norteamérica ya lo usan.

## Energía

Descargad `owid-energy-data.csv` de <https://github.com/owid/energy-data> y ejecutad:

```
python3 herramientas/energia_owid.py owid-energy-data.csv
python3 herramientas/indice_produccion.py
```

Genera la producción mundial de carbón, petróleo, gas y electricidad nuclear, hidráulica, eólica y solar en `datos/produccion/`, y las series de consumo y producción de cada región que tenga `recursos.energia` en su configuración (`regiones/<id>/datos/energia.json`).

## Producción agraria y minera

Los archivos de `datos/produccion/` de origen FAOSTAT y USGS se prepararon a partir de las tablas publicadas (años 1990, 2000, 2010, 2020 y último disponible para FAOSTAT; 2015 y 2025 para el USGS). Formato:

```json
{ "id": "trigo", "nombre": "Trigo", "grupo": "agricultura", "unidad": "t", "unidadCorta": "t",
  "anios": [1990, 2000, 2010, 2020, 2024], "mundo": { "1990": 592000000 },
  "agregados": { "European Union (27)": { "1990": 0 } },
  "paises": { "CHN": { "1990": 0 } }, "estimado": [], "fuente": "", "url": "", "nota": "" }
```

Se incluyen los países con al menos el 0,5 % de la producción mundial en alguno de los años. Tras añadir o actualizar un producto, ejecutad `python3 herramientas/indice_produccion.py`.

Para el capítulo 2 se añadieron girasol, algodón y centeno (FAOSTAT, con 1992 como primer año sin la URSS) y uranio (Asociación Nuclear Mundial), níquel, oro, aluminio y paladio (USGS). Los códigos `SUN` (URSS), `SDN_ANTIGUO` (Sudán anterior a 2011) y `ETP` (Etiopía con Eritrea, hasta 1992) mantienen los países desaparecidos en los primeros años.

## Población (Naciones Unidas, WPP 2024)

Los archivos `.rda` están en la carpeta `data/` del repositorio [PPgp/wpp2024](https://github.com/PPgp/wpp2024):

```
pip install pyreadr pandas
python3 herramientas/poblacion_wpp.py carpeta_wpp ne_50m_admin_0_countries.geojson
```

Genera `datos/poblacion/<ID>.json` (pirámides quinquenales cada cinco años y series anuales de 1950 a 2100), `datos/poblacion/indice.json` y `datos/indicadores/wpp.json`.

## Ciudades (Naciones Unidas, WUP 2025)

La ONU publica las ciudades solo en Excel. `wup2025/extraer.js` se pega en la consola del navegador con una página de <https://population.un.org/wup/> abierta: lee los archivos sin librerías y devuelve cuatro extractos de texto, que se guardan en `herramientas/wup2025/`. Las series de los agregados regionales (Europa, Europa oriental, Asia central, mundo…) de `urbano_nacional.txt` proceden del mismo archivo, de las filas sin código ISO. Después:

```
python3 herramientas/ciudades_wup.py
```

Escribe `datos/ciudades/ciudades.json`, `urbanizacion.json` y `tamano.json` usando la población de `datos/poblacion/`. En Asia la ONU repite muchos nombres de ciudad (hay varias Suzhou, Fuyang o Yingkou): `extraer.js` agrupa esas ciudades por su código (`City_Code`) y `ciudades_wup.py` las distingue con el diccionario `HOMONIMOS`. Para no cargar decenas de miles de ciudades chinas e indias, de los países de Asia meridional y oriental solo se guardan las de 500.000 habitantes o más, las capitales y las tres mayores de cada país. El guion traduce los nombres de las ciudades más citadas y da nombre a los núcleos que la ONU deja sin nombre o separa de su ciudad (por ejemplo, las dos orillas de Krasnoyarsk). De África se guardan, con la misma regla, las ciudades de 500.000 habitantes o más, las capitales y las tres mayores de cada país (390). Los agregados africanos de la ONU llevan los códigos `AFR`, `SSA`, `AFN`, `AFO`, `AFC`, `AFE` y `AFS` (no `MAF`, que es San Martín). El criterio de la ONU convierte en «ciudades» algunas áreas rurales muy densas: Luxor, en el Alto Egipto, pasa de 4 millones. Para una región nueva, añadid sus países a la lista `PAISES` de `extraer.js`.
