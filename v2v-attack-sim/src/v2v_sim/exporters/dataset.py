# src/v2v_sim/exporters/dataset.py
from pathlib import Path
from typing import Any
import pandas as pd


class DatasetExporter:
    def __init__(
        self,
        csv_path: Path | str = "data/exports/v2v_dataset.csv",
        parquet_path: Path | str | None = None,
    ) -> None:
        self.csv_path = Path(csv_path)
        self.parquet_path = Path(parquet_path) if parquet_path else None
        self._rows: list[dict[str, Any]] = []
        self._total_exported: int = 0

    @property
    def buffered_count(self) -> int:
        return len(self._rows)

    @property
    def total_exported(self) -> int:
        return self._total_exported

    def add_rows(self, rows: list[dict[str, Any]]) -> None:
        self._rows.extend(rows)

    def clear_buffer(self) -> None:
        self._rows.clear()

    def flush(self) -> dict[str, Any]:
        count = len(self._rows)
        if count == 0:
            return {"rows": 0, "csv_path": str(self.csv_path), "parquet_exported": False}

        df_new = pd.DataFrame(self._rows)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        write_header = not self.csv_path.exists()
        df_new.to_csv(self.csv_path, mode="a", index=False, header=write_header)

        parquet_ok = False
        if self.parquet_path is not None:
            try:
                self.parquet_path.parent.mkdir(parents=True, exist_ok=True)
                if self.parquet_path.exists():
                    existing = pd.read_parquet(self.parquet_path)
                    combined = pd.concat([existing, df_new], ignore_index=True)
                else:
                    combined = df_new
                combined.to_parquet(self.parquet_path, index=False)
                parquet_ok = True
            except Exception:
                parquet_ok = False

        self._total_exported += count
        self._rows.clear()
        return {
            "rows": count,
            "total_rows": self._total_exported,
            "csv_path": str(self.csv_path),
            "parquet_exported": parquet_ok,
        }