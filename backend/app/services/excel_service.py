from pathlib import Path
from typing import Iterable, Sequence
import polars as pl
import xlsxwriter


def read_excel_fast(file_path: str | Path, sheet_name: str | int = 0) -> pl.DataFrame:
    """Lee archivos Excel grandes usando Calamine (Rust) y devuelve un DataFrame de Polars."""
    return pl.read_excel(
        source=str(file_path),
        sheet_id=sheet_name if isinstance(sheet_name, int) else None,
        sheet_name=sheet_name if isinstance(sheet_name, str) else None,
        engine="calamine",
    )


def write_excel_streaming(
    output_path: str | Path,
    headers: Sequence[str],
    rows_iter: Iterable[Sequence[object]],
    sheet_name: str = "Datos",
) -> Path:
    """Escribe cientos de miles de filas en memoria constante O(1) con XlsxWriter."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = xlsxwriter.Workbook(str(path), {"constant_memory": True})
    try:
        worksheet = workbook.add_worksheet(sheet_name[:31])
        header_fmt = workbook.add_format({"bold": True})
        worksheet.write_row(0, 0, headers, header_fmt)

        for row_idx, row in enumerate(rows_iter, start=1):
            worksheet.write_row(row_idx, 0, row)
    finally:
        workbook.close()

    return path
