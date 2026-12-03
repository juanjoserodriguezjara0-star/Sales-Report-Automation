# Auditoría de mantenimiento - Sales Report Automation v1.2.1

## Alcance

Actualización documental y prueba de regresión para confirmar que el programa solo admite CSV separados por coma o punto y coma. No se modificó la lógica de procesamiento respecto de v1.2.

## Hallazgo de Gemini atendido

La observación menor pedía una prueba directa para archivos cuya separación real fuera tabulación o barra vertical. Se comprobó que `read_csv` ya los rechaza con `ReportError` indicando las columnas obligatorias faltantes. Se añadió `test_read_csv_rejects_unsupported_tab_and_pipe_delimiters`, con ambos casos.

## Validación ejecutada

- Suite `unittest`: 47 pruebas aprobadas, 0 fallidas.
- Ejecución CLI con `data/ventas_demo.csv`: código de salida 0.
- Archivos de reporte generados: 6.
- Métricas esperadas de muestra: 9 filas leídas, 8 válidas, 1 inválida, 6 líneas incluidas en ventas, 5 pedidos confirmados, 8 unidades y COP 895000.00 en ventas confirmadas; ticket promedio COP 179000.00.
- SHA-256: manifiesto recalculado para el código, la suite y los datos de muestra.
- Integridad de v1.2: los tres hashes de su manifiesto original coinciden.

## Limitaciones

- Solo acepta coma y punto y coma. Tabulaciones y `|` se rechazan intencionalmente.
- No abre `.xlsx` directamente, no convierte divisas ni interpreta separadores regionales.
- La publicación de varios archivos con rollback no es atómica frente a cortes de energía o terminación forzada del proceso.
- Los residuos `.*.tmp` y `.*.bak` tras interrupciones externas deben inspeccionarse manualmente; no se borran a ciegas.

## Veredicto

**Aprobado para el alcance CSV de demostración y portafolio**, con las limitaciones anteriores claramente documentadas. No equivale a certificación para uso contable o producción sin validación con copias de datos reales.
