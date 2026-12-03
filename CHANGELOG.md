# Changelog

## v1.2.1
- Added a regression test proving tab- and pipe-delimited input files are rejected with a controlled missing-columns error.
- Updated version labels and documented the supported CSV delimiters.
- No processing logic change; v1.2 behavior is preserved.

# Changelog

## 1.2.0 - 2026-12-03

- Restrict Sniffer results to the supported comma and semicolon delimiters.
- Add CLI coverage for explicit `--overwrite` and all-invalid input (exit code 2).
- Add a staging-failure test proving previously created `.tmp` files are cleaned after an `OSError`.
- Document safe manual handling of `.tmp` and `.bak` files left by abrupt external interruption; no blind automatic cleanup is performed.
- Preserve the v1.1 project as a separate reference copy.

## 1.1.0 - 2026-12-03

- Validated delimiter detection against the required CSV header; Sniffer is no longer trusted without schema validation.
- Added regression coverage for a wrong Sniffer guess and quoted delimiters inside values.
- Added zero-confirmed-sales reporting with `0.00` revenue and average ticket.
- Added tests for `main()` success/error return paths.
- Normalized the HTML currency label to uppercase in CLI and direct function use.
- Added explicit regression tests for residual temporary/backup cleanup reporting.
- Escaped the decimal-point regular expression explicitly.
- Preserved v1.0 as the reference copy; v1.1 is maintained in a separate directory.

## 1.0.0 - 2026-12-03

- First portfolio release: CSV ingestion, validation, sales summaries, HTML report, overwrite protection, backups, rollback attempts, and automated unit tests.
