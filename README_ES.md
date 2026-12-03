# Sales Report Automation v1.2.1

[Read in English](README.md)

Generador de reportes de ventas con Python a partir de archivos **CSV exportados desde Excel**. Valida los registros, separa ventas confirmadas de otros estados y genera seis reportes CSV/HTML.

> Esta versión procesa CSV. No abre libros `.xlsx` directamente. Desde Excel, exporta la hoja como CSV UTF-8 antes de ejecutarla.

## Otro proyecto del portafolio

**[CSV Sales Data Cleanup v4.1.1](https://github.com/juanjoserodriguezjara0-star/CSV-Sales-Data-Cleanup-)** — una herramienta conservadora en Python que valida y limpia datos de ventas en CSV, conserva las filas originales y marca los registros que requieren revisión humana. Su suite de pruebas también se ejecuta correctamente en GitHub Actions.

## Qué demuestra

- Lectura de CSV con UTF-8 BOM y CP1252.
- Detección limitada a coma o punto y coma y validada contra los encabezados obligatorios; `csv.Sniffer` se usa como sugerencia y los delimitadores no admitidos se descartan.
- Los archivos separados por tabulaciones (`\t`) o barras verticales (`|`) no están admitidos; se rechazan con un error de columnas obligatorias faltantes.
- Validación de columnas, fechas ISO, cantidades enteras positivas y precios no negativos.
- Cálculos monetarios con `Decimal`.
- Resúmenes por categoría y mes, pedidos únicos, unidades y ticket promedio.
- Registro de filas inválidas sin detener las filas válidas.
- Reporte visual HTML y cinco archivos CSV.
- Protección contra sobrescritura accidental, backups y rollback con rutas de recuperación.
- Avisos con las rutas de archivos `.tmp` o `.bak` que no puedan limpiarse.
- Normalización del código/etiqueta de moneda a mayúsculas incluso cuando se usa el módulo directamente.
- Pruebas automatizadas con `unittest`.

## Reglas de negocio

1. Solo `pagado`, `completado` y `entregado` cuentan como ventas confirmadas.
2. Otros estados válidos se excluyen de los ingresos, pero permanecen en `detalle_procesado.csv`.
3. El precio usa punto decimal y hasta dos decimales, por ejemplo `1250` o `1250.50`. No se admiten símbolos, separadores de miles ni espacios internos.
4. Las fechas deben tener el formato estricto `YYYY-MM-DD`.
5. El ticket promedio es ventas confirmadas divididas entre la cantidad de identificadores de pedido únicos con al menos una línea confirmada.
6. No se convierten divisas. `--currency` solo cambia la etiqueta visual del HTML.
7. Si hay filas válidas, pero ninguna venta confirmada, se genera un reporte con ventas y ticket promedio `0.00`.
8. Las filas inválidas se listan en `incidencias.csv` y no entran en el detalle procesado.

Estas reglas son supuestos de demostración. Antes de usar archivos de un cliente, confirma estados, moneda, fechas y reglas comerciales/contables.

## Requisitos

- Python 3.10 o superior.
- Sin dependencias externas.

## Ejecutar

```bash
python generar_reporte.py data/ventas_demo.csv --output-dir salida_demo
python generar_reporte.py ventas.csv --output-dir reporte --currency USD
python generar_reporte.py data/ventas_demo.csv --output-dir salida_demo --overwrite
```

Sin `--overwrite`, el programa no reemplaza reportes existentes. Si falla la publicación, intenta rollback. Si no puede restaurar o limpiar un temporal/respaldo, informa la ruta para recuperación manual.

Si el proceso o el equipo se interrumpe abruptamente (por ejemplo, corte de energía o cierre forzado), pueden quedar archivos ocultos `.*.tmp` o `.*.bak`. No se eliminan automáticamente en la siguiente ejecución: un `.bak` puede contener la única copia recuperable de un reporte, y un temporal podría pertenecer a otra ejecución activa. Antes de limpiar residuos, confirma que no haya otra ejecución usando el directorio, revisa las fechas y el contenido, y conserva una copia de cualquier `.bak` hasta verificar los reportes finales. Nunca borres respaldos a ciegas.

## Columnas obligatorias

| Columna | Descripción | Ejemplo |
|---|---|---|
| `fecha` | Fecha de venta | `2026-10-02` |
| `pedido` | Identificador del pedido | `ORD-001` |
| `cliente` | Cliente | `Ana Torres` |
| `categoria` | Categoría | `Accesorios` |
| `producto` | Producto | `Mouse inalámbrico` |
| `cantidad` | Entero mayor que cero | `2` |
| `precio_unitario` | Número con hasta dos decimales | `45000.00` |
| `estado` | Estado del pedido | `pagado` |

Los encabezados no distinguen mayúsculas/minúsculas y se recortan espacios alrededor.

## Archivos generados

- `detalle_procesado.csv`: filas válidas, total de línea y marca de inclusión.
- `resumen_general.csv`: indicadores globales.
- `ventas_por_categoria.csv`: líneas, unidades e ingresos confirmados por categoría.
- `ventas_por_mes.csv`: pedidos únicos, unidades e ingresos confirmados por mes.
- `incidencias.csv`: fila de origen, pedido y motivo de validación.
- `reporte.html`: resumen visual para abrir en un navegador.

Los CSV de salida utilizan UTF-8 BOM para facilitar su apertura en Excel.

## Pruebas

```bash
python -m unittest discover -s tests -v
```

## Recuperación de residuos tras una interrupción

Una interrupción externa del proceso puede impedir que se ejecute el bloque de limpieza. Si aparecen archivos ocultos `.*.tmp` o `.*.bak`, no los borres automáticamente. Primero confirma que no haya otra ejecución activa sobre el directorio; inspecciona los nombres y fechas; compara los respaldos con los reportes finales y guarda una copia antes de cualquier eliminación. Los `.bak` deben tratarse como posibles respaldos de recuperación.

## Limitaciones conocidas

- No lee `.xlsx` directamente; necesita un CSV exportado desde Excel.
- No convierte monedas ni interpreta separadores regionales de miles/decimales.
- Los estados que cuentan como venta están definidos en el código y deben confirmarse para cada cliente.
- No verifica la existencia real de clientes, pedidos ni productos.
- No es software contable ni reemplaza conciliación con el sistema fuente.
- La publicación de varios archivos con backups y rollback no es una transacción atómica ante cortes de energía o fallos externos del sistema de archivos.
- Antes de uso operativo, debe probarse sobre copias de datos del cliente.
