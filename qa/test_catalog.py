"""Testes de descoberta e download com transporte simulado."""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

from fuel_intelligence.domain.models import CatalogFile
from fuel_intelligence.infrastructure import anp_catalog
from fuel_intelligence.infrastructure.anp_catalog import select_catalog_files


def test_select_catalog_files_filters_year_products_and_limit() -> None:
    """Aplica filtros explícitos sem depender da ordem dos links da página."""
    files = [
        CatalogFile("https://x/2025-gasolina.csv", "gasolina", 2025, ("gasolina",)),
        CatalogFile("https://x/2025-glp.csv", "glp", 2025, ("glp",)),
        CatalogFile("https://x/2026-gasolina.csv", "gasolina", 2026, ("gasolina",)),
    ]
    result = select_catalog_files(files, 2025, 2025, ("gasolina",), max_files=1)
    assert [item.url for item in result] == ["https://x/2025-gasolina.csv"]


def test_download_files_writes_hash_versioned_file_and_manifest(
    tmp_path: Path, monkeypatch
) -> None:
    """Guarda download e manifesto verificáveis e reutiliza o cache íntegro."""
    payload = (
        "Região - Sigla;Estado - Sigla;Município;Produto;Data da Coleta;Valor de Venda;"
        "Unidade de Medida\nSE;SP;Cidade Exemplo;Gasolina Comum;01/06/2026;6,20;R$/ litro\n"
    ).encode()
    monkeypatch.setattr(anp_catalog, "_request", lambda _url: payload)
    monkeypatch.setattr(anp_catalog, "_remote_metadata", lambda _url: {"ETag": "fixture-v1"})
    item = CatalogFile("https://example.invalid/sample.csv", "sample.csv", 2026, ("gasolina",))
    output_dir = tmp_path / "raw"
    manifest = tmp_path / "manifest.json"
    first = anp_catalog.download_files([item], output_dir, manifest)
    second = anp_catalog.download_files([item], output_dir, manifest)

    expected_hash = hashlib.sha256(payload).hexdigest()
    assert first[0].sha256 == expected_hash
    assert Path(first[0].local_path).read_bytes() == payload
    assert second == first
    assert len(list(output_dir.glob("*.csv"))) == 1


def test_dry_run_does_not_create_directories(tmp_path: Path) -> None:
    """Dry-run lista candidatos sem tocar no disco."""
    item = CatalogFile("https://example.invalid/sample.csv", "sample.csv", 2026, ("gasolina",))
    destination = tmp_path / "raw"
    assert (
        anp_catalog.download_files([item], destination, tmp_path / "manifest.json", dry_run=True)
        == []
    )
    assert not destination.exists()


def test_discover_catalog_recognizes_anp_zip_and_csv_links(monkeypatch) -> None:
    """Descobre arquivos CSV e ZIP sem assumir um padrão de URL imutável."""
    html = b"""<html><a href='/arquivos/2026-prices.zip'>1o semestre de 2026</a>
    <a href='/arquivos/10-diesel-gnv.csv'>Outubro 2026 Diesel GNV</a></html>"""
    monkeypatch.setattr(anp_catalog, "_request", lambda _url: html)
    catalog = anp_catalog.discover_catalog("https://example.invalid/source")
    assert len(catalog) == 2
    assert any(item.url.endswith("2026-prices.zip") for item in catalog)
    monthly = next(item for item in catalog if item.url.endswith("10-diesel-gnv.csv"))
    assert monthly.products == ("diesel", "gnv")


def test_zip_download_extracts_only_csv_with_hash_versioned_name(
    tmp_path: Path, monkeypatch
) -> None:
    """Extrai CSV de arquivo compactado sem confiar no caminho interno do ZIP."""
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, "w") as archive:
        archive.writestr(
            "dataset/prices.csv",
            "Região - Sigla;Estado - Sigla;Município;Produto;Data da Coleta;Valor de Venda;"
            "Unidade de Medida\nSE;SP;Cidade Exemplo;Gasolina Comum;01/06/2026;6,20;R$/ litro\n",
        )
        archive.writestr("../outside.txt", "ignored")
    payload = archive_buffer.getvalue()
    monkeypatch.setattr(anp_catalog, "_request", lambda _url: payload)
    item = CatalogFile("https://example.invalid/prices.zip", "prices.zip", 2026, ())
    destination = tmp_path / "raw"
    result = anp_catalog.download_files([item], destination, tmp_path / "manifest.json")
    extracted = list(destination.glob("*.csv"))
    assert result[0].local_path.endswith(".zip")
    assert len(extracted) == 1
    assert (
        extracted[0]
        .read_text(encoding="utf-8")
        .startswith("region,state,municipality,product,collection_date,sale_price,unit,")
    )


def test_prepare_csvs_stages_legacy_encoding_and_preserves_original(tmp_path: Path) -> None:
    """Converte cp1252 para contrato UTF-8 e preserva a linha original como JSON."""
    source_dir = tmp_path / "originals"
    output_dir = tmp_path / "staged"
    source_dir.mkdir()
    original = (
        "Região - Sigla;Estado - Sigla;Município;Produto;Data da Coleta;Valor de Venda;"
        "Unidade de Medida;CNPJ da Revenda\nSE;SP;São José;Gasolina;01/06/2026;6,20;"
        "R$/ litro;12345678000199\n"
    ).encode("cp1252")
    (source_dir / "old.csv").write_bytes(original)
    prepared = anp_catalog.prepare_csvs(source_dir, output_dir)

    content = prepared[0].read_text(encoding="utf-8")
    assert "source_payload_json" in content
    assert "São José" in content
    assert "12345678000199" in content
    assert (source_dir / "old.csv").read_bytes() == original
