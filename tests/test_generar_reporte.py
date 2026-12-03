import csv
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from unittest.mock import patch
from decimal import Decimal
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import generar_reporte
from generar_reporte import (
    OUTPUT_FILES, ReportError, build_report, make_outputs, parse_decimal, parse_sale,
    read_csv, run, write_outputs,
)


class ReportAutomationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"fecha":"2026-10-01", "pedido":"A1", "cliente":"Ana", "categoria":"Accesorios", "producto":"Mouse", "cantidad":"2", "precio_unitario":"10.50", "estado":"pagado"},
            {"fecha":"2026-10-01", "pedido":"A1", "cliente":"Ana", "categoria":"Accesorios", "producto":"Pad", "cantidad":"1", "precio_unitario":"5.00", "estado":"pagado"},
            {"fecha":"2026-10-02", "pedido":"A2", "cliente":"Luis", "categoria":"Audio", "producto":"Headset", "cantidad":"1", "precio_unitario":"20", "estado":"pendiente"},
            {"fecha":"2026-11-03", "pedido":"A3", "cliente":"Eva", "categoria":"Audio", "producto":"Speaker", "cantidad":"1", "precio_unitario":"30.25", "estado":"entregado"},
        ]

    def test_parse_decimal_accepts_integer_and_two_decimals(self):
        self.assertEqual(parse_decimal("1250", "precio", 2), Decimal("1250"))
        self.assertEqual(parse_decimal("12.50", "precio", 2), Decimal("12.50"))

    def test_parse_decimal_rejects_thousands_separator(self):
        with self.assertRaises(ValueError):
            parse_decimal("1,250", "precio", 2)

    def test_parse_decimal_rejects_negative(self):
        with self.assertRaises(ValueError):
            parse_decimal("-5", "precio", 2)

    def test_parse_decimal_rejects_more_than_two_decimals(self):
        with self.assertRaises(ValueError):
            parse_decimal("1.234", "precio", 2)

    def test_parse_sale_rejects_invalid_date(self):
        row = dict(self.rows[0], fecha="01/10/2026")
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            parse_sale(row, 2)

    def test_parse_sale_rejects_empty_order(self):
        row = dict(self.rows[0], pedido="")
        with self.assertRaises(ValueError):
            parse_sale(row, 2)

    def test_parse_sale_rejects_zero_quantity(self):
        row = dict(self.rows[0], cantidad="0")
        with self.assertRaises(ValueError):
            parse_sale(row, 2)

    def test_parse_sale_calculates_line_total(self):
        sale = parse_sale(self.rows[0], 2)
        self.assertEqual(sale.total_linea, Decimal("21.00"))

    def test_only_confirmed_statuses_count_as_sales(self):
        report = build_report(self.rows)
        self.assertEqual(report["metrics"]["filas_excluidas_por_estado"], 1)
        self.assertEqual(report["metrics"]["ventas_confirmadas"], "56.25")

    def test_order_count_is_distinct_order_ids(self):
        report = build_report(self.rows)
        self.assertEqual(report["metrics"]["pedidos_confirmados"], 2)

    def test_units_only_include_confirmed_sales(self):
        report = build_report(self.rows)
        self.assertEqual(report["metrics"]["unidades_vendidas"], 4)

    def test_average_ticket_uses_distinct_confirmed_orders(self):
        report = build_report(self.rows)
        self.assertEqual(report["metrics"]["ticket_promedio"], "28.13")

    def test_category_summary_is_sorted_by_revenue_descending(self):
        report = build_report(self.rows)
        self.assertEqual(report["categories"][0]["categoria"], "Audio")

    def test_month_summary_groups_by_year_and_month(self):
        report = build_report(self.rows)
        self.assertEqual([r["mes"] for r in report["months"]], ["2026-10", "2026-11"])

    def test_invalid_rows_are_reported_without_stopping_valid_rows(self):
        bad = dict(self.rows[0], fecha="mal")
        report = build_report([self.rows[0], bad])
        self.assertEqual(report["metrics"]["filas_invalidas"], 1)
        self.assertEqual(report["invalid"][0].row_number, 3)

    def test_output_bundle_contains_six_reports(self):
        outputs = make_outputs(build_report(self.rows))
        self.assertEqual(len(outputs), 6)
        self.assertIn("reporte.html", outputs)

    def test_output_directory_refuses_overwrite_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            (out / "resumen_general.csv").write_text("old", encoding="utf-8")
            with self.assertRaises(ReportError):
                write_outputs(out, {"resumen_general.csv": "new"})

    def test_output_directory_allows_explicit_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            (out / "resumen_general.csv").write_text("old", encoding="utf-8")
            write_outputs(out, {"resumen_general.csv": "new"}, overwrite=True)
            self.assertIn("new", (out / "resumen_general.csv").read_text(encoding="utf-8-sig"))

    def test_read_csv_rejects_missing_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("fecha,pedido\n2026-01-01,A1\n", encoding="utf-8")
            with self.assertRaisesRegex(ReportError, "Faltan columnas"):
                read_csv(path)

    def test_read_csv_detects_semicolon_delimiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "semi.csv"
            headers = ";".join(["fecha", "pedido", "cliente", "categoria", "producto", "cantidad", "precio_unitario", "estado"])
            values = ";".join(["2026-01-01", "A1", "Ana", "Audio", "Radio", "1", "10.00", "pagado"])
            path.write_text(headers + "\n" + values + "\n", encoding="utf-8")
            rows, _ = read_csv(path)
            self.assertEqual(rows[0]["pedido"], "A1")

    def test_read_csv_supports_utf8_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bom.csv"
            path.write_text("fecha,pedido,cliente,categoria,producto,cantidad,precio_unitario,estado\n2026-01-01,A1,Ana,Audio,Radio,1,10,pagado\n", encoding="utf-8-sig")
            rows, _ = read_csv(path)
            self.assertEqual(rows[0]["cliente"], "Ana")

    def test_read_csv_rejects_empty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.csv"
            path.write_text("", encoding="utf-8")
            with self.assertRaises(ReportError):
                read_csv(path)

    def test_parse_decimal_rejects_internal_spaces(self):
        with self.assertRaises(ValueError):
            parse_decimal("1 250", "precio", 2)

    def test_parse_sale_rejects_non_padded_date(self):
        row = dict(self.rows[0], fecha="2026-1-1")
        with self.assertRaises(ValueError):
            parse_sale(row, 2)

    def test_report_html_uses_requested_currency_label(self):
        html_report = make_outputs(build_report(self.rows), currency="USD")["reporte.html"]
        self.assertIn("USD", html_report)

    def test_read_csv_rejects_extra_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "extra.csv"
            path.write_text("fecha,pedido,cliente,categoria,producto,cantidad,precio_unitario,estado\n2026-01-01,A1,Ana,Audio,Radio,1,10,pagado,EXTRA\n", encoding="utf-8")
            with self.assertRaisesRegex(ReportError, "más campos"):
                read_csv(path)

    def test_read_csv_rejects_duplicate_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.csv"
            path.write_text("fecha,pedido,cliente,categoria,producto,cantidad,precio_unitario,estado, fecha\n", encoding="utf-8")
            with self.assertRaisesRegex(ReportError, "duplicados"):
                read_csv(path)

    def test_run_refuses_to_overwrite_input_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "detalle_procesado.csv"
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(self.rows[0]))
                writer.writeheader()
                writer.writerows(self.rows)
            original = source.read_bytes()
            with self.assertRaisesRegex(ReportError, "coincide con el archivo de entrada"):
                run(source, root, overwrite=True)
            self.assertEqual(source.read_bytes(), original)

    def test_transaction_restores_previous_outputs_if_second_replace_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            outputs = {name: f"new-{index}" for index, name in enumerate(OUTPUT_FILES)}
            originals = {}
            for index, name in enumerate(OUTPUT_FILES):
                path = out / name
                originals[name] = f"old-{index}"
                path.write_text(originals[name], encoding="utf-8")
            real_replace = generar_reporte.os.replace
            calls = {"count": 0}
            def fail_second_publish(src, dst):
                calls["count"] += 1
                if calls["count"] == 2:
                    raise OSError("simulated second publish failure")
                return real_replace(src, dst)
            with patch.object(generar_reporte.os, "replace", side_effect=fail_second_publish):
                with self.assertRaisesRegex(ReportError, "simulated second publish failure"):
                    write_outputs(out, outputs, overwrite=True)
            for name, expected in originals.items():
                self.assertEqual((out / name).read_text(encoding="utf-8"), expected)
            self.assertFalse(list(out.glob("*.bak")))

    def test_failed_restore_keeps_backup_and_reports_recovery_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            outputs = {name: f"new-{index}" for index, name in enumerate(OUTPUT_FILES)}
            first = OUTPUT_FILES[0]
            (out / first).write_text("original-value", encoding="utf-8")
            real_replace = generar_reporte.os.replace
            calls = {"count": 0}
            def fail_publish_and_restore(src, dst):
                calls["count"] += 1
                if calls["count"] in (2, 3):
                    raise OSError(f"simulated failure {calls['count']}")
                return real_replace(src, dst)
            with patch.object(generar_reporte.os, "replace", side_effect=fail_publish_and_restore):
                with self.assertRaises(ReportError) as ctx:
                    write_outputs(out, outputs, overwrite=True)
            message = str(ctx.exception)
            self.assertIn("simulated failure 2", message)
            self.assertIn("simulated failure 3", message)
            backups = list(out.glob("*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "original-value")
            self.assertIn(str(backups[0]), message)

    def test_read_csv_supports_cp1252(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cp1252.csv"
            path.write_bytes("fecha,pedido,cliente,categoria,producto,cantidad,precio_unitario,estado\n2026-01-01,A1,Andrés,Audio,Radio,1,10,pagado\n".encode("cp1252"))
            rows, _ = read_csv(path)
            self.assertEqual(rows[0]["cliente"], "Andrés")

    def test_rollback_reports_new_output_when_unlink_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            outputs = {name: f"new-{index}" for index, name in enumerate(OUTPUT_FILES)}
            first_target = out / OUTPUT_FILES[0]
            real_replace = generar_reporte.os.replace
            real_unlink = Path.unlink
            calls = {"replace": 0}
            def fail_second_publish(src, dst):
                calls["replace"] += 1
                if calls["replace"] == 2:
                    raise OSError("simulated publish failure")
                return real_replace(src, dst)
            def fail_removing_published_file(path, *args, **kwargs):
                if path == first_target:
                    raise PermissionError("simulated locked output")
                return real_unlink(path, *args, **kwargs)
            with patch.object(generar_reporte.os, "replace", side_effect=fail_second_publish):
                with patch.object(Path, "unlink", autospec=True, side_effect=fail_removing_published_file):
                    with self.assertRaises(ReportError) as ctx:
                        write_outputs(out, outputs)
            self.assertTrue(first_target.exists())
            self.assertIn(str(first_target), str(ctx.exception))

    def test_cli_run_generates_expected_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sales.csv"
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(self.rows[0]))
                writer.writeheader()
                writer.writerows(self.rows)
            out = root / "reports"
            metrics = run(source, out)
            self.assertEqual(metrics["ventas_confirmadas"], "56.25")
            self.assertTrue((out / "reporte.html").exists())
            self.assertTrue((out / "incidencias.csv").exists())


    def test_read_csv_uses_required_header_when_sniffer_prefers_wrong_delimiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "semicolon_with_quoted_comma.csv"
            headers = ["fecha", "pedido", "cliente", "categoria", "producto", "cantidad", "precio_unitario", "estado"]
            path.write_text(
                ";".join(headers) + "\n"
                + '2026-01-01;A1;"Ana, María";Audio;Radio;1;10.00;pagado\n',
                encoding="utf-8",
            )
            # Simulate Sniffer choosing comma. Header validation must fall back to semicolon.
            with patch.object(generar_reporte.csv.Sniffer, "sniff", return_value=csv.excel):
                rows, parsed_headers = read_csv(path)
            self.assertEqual(rows[0]["pedido"], "A1")
            self.assertEqual(rows[0]["cliente"], "Ana, María")
            self.assertEqual(parsed_headers, headers)

    def test_build_report_with_zero_confirmed_sales_returns_zero_totals(self):
        pending_only = [dict(self.rows[0], estado="pendiente")]
        report = build_report(pending_only)
        self.assertEqual(report["metrics"]["filas_validas"], 1)
        self.assertEqual(report["metrics"]["filas_incluidas_en_ventas"], 0)
        self.assertEqual(report["metrics"]["ventas_confirmadas"], "0.00")
        self.assertEqual(report["metrics"]["ticket_promedio"], "0.00")
        self.assertEqual(report["categories"], [])
        self.assertEqual(report["months"], [])

    def test_run_generates_empty_sales_report_when_all_valid_rows_are_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "pending.csv"
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(self.rows[0]))
                writer.writeheader()
                writer.writerow(dict(self.rows[0], estado="pendiente"))
            out = root / "reports"
            metrics = run(source, out)
            self.assertEqual(metrics["ventas_confirmadas"], "0.00")
            self.assertEqual(metrics["ticket_promedio"], "0.00")
            self.assertTrue((out / "reporte.html").exists())
            self.assertIn("Sin ventas confirmadas", (out / "reporte.html").read_text(encoding="utf-8"))

    def test_make_outputs_normalizes_currency_label(self):
        html_report = make_outputs(build_report(self.rows), currency="  eur ")["reporte.html"]
        self.assertIn("EUR", html_report)
        self.assertNotIn(" eur ", html_report)

    def test_build_html_normalizes_currency_label_when_called_directly(self):
        from generar_reporte import build_html
        html_report = build_html(build_report(self.rows), currency=" usd ")
        self.assertIn("USD", html_report)

    def test_main_returns_zero_and_normalizes_currency_argument(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sales.csv"
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(self.rows[0]))
                writer.writeheader()
                writer.writerows(self.rows)
            out = root / "reports"
            stdout = StringIO()
            with redirect_stdout(stdout):
                result = generar_reporte.main([str(source), "--output-dir", str(out), "--currency", " usd "])
            self.assertEqual(result, 0)
            html_report = (out / "reporte.html").read_text(encoding="utf-8")
            self.assertIn("USD", html_report)
            self.assertIn("Reporte generado correctamente", stdout.getvalue())

    def test_main_returns_two_and_prints_controlled_error(self):
        stderr = StringIO()
        with redirect_stderr(stderr):
            result = generar_reporte.main(["missing-file.csv"])
        self.assertEqual(result, 2)
        self.assertIn("ERROR:", stderr.getvalue())
        self.assertIn("No existe el archivo de entrada", stderr.getvalue())

    def test_rollback_reports_temporary_file_when_cleanup_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            outputs = {name: f"new-{index}" for index, name in enumerate(OUTPUT_FILES)}
            real_replace = generar_reporte.os.replace
            real_unlink = Path.unlink
            calls = {"replace": 0}

            def fail_second_publish(src, dst):
                calls["replace"] += 1
                if calls["replace"] == 2:
                    raise OSError("simulated publish failure")
                return real_replace(src, dst)

            def fail_second_temp_cleanup(path, *args, **kwargs):
                if path.name.startswith(f".{OUTPUT_FILES[1]}.") and path.suffix == ".tmp":
                    raise PermissionError("simulated locked temp")
                return real_unlink(path, *args, **kwargs)

            with patch.object(generar_reporte.os, "replace", side_effect=fail_second_publish):
                with patch.object(Path, "unlink", autospec=True, side_effect=fail_second_temp_cleanup):
                    with self.assertRaises(ReportError) as ctx:
                        write_outputs(out, outputs)

            leftovers = list(out.glob(f".{OUTPUT_FILES[1]}.*.tmp"))
            self.assertEqual(len(leftovers), 1)
            self.assertIn(str(leftovers[0]), str(ctx.exception))
            leftovers[0].unlink()

    def test_successful_commit_warns_and_keeps_backup_if_cleanup_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            target = out / "resumen_general.csv"
            target.write_text("old", encoding="utf-8")
            real_unlink = Path.unlink
            stderr = StringIO()

            def fail_backup_cleanup(path, *args, **kwargs):
                if path.suffix == ".bak":
                    raise PermissionError("simulated locked backup")
                return real_unlink(path, *args, **kwargs)

            with patch.object(Path, "unlink", autospec=True, side_effect=fail_backup_cleanup):
                with redirect_stderr(stderr):
                    write_outputs(out, {"resumen_general.csv": "new"}, overwrite=True)

            backups = list(out.glob("*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertIn(str(backups[0]), stderr.getvalue())
            self.assertEqual(target.read_text(encoding="utf-8-sig"), "new")
            backups[0].unlink()


    def test_detect_dialect_ignores_unsupported_sniffer_delimiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "comma.csv"
            path.write_text(
                "fecha,pedido,cliente,categoria,producto,cantidad,precio_unitario,estado\n"
                '2026-01-01,A1,"Ana; María",Audio,Radio,1,10.00,pagado\n',
                encoding="utf-8",
            )
            unsupported = type("PipeDialect", (csv.excel,), {"delimiter": "|"})()
            with patch.object(generar_reporte.csv.Sniffer, "sniff", return_value=unsupported):
                rows, headers = read_csv(path)
            self.assertEqual(rows[0]["pedido"], "A1")
            self.assertEqual(rows[0]["cliente"], "Ana; María")
            self.assertEqual(headers, list(generar_reporte.REQUIRED_COLUMNS))

    def test_read_csv_rejects_unsupported_tab_and_pipe_delimiters(self):
        for delimiter, label in (("\t", "tab"), ("|", "pipe")):
            with self.subTest(delimiter=label), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / f"unsupported_{label}.csv"
                headers = delimiter.join(generar_reporte.REQUIRED_COLUMNS)
                values = delimiter.join([
                    "2026-01-01", "A1", "Ana", "Audio", "Radio", "1", "10.00", "pagado"
                ])
                path.write_text(headers + "\n" + values + "\n", encoding="utf-8")
                with self.assertRaisesRegex(ReportError, "Faltan columnas obligatorias"):
                    read_csv(path)

    def test_main_overwrite_replaces_existing_reports_only_when_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sales.csv"
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(self.rows[0]))
                writer.writeheader()
                writer.writerows(self.rows)

            out = root / "reports"
            out.mkdir()
            summary = out / "resumen_general.csv"
            summary.write_text("old-report", encoding="utf-8")
            stdout = StringIO()
            with redirect_stdout(stdout):
                result = generar_reporte.main([
                    str(source), "--output-dir", str(out), "--overwrite"
                ])

            self.assertEqual(result, 0)
            new_summary = summary.read_text(encoding="utf-8-sig")
            self.assertNotEqual(new_summary, "old-report")
            self.assertIn("ventas_confirmadas", new_summary)
            self.assertFalse(list(out.glob("*.bak")))
            self.assertIn("Reporte generado correctamente", stdout.getvalue())

    def test_main_returns_two_when_all_rows_are_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "all_invalid.csv"
            invalid_row = dict(self.rows[0], fecha="2026/10/01")
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(invalid_row))
                writer.writeheader()
                writer.writerow(invalid_row)

            stderr = StringIO()
            with redirect_stderr(stderr):
                result = generar_reporte.main([str(source), "--output-dir", str(root / "reports")])

            self.assertEqual(result, 2)
            self.assertIn("ERROR:", stderr.getvalue())
            self.assertIn("No hay filas válidas", stderr.getvalue())
            self.assertFalse((root / "reports").exists())

    def test_staging_failure_cleans_previously_created_temporary_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            outputs = {name: f"content-{index}" for index, name in enumerate(OUTPUT_FILES)}
            real_mkstemp = generar_reporte.tempfile.mkstemp
            calls = {"count": 0}

            def fail_second_temp(*args, **kwargs):
                calls["count"] += 1
                if calls["count"] == 2:
                    raise OSError("simulated second temporary-file failure")
                return real_mkstemp(*args, **kwargs)

            with patch.object(generar_reporte.tempfile, "mkstemp", side_effect=fail_second_temp):
                with self.assertRaisesRegex(ReportError, "simulated second temporary-file failure"):
                    write_outputs(out, outputs)

            self.assertEqual(list(out.glob("*.tmp")), [])
            self.assertEqual(list(out.glob(".*.tmp")), [])



if __name__ == "__main__":
    unittest.main(verbosity=2)
