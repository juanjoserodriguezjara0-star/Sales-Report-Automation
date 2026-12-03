#!/usr/bin/env python3
"""Generador de reportes de ventas desde CSV exportados de Excel (v1.2.1)."""
from __future__ import annotations

import argparse
import csv
import html
import shutil
import os
import re
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable
from io import StringIO

VERSION = "1.2.1"
REQUIRED_COLUMNS = (
    "fecha", "pedido", "cliente", "categoria", "producto",
    "cantidad", "precio_unitario", "estado",
)
INCLUDED_STATUSES = {"pagado", "completado", "entregado"}
OUTPUT_FILES = (
    "detalle_procesado.csv", "resumen_general.csv", "ventas_por_categoria.csv",
    "ventas_por_mes.csv", "incidencias.csv", "reporte.html",
)
CENT = Decimal("0.01")


class ReportError(Exception):
    """Error controlado al leer o procesar el origen."""


@dataclass(frozen=True)
class Sale:
    row_number: int
    fecha: datetime
    pedido: str
    cliente: str
    categoria: str
    producto: str
    cantidad: int
    precio_unitario: Decimal
    estado: str
    total_linea: Decimal

    @property
    def incluido(self) -> bool:
        return self.estado.casefold() in INCLUDED_STATUSES


@dataclass(frozen=True)
class InvalidRow:
    row_number: int
    pedido: str
    motivo: str


def money(value: Decimal) -> str:
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def normalize_header(value: str | None) -> str:
    return (value or "").strip().casefold()


def _dialect_for_delimiter(delimiter: str) -> csv.Dialect:
    """Build a standard Excel-style CSV dialect for a known delimiter."""
    dialect_type = type("CandidateDialect", (csv.excel,), {"delimiter": delimiter})
    return dialect_type()


def detect_dialect(sample: str) -> csv.Dialect:
    """Detect comma/semicolon using the required header as a validation signal.

    Sniffer is a hint, not the final authority: quoted content and short or
    ambiguous samples can make it prefer the wrong delimiter.
    """
    candidates: list[csv.Dialect] = []
    try:
        sniffed = csv.Sniffer().sniff(sample, delimiters=",;")
        # Accept only delimiters explicitly supported by this project.
        if sniffed.delimiter in {",", ";"}:
            candidates.append(sniffed)
    except csv.Error:
        pass

    seen = {getattr(candidate, "delimiter", None) for candidate in candidates}
    for delimiter in (",", ";"):
        if delimiter not in seen:
            candidates.append(_dialect_for_delimiter(delimiter))
            seen.add(delimiter)

    best_dialect = candidates[0] if candidates else csv.excel
    best_score = -1
    required = set(REQUIRED_COLUMNS)

    for candidate in candidates:
        try:
            first_record = next(csv.reader(StringIO(sample, newline=""), dialect=candidate))
        except (csv.Error, StopIteration):
            continue
        normalized = [normalize_header(value) for value in first_record]
        score = len(required.intersection(normalized))
        if score > best_score:
            best_score = score
            best_dialect = candidate
        if required.issubset(set(normalized)) and len(normalized) == len(set(normalized)):
            return candidate

    # Preserve the clearest missing-column error from read_csv when no
    # candidate contains the complete schema.
    return best_dialect


