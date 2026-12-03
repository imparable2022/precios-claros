# Descargador de precios de La Anónima, Reconquista

Reimplementación independiente del flujo «consultar precios y guardarlos en SQLite» del descargador de Precios Claros de martjanz. El original usa Python 2 y sus dos direcciones históricas devolvieron HTTP 403 en la prueba del 3 de diciembre de 2026. No incluye código del repositorio original ni modifica ese repositorio.

## Consulta puntual, sin bajar el ZIP nacional

Requiere Python 3.10 o posterior, sin dependencias externas. Configurá la variable de entorno `ARGDATA_KEY` con una clave de [Argentina Data MCP](https://argentinadata.mymcps.dev/para/desarrolladores/guia-backend/). No guardes la clave en Git. Este proveedor no es el organismo oficial y tiene cupos.

```powershell
python descargador.py 7793913013467 --db data.sqlite
```

La consulta se hace por lote, hasta 20 códigos por petición. Solo guarda observaciones con precio propio de La Anónima de Reconquista, sucursal 2-1-368. Si el proveedor no da un precio exacto, el programa lo informa, sin reemplazarlo por un promedio de cadena ni cambiar la fecha al día de consulta. Un error no borra las observaciones anteriores.

## Importación opcional desde el archivo oficial

Si ya tenés el ZIP, podés importar solo el catálogo de la sucursal a la misma base, sin clave de terceros. En este ejemplo la fecha debe coincidir con el contenido del archivo:

```powershell
python sepa_zip.py --zip .\sepa_miercoles.zip --date 2026-12-02 --db data.sqlite
```

Si lo ejecutás sin `--zip` y `--date` sí baja el archivo nacional más reciente desde [Datos Abiertos SEPA](https://www.argentina.gob.ar/economia/industria-y-comercio/defensadelconsumidor/precios-sepa). El ZIP es pesado y solo se usa si elegís este modo.

## Consultar desde el comparador

Tabla `observaciones`: sucursal, código de barras, día informado, precio en centavos y fuente. Es una base independiente; no reemplaces con ella la base actual del comparador.

```sql
SELECT dia, centavos, fuente
FROM observaciones
WHERE sucursal = '2-1-368' AND ean = '7793913013467'
ORDER BY dia DESC, (fuente = 'SEPA oficial') DESC
LIMIT 1;
```

## Pruebas

```powershell
python -m unittest -v
```

Se verifica el procesamiento de la respuesta de la API con datos simulados. Se verificó la importación SQLite con el ZIP oficial del 2 de diciembre de 2026. La consulta real con Argentina Data MCP requiere una clave; no se verificó acceso autenticado ni se integró todavía al repositorio del comparador.
