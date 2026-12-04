"""Testes de descoberta e download com transporte simulado."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError

import pytest

from fuel_intelligence.domain.models import CatalogFile
from fuel_intelligence.infrastructure import anp_catalog
from fuel_intelligence.infrastructure.anp_catalog import select_catalog_files


def test_select_catalog_files_filters_year_products_and_limit() -> None:
    """Aplica filtros explícitos sem depender da ordem dos links da página."""
    files = [
        CatalogFile("https://x/2025-gasolina.csv", "gasolina", 2025, ("gasolina",)),
        CatalogFile("https://x/2025-glp.csv", "glp", 2025, ("glp",)),
        CatalogFile("https://x/2026-gasolina.csv", "gasolina", 2026, ("gasolina",)),
        CatalogFile("https://x/ultimas.csv", "gasolina", None, ("gasolina",)),
    ]
    result = select_catalog_files(files, 2025, 2025, ("gasolina",), max_files=1)
    assert [item.url for item in result] == ["https://x/2025-gasolina.csv"]
    assert len(select_catalog_files(files, 2025, 2025, ("gasolina",))) == 1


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


@pytest.mark.parametrize("ext", ["csv", "zip"])
def test_revision_replaces_active_files_without_deleting_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ext: str
) -> None:
    """Mantém apenas a revisão ativa e migra manifestos da versão anterior."""
    raw = tmp_path / "raw"
    manifest = tmp_path / "manifest.json"
    link = CatalogFile(f"https://example.invalid/prices.{ext}", "preços", 2026, ())
    payload = b""

    def response(price: str) -> bytes:
        content = (
            "region;state;municipality;product;Data da Coleta;Valor de Venda;unit\n"
            f"SE;SP;Cidade Exemplo;Gasolina;01/06/2026;{price};R$/L\n"
        ).encode()
        if ext == "csv":
            return content
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("prices.csv", content)
        return buffer.getvalue()

    monkeypatch.setattr(anp_catalog, "_request", lambda _url: payload)
    monkeypatch.setattr(
        anp_catalog, "_remote_metadata", lambda _url: {"ETag": hashlib.sha256(payload).hexdigest()}
    )
    payload = response("5,00")
    first = anp_catalog.download_files([link], raw, manifest)[0]
    legacy = json.loads(manifest.read_text())
    legacy[link.url].pop("staged_files")
    manifest.write_text(json.dumps(legacy))
    (raw / anp_catalog.ACTIVE_FILES_NAME).unlink()
    anp_catalog.download_files([link], raw, manifest)
    old_paths = anp_catalog.active_csv_paths(str(raw))
    assert isinstance(old_paths, list) and len(old_paths) == 1

    payload = response("7,00")
    anp_catalog.download_files([link], raw, manifest)
    active = anp_catalog.active_csv_paths(str(raw))
    assert isinstance(active, list) and len(active) == 1
    assert active != old_paths and Path(old_paths[0]).is_file()
    assert Path(first.local_path).is_file()
    with Path(active[0]).open(newline="", encoding="utf-8") as handle:
        assert [row["sale_price"] for row in csv.DictReader(handle)] == ["7,00"]

    payload = response("8,00")[:-1] if ext == "zip" else b"coluna inesperada\n1\n"
    with pytest.raises(anp_catalog.DownloadError):
        anp_catalog.download_files([link], raw, manifest)
    assert anp_catalog.active_csv_paths(str(raw)) == active


def test_request_records_actual_redirect_url(tmp_path: Path, monkeypatch) -> None:
    """Registra a URL final do GET mesmo quando HEAD está indisponível."""
    payload = (
        b"region;state;municipality;product;Data da Coleta;Valor de Venda;unit\n"
        b"SE;SP;Cidade Exemplo;Gasolina;01/06/2026;7,00;R$/L\n"
    )
    final_url = "https://example.invalid/redirected/prices.csv"

    class Response(io.BytesIO):
        """Simula a resposta HTTP redirecionada."""

        def geturl(self) -> str:
            """Retorna a URL observada após o redirecionamento."""
            return final_url

    monkeypatch.setattr(anp_catalog, "urlopen", lambda *args, **kwargs: Response(payload))
    monkeypatch.setattr(anp_catalog, "_remote_metadata", lambda _url: {})
    item = CatalogFile("https://example.invalid/prices.csv", "preços", 2026, ())
    manifest = tmp_path / "manifest.json"
    anp_catalog.download_files([item], tmp_path / "raw", manifest)
    assert json.loads(manifest.read_text())[item.url]["final_url"] == final_url


def test_failed_batch_retains_active_index_and_retry_recovers(tmp_path: Path, monkeypatch) -> None:
    """Falha de rede no meio do lote conserva a seleção anterior até a retomada."""
    raw = tmp_path / "raw"
    manifest = tmp_path / "manifest.json"
    first = CatalogFile("https://example.invalid/a.csv", "a", 2025, ())
    second = CatalogFile("https://example.invalid/b.csv", "b", 2026, ())
    header = "region;state;municipality;product;Data da Coleta;Valor de Venda;unit\n"
    payload = (header + "SE;SP;Cidade Exemplo;Gasolina;01/06/2025;5,00;R$/L\n").encode()
    monkeypatch.setattr(anp_catalog, "_remote_metadata", lambda _url: {})
    monkeypatch.setattr(anp_catalog, "_request", lambda _url: payload)
    anp_catalog.download_files([first], raw, manifest)
    previous_index = (raw / anp_catalog.ACTIVE_FILES_NAME).read_bytes()
    previous_manifest = manifest.read_bytes()
    calls = []

    def fail_second(url: str) -> bytes:
        calls.append(url)
        if url == second.url:
            raise URLError("falha simulada")
        return payload.replace(b"5,00", b"7,00")

    monkeypatch.setattr(anp_catalog, "_request", fail_second)
    with pytest.raises(anp_catalog.DownloadError):
        anp_catalog.download_files([first, second], raw, manifest, backoff_seconds=0)
    assert calls.count(second.url) == 3
    assert manifest.read_bytes() == previous_manifest
    assert (raw / anp_catalog.ACTIVE_FILES_NAME).read_bytes() == previous_index
    monkeypatch.setattr(anp_catalog, "_request", lambda _url: payload.replace(b"5,00", b"7,00"))
    anp_catalog.download_files([first, second], raw, manifest)
    assert set(json.loads(manifest.read_text())) == {first.url, second.url}
    assert len(anp_catalog.active_csv_paths(str(raw))) == 2


def test_concurrent_downloads_preserve_both_manifest_entries(tmp_path: Path, monkeypatch) -> None:
    """Dois escritores no mesmo destino preservam as entradas publicadas."""
    payload = (
        b"region;state;municipality;product;Data da Coleta;Valor de Venda;unit\n"
        b"SE;SP;Cidade Exemplo;Gasolina;01/06/2026;7,00;R$/L\n"
    )
    monkeypatch.setattr(anp_catalog, "_request", lambda _url: payload)
    monkeypatch.setattr(anp_catalog, "_remote_metadata", lambda _url: {})
    items = [CatalogFile(f"https://example.invalid/{name}.csv", name, 2026, ())
             for name in ("a", "b")]
    manifest = tmp_path / "manifest.json"
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(anp_catalog.download_files, [item], tmp_path / "raw", manifest)
            for item in items
        ]
        for future in futures:
            future.result(timeout=10)
    assert set(json.loads(manifest.read_text())) == {item.url for item in items}
    assert len(anp_catalog.active_csv_paths(str(tmp_path / "raw"))) == 2