def read_csv(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    if not path.exists():
        raise ReportError(f"No existe el archivo de entrada: {path}")
    if not path.is_file():
        raise ReportError(f"La ruta de entrada no es un archivo: {path}")
    raw: str | None = None
    errors: list[str] = []
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            raw = path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError as exc:
            errors.append(f"{encoding}: {exc}")
    if raw is None:
        raise ReportError("No se pudo leer el CSV. Codificaciones probadas: UTF-8 BOM y CP1252. " + " | ".join(errors))
    if not raw.strip():
        raise ReportError("El CSV está vacío.")
    dialect = detect_dialect(raw[:8192])
    reader = csv.DictReader(StringIO(raw, newline=""), dialect=dialect)
    if not reader.fieldnames:
        raise ReportError("El CSV no contiene encabezados.")
    headers = [normalize_header(h) for h in reader.fieldnames]
    if len(headers) != len(set(headers)):
        raise ReportError("Hay encabezados duplicados después de quitar espacios y normalizar mayúsculas.")
    missing = [col for col in REQUIRED_COLUMNS if col not in headers]
    if missing:
        raise ReportError("Faltan columnas obligatorias: " + ", ".join(missing))
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        if None in raw_row and raw_row[None]:
            raise ReportError(f"La fila {reader.line_num} tiene más campos que los encabezados.")
        normalized = {normalize_header(k): (v or "").strip() for k, v in raw_row.items() if k is not None}
        rows.append(normalized)
    return rows, headers


def parse_decimal(value: str, field: str, row_number: int) -> Decimal:
    # Regla deliberadamente estricta: punto decimal, sin símbolos ni separadores de miles.
    normalized = value.strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", normalized):
        raise ValueError(f"{field} debe usar formato numérico como 1250 o 1250.50")
    try:
        result = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(f"{field} no es un número válido") from exc
    if result < 0:
        raise ValueError(f"{field} no puede ser negativo")
    return result


def parse_sale(row: dict[str, str], row_number: int) -> Sale:
    order = row.get("pedido", "").strip()
    date_text = row.get("fecha", "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text):
        raise ValueError("fecha debe tener formato YYYY-MM-DD")
    try:
        date_value = datetime.strptime(date_text, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("fecha debe ser una fecha real con formato YYYY-MM-DD") from exc
    if not order:
        raise ValueError("pedido no puede estar vacío")
    quantity_text = row.get("cantidad", "").strip()
    if not re.fullmatch(r"\d+", quantity_text):
        raise ValueError("cantidad debe ser un entero positivo")
    quantity = int(quantity_text)
    if quantity <= 0:
        raise ValueError("cantidad debe ser mayor que cero")
    price = parse_decimal(row.get("precio_unitario", ""), "precio_unitario", row_number)
    for field in ("cliente", "categoria", "producto", "estado"):
        if not row.get(field, "").strip():
            raise ValueError(f"{field} no puede estar vacío")
    return Sale(
        row_number=row_number,
        fecha=date_value,
        pedido=order,
        cliente=row["cliente"].strip(),
        categoria=row["categoria"].strip(),
        producto=row["producto"].strip(),
        cantidad=quantity,
        precio_unitario=price,
        estado=row["estado"].strip(),
        total_linea=(price * quantity).quantize(CENT, rounding=ROUND_HALF_UP),
    )


def build_report(rows: list[dict[str, str]]) -> dict:
    sales: list[Sale] = []
    invalid: list[InvalidRow] = []
    for index, row in enumerate(rows, start=2):  # fila 1 = encabezado
        try:
            sales.append(parse_sale(row, index))
        except ValueError as exc:
            invalid.append(InvalidRow(index, row.get("pedido", ""), str(exc)))

    confirmed = [sale for sale in sales if sale.incluido]
    excluded = [sale for sale in sales if not sale.incluido]
    total_revenue = sum((sale.total_linea for sale in confirmed), Decimal("0.00"))
    units_sold = sum(sale.cantidad for sale in confirmed)
    order_count = len({sale.pedido for sale in confirmed})
    average_ticket = (total_revenue / order_count) if order_count else Decimal("0.00")

    categories: dict[str, dict] = defaultdict(lambda: {"lineas": 0, "unidades": 0, "ventas": Decimal("0.00")})
    months: dict[str, dict] = defaultdict(lambda: {"pedidos": set(), "unidades": 0, "ventas": Decimal("0.00")})
    for sale in confirmed:
        cat = categories[sale.categoria]
        cat["lineas"] += 1
        cat["unidades"] += sale.cantidad
        cat["ventas"] += sale.total_linea
        month_key = sale.fecha.strftime("%Y-%m")
        month = months[month_key]
        month["pedidos"].add(sale.pedido)
        month["unidades"] += sale.cantidad
        month["ventas"] += sale.total_linea

    return {
        "sales": sales,
        "invalid": invalid,
        "excluded": excluded,
        "confirmed": confirmed,
        "metrics": {
            "filas_leidas": len(rows),
            "filas_validas": len(sales),
            "filas_invalidas": len(invalid),
            "filas_incluidas_en_ventas": len(confirmed),
            "filas_excluidas_por_estado": len(excluded),
            "pedidos_confirmados": order_count,
            "unidades_vendidas": units_sold,
            "ventas_confirmadas": money(total_revenue),
            "ticket_promedio": money(average_ticket),
        },
        "categories": [
            {"categoria": name, "lineas": item["lineas"], "unidades": item["unidades"], "ventas": money(item["ventas"])}
            for name, item in sorted(categories.items(), key=lambda pair: (-pair[1]["ventas"], pair[0].casefold()))
        ],
        "months": [
            {"mes": name, "pedidos": len(item["pedidos"]), "unidades": item["unidades"], "ventas": money(item["ventas"])}
            for name, item in sorted(months.items())
        ],
    }


def csv_text(headers: Iterable[str], rows: Iterable[Iterable[object]]) -> str:
    from io import StringIO
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(list(headers))
    writer.writerows(rows)
    return buffer.getvalue()


def make_outputs(report: dict, currency: str = "COP") -> dict[str, str]:
    currency = currency.strip().upper()
    sales: list[Sale] = report["sales"]
    metrics: dict = report["metrics"]
    detail_rows = [
        [s.fecha.strftime("%Y-%m-%d"), s.pedido, s.cliente, s.categoria, s.producto,
         s.cantidad, money(s.precio_unitario), s.estado, money(s.total_linea), "Sí" if s.incluido else "No"]
        for s in sales
    ]
    summary_rows = [[key, value] for key, value in metrics.items()]
    category_rows = [[r["categoria"], r["lineas"], r["unidades"], r["ventas"]] for r in report["categories"]]
    month_rows = [[r["mes"], r["pedidos"], r["unidades"], r["ventas"]] for r in report["months"]]
    issue_rows = [[r.row_number, r.pedido, r.motivo] for r in report["invalid"]]
    return {
        "detalle_procesado.csv": csv_text(
            ["fecha", "pedido", "cliente", "categoria", "producto", "cantidad", "precio_unitario", "estado", "total_linea", "incluido_en_ventas"], detail_rows
        ),
        "resumen_general.csv": csv_text(["indicador", "valor"], summary_rows),
        "ventas_por_categoria.csv": csv_text(["categoria", "lineas", "unidades", "ventas"], category_rows),
        "ventas_por_mes.csv": csv_text(["mes", "pedidos", "unidades", "ventas"], month_rows),
        "incidencias.csv": csv_text(["fila_origen", "pedido", "motivo"], issue_rows),
        "reporte.html": build_html(report, currency=currency),
    }


def build_html(report: dict, currency: str = "COP") -> str:
    currency = currency.strip().upper()
    metrics = report["metrics"]
    cards = [
        ("Ventas confirmadas", f"{html.escape(currency)} {html.escape(metrics['ventas_confirmadas'])}"),
        ("Pedidos confirmados", str(metrics["pedidos_confirmados"])),
        ("Unidades vendidas", str(metrics["unidades_vendidas"])),
        ("Ticket promedio", f"{html.escape(currency)} {html.escape(metrics['ticket_promedio'])}"),
    ]
    card_html = "".join(f'<article class="card"><span>{label}</span><strong>{value}</strong></article>' for label, value in cards)
    cat_rows = "".join(
        f"<tr><td>{html.escape(r['categoria'])}</td><td>{r['lineas']}</td><td>{r['unidades']}</td><td>{html.escape(currency)} {html.escape(r['ventas'])}</td></tr>"
        for r in report["categories"]
    ) or '<tr><td colspan="4">Sin ventas confirmadas</td></tr>'
    month_rows = "".join(
        f"<tr><td>{html.escape(r['mes'])}</td><td>{r['pedidos']}</td><td>{r['unidades']}</td><td>{html.escape(currency)} {html.escape(r['ventas'])}</td></tr>"
        for r in report["months"]
    ) or '<tr><td colspan="4">Sin ventas confirmadas</td></tr>'
    return f'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reporte de ventas</title><style>
:root{{--ink:#172033;--muted:#637083;--line:#e2e8f0;--panel:#f8fafc;--accent:#2457a6}}
*{{box-sizing:border-box}}body{{margin:0;background:#f1f5f9;color:var(--ink);font:15px/1.5 Arial,sans-serif}}
main{{max-width:1050px;margin:36px auto;padding:0 20px}}header{{margin-bottom:24px}}h1{{margin:0 0 5px;font-size:30px}}.sub{{color:var(--muted)}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin:22px 0}}
.card,.panel{{background:white;border:1px solid var(--line);border-radius:12px;padding:18px}}.card span{{display:block;color:var(--muted);font-size:13px}}.card strong{{display:block;margin-top:8px;font-size:25px}}
.panel{{margin:16px 0}}h2{{font-size:19px;margin:0 0 14px}}table{{width:100%;border-collapse:collapse}}th,td{{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line)}}th{{background:var(--panel);color:#334155;font-size:13px}}td:last-child,th:last-child{{text-align:right}}
footer{{color:var(--muted);font-size:12px;margin:22px 0}}@media(max-width:620px){{h1{{font-size:24px}}th,td{{padding:8px 6px;font-size:13px}}}}
</style></head><body><main><header><h1>Reporte de ventas</h1><div class="sub">Resumen generado automáticamente desde un archivo CSV</div></header>
<section class="cards">{card_html}</section>
<section class="panel"><h2>Ventas por categoría</h2><table><thead><tr><th>Categoría</th><th>Líneas</th><th>Unidades</th><th>Ventas</th></tr></thead><tbody>{cat_rows}</tbody></table></section>
<section class="panel"><h2>Ventas por mes</h2><table><thead><tr><th>Mes</th><th>Pedidos</th><th>Unidades</th><th>Ventas</th></tr></thead><tbody>{month_rows}</tbody></table></section>
<section class="panel"><h2>Calidad del archivo</h2><p>Filas leídas: <b>{metrics['filas_leidas']}</b> · Válidas: <b>{metrics['filas_validas']}</b> · Inválidas: <b>{metrics['filas_invalidas']}</b> · Excluidas por estado: <b>{metrics['filas_excluidas_por_estado']}</b></p></section>
<footer>Generado por Sales Report Automation v{VERSION}. Los estados incluidos en ventas son: pagado, completado y entregado.</footer></main></body></html>'''


def write_outputs(output_dir: Path, outputs: dict[str, str], overwrite: bool = False) -> None:
    if output_dir.exists() and not output_dir.is_dir():
        raise ReportError(f"La ruta de salida existe y no es un directorio: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    targets = {name: output_dir / name for name in outputs}
    existing = [path for path in targets.values() if path.exists()]
    if existing and not overwrite:
        raise ReportError("Ya existen archivos de salida. Usa --overwrite para reemplazarlos: " + ", ".join(str(p) for p in existing))

    staged: dict[Path, Path] = {}
    backups: dict[Path, Path] = {}
    published: list[Path] = []
    try:
        for name, content in outputs.items():
            target = targets[name]
            fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=output_dir)
            temp_path = Path(temp_name)
            staged[target] = temp_path
            with os.fdopen(fd, "w", encoding="utf-8-sig" if name.endswith(".csv") else "utf-8", newline="") as handle:
                handle.write(content)

        # Guardar copias previas antes de publicar cualquier resultado.
        for target in existing:
            fd, backup_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".bak", dir=output_dir)
            os.close(fd)
            backup_path = Path(backup_name)
            backups[target] = backup_path
            shutil.copy2(target, backup_path)

        for target, temp_path in staged.items():
            os.replace(temp_path, target)
            published.append(target)

    except OSError as publish_error:
        rollback_errors: list[str] = []
        recovery_paths: list[Path] = []
        for target in reversed(published):
            backup = backups.get(target)
            if backup is not None:
                try:
                    os.replace(backup, target)
                    backups.pop(target, None)
                except OSError as restore_error:
                    rollback_errors.append(f"No se pudo restaurar {target} desde {backup}: {restore_error}")
                    recovery_paths.append(backup)
            else:
                try:
                    target.unlink(missing_ok=True)
                except OSError as remove_error:
                    rollback_errors.append(f"No se pudo retirar el archivo nuevo {target}: {remove_error}")
                    recovery_paths.append(target)

        # Un backup cuyo destino no llegó a publicarse sigue teniendo el original intacto.
        for target, backup in list(backups.items()):
            if target not in published:
                try:
                    backup.unlink(missing_ok=True)
                except OSError as cleanup_error:
                    rollback_errors.append(f"No se pudo retirar backup temporal {backup}: {cleanup_error}")
                    recovery_paths.append(backup)

        for temp_path in staged.values():
            try:
                temp_path.unlink(missing_ok=True)
            except OSError as cleanup_error:
                rollback_errors.append(f"No se pudo retirar temporal {temp_path}: {cleanup_error}")
                recovery_paths.append(temp_path)

        message = f"Falló la publicación de reportes: {publish_error}"
        if rollback_errors:
            message += "\nErrores durante rollback: " + " | ".join(rollback_errors)
        if recovery_paths:
            message += "\nRutas que requieren recuperación manual: " + ", ".join(str(p) for p in recovery_paths)
        raise ReportError(message) from publish_error

    # La publicación terminó. Retirar respaldos previos; si falla, conservarlos y advertir.
    cleanup_warnings: list[str] = []
    for backup in backups.values():
        try:
            backup.unlink(missing_ok=True)
        except OSError as cleanup_error:
            cleanup_warnings.append(f"No se pudo retirar el backup {backup}: {cleanup_error}")
    if cleanup_warnings:
        print("ADVERTENCIA: " + " | ".join(cleanup_warnings), file=sys.stderr)


def run(input_path: Path, output_dir: Path, overwrite: bool = False, currency: str = "COP") -> dict:
    rows, _ = read_csv(input_path)
    report = build_report(rows)
    if not report["sales"]:
        raise ReportError("No hay filas válidas para generar el reporte. Revisa el archivo de incidencias de origen.")
    outputs = make_outputs(report, currency=currency)
    input_resolved = input_path.resolve()
    for name in outputs:
        if (output_dir / name).resolve() == input_resolved:
            raise ReportError(f"El destino {output_dir / name} coincide con el archivo de entrada; no se sobrescribirá.")
    write_outputs(output_dir, outputs, overwrite=overwrite)
    return report["metrics"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Genera reportes de ventas a partir de CSV exportados desde Excel.")
    parser.add_argument("archivo", type=Path, help="CSV de entrada (UTF-8/UTF-8 BOM o CP1252).")
    parser.add_argument("--output-dir", type=Path, default=Path("reporte_generado"), help="Directorio de salida.")
    parser.add_argument("--overwrite", action="store_true", help="Permite reemplazar archivos de salida existentes con backup temporal.")
    parser.add_argument("--currency", default="COP", help="Código de moneda mostrado en el HTML (predeterminado: COP).")
    parser.add_argument("--version", action="version", version=f"Sales Report Automation {VERSION}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        metrics = run(args.archivo, args.output_dir, overwrite=args.overwrite, currency=args.currency.strip().upper())
    except ReportError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print("Reporte generado correctamente.")
    for key, value in metrics.items():
        print(f"{key}: {value}")
    print(f"Directorio de salida: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
