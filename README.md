# Sales Report Automation v1.2.1

[Read in Español](README_ES.md)

A small Python CLI that turns **CSV files exported from Excel** into validated sales summaries and an HTML report. It does not read native `.xlsx` workbooks.

## Related portfolio project

**[CSV Sales Data Cleanup v4.1.1](https://github.com/juanjoserodriguezjara0-star/CSV-Sales-Data-Cleanup-)** — a conservative Python utility that validates and cleans sales CSV data, preserves source rows, and flags records that need human review. Its automated test suite also passes in GitHub Actions.

## Features

- Reads UTF-8 BOM and CP1252 CSV files.
- Detects only comma or semicolon delimiters and validates the parsed header against required columns; `csv.Sniffer` is a hint and unsupported delimiters are discarded.
- Validates required columns, ISO dates, positive integer quantities, and non-negative unit prices.
- Uses `Decimal` for financial calculations.
- Summarizes confirmed sales by category and month, including distinct orders, units, revenue, and average ticket.
- Records invalid rows while continuing with valid rows.
- Generates five CSV files and one HTML report.
- Prevents overwrites by default; `--overwrite` uses backups and rollback attempts.
- Reports residual `.tmp` or `.bak` paths when cleanup or recovery fails; it never automatically deletes unknown leftovers from a prior interrupted process.
- Normalizes the currency display label to uppercase, including direct library calls.
- Handles valid batches with zero confirmed sales and reports `0.00` revenue/ticket.

## Business rules

Only `pagado`, `completado`, and `entregado` count as confirmed sales. Other valid statuses are excluded from revenue but remain in the processed detail. Prices must use a dot decimal separator and at most two decimal places (e.g. `1250.50`); currency symbols, thousands separators, and embedded spaces are rejected. Dates must use `YYYY-MM-DD`. The average ticket is confirmed revenue divided by distinct order IDs with at least one confirmed line. No currency conversion is performed. `--currency` only changes the HTML label.

These are demo assumptions. Confirm the source system's statuses, currency, date format, and accounting rules before using client data.

## Requirements

- Python 3.10+
- No third-party dependencies.

## Usage

```bash
python generar_reporte.py data/ventas_demo.csv --output-dir salida_demo
python generar_reporte.py sales.csv --output-dir report --currency USD
python generar_reporte.py data/ventas_demo.csv --output-dir salida_demo --overwrite
```

Run tests:

```bash
python -m unittest discover -s tests -v
```

## Outputs

- `detalle_procesado.csv`
- `resumen_general.csv`
- `ventas_por_categoria.csv`
- `ventas_por_mes.csv`
- `incidencias.csv`
- `reporte.html`

CSV outputs use UTF-8 BOM for easier opening in Excel.

## Recovery after an abrupt interruption

A power loss or forced process termination can prevent cleanup from running and leave hidden `.*.tmp` or `.*.bak` files. They are not deleted automatically on the next run because a `.bak` may be the only recoverable copy of a report and a temporary file may belong to another active run. Before manual cleanup, confirm no other process is using the output directory, inspect timestamps and contents, and copy any `.bak` before removing anything.

## Limitations

- No native XLSX input; export from Excel to CSV first.
- No currency conversion or locale-specific numeric parsing.
- Confirmation statuses are defined in code and must be confirmed per client.
- Not accounting software; reconcile results against the source system.
- Multi-file publication uses backups and rollback attempts but is not crash-atomic across all files.
- Test with copies of client data before operational use.

Unsupported input delimiters: tab and pipe are rejected; only comma and semicolon are supported.
