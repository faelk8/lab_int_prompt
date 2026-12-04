"""Descoberta e download incremental de CSVs publicados pela ANP."""

from __future__ import annotations

import csv
import fcntl
import hashlib
import io
import json
import re
import time
import zipfile
from contextlib import ExitStack
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import cast
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen

from fuel_intelligence.domain.errors import CatalogError, DownloadError, SchemaError
from fuel_intelligence.domain.models import CatalogFile, DownloadRecord
from fuel_intelligence.domain.normalization import parse_collection_date, resolve_columns

ANP_PAGE = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis"
USER_AGENT = "FuelIntelligence/0.1 (local educational project; contact: repository maintainer)"
MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
MAX_EXTRACTED_BYTES = 512 * 1024 * 1024
ACTIVE_FILES_NAME = "_active_files.json"
_VERSIONED_ORIGINAL = re.compile(r"\.[0-9a-f]{12}\.(?:csv|zip)$", re.IGNORECASE)
type ManifestEntry = dict[str, str | int | list[str]]
PRODUCT_TERMS: dict[str, tuple[str, ...]] = {
    "gasolina": ("gasolina",),
    "etanol": ("etanol",),
    "diesel": ("diesel",),
    "gnv": ("gnv", "gas natural veicular"),
    "glp": ("glp", "gas liquefeito"),
}


class _LinkParser(HTMLParser):
    """Extrai URLs e textos de links sem depender de formato de HTML específico."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, " ".join(self._text).strip()))
            self._href = None
            self._text = []


class _HttpPayload(bytes):
    """Preserva a URL efetiva junto aos bytes obtidos por HTTP."""

    final_url: str

    def __new__(cls, content: bytes, final_url: str) -> _HttpPayload:
        payload = super().__new__(cls, content)
        payload.final_url = final_url
        return payload


def _request(url: str, timeout_seconds: int = 30) -> bytes:
    """Faz uma requisição HTTP com User-Agent explícito e timeout finito."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout_seconds) as response:
        content = cast(bytes, response.read(MAX_DOWNLOAD_BYTES + 1))
        final_url = response.geturl()
    if len(content) > MAX_DOWNLOAD_BYTES:
        raise DownloadError(f"Resposta excedeu o limite de {MAX_DOWNLOAD_BYTES} bytes")
    return _HttpPayload(content, final_url)


def _remote_metadata(url: str, timeout_seconds: int = 15) -> dict[str, str]:
    """Lê validadores HTTP que detectam revisões sem baixar o conteúdo."""
    request = Request(url, headers={"User-Agent": USER_AGENT}, method="HEAD")
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            return {
                key: str(response.headers[key])
                for key in ("ETag", "Last-Modified")
                if response.headers.get(key)
            }
    except (HTTPError, URLError, TimeoutError, OSError):
        return {}


def discover_catalog(page_url: str = ANP_PAGE) -> list[CatalogFile]:
    """Descobre links CSV publicados na página oficial da série histórica."""
    try:
        html = _request(page_url).decode("utf-8", errors="replace")
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise CatalogError(f"Não foi possível consultar o catálogo da ANP: {exc}") from exc
    parser = _LinkParser()
    parser.feed(html)
    result: dict[str, CatalogFile] = {}
    for href, label in parser.links:
        url = urljoin(page_url, href)
        path = unquote(urlparse(url).path).lower()
        text = f"{label} {path}"
        if not path.endswith((".csv", ".zip")):
            continue
        years = [int(year) for year in re.findall(r"(?:19|20)\d{2}", text)]
        product_codes = tuple(
            code for code, terms in PRODUCT_TERMS.items() if any(term in text for term in terms)
        )
        result[url] = CatalogFile(
            url=url,
            label=label or Path(path).name,
            year=max(years) if years else None,
            products=product_codes,
        )
    if not result:
        raise CatalogError("A página foi consultada, mas nenhum link CSV foi encontrado")
    return sorted(result.values(), key=lambda item: (item.year or 0, item.url))


def select_catalog_files(
    catalog: list[CatalogFile],
    start_year: int,
    end_year: int,
    products: tuple[str, ...],
    max_files: int | None = None,
) -> list[CatalogFile]:
    """Filtra arquivos descobertos por intervalo de ano, produtos e limite opcional."""
    if start_year > end_year:
        raise ValueError("start_year deve ser menor ou igual a end_year")
    unknown = sorted(set(products) - set(PRODUCT_TERMS))
    if unknown:
        raise ValueError(f"Produtos desconhecidos: {', '.join(unknown)}")
    wanted = set(products)
    selected = [
        item
        for item in catalog
        if item.year is not None and start_year <= item.year <= end_year
        and (not wanted or not item.products or bool(wanted.intersection(item.products)))
    ]
    if max_files is not None:
        if max_files < 1:
            raise ValueError("max_files deve ser positivo")
        selected = selected[:max_files]
    return selected


def download_files(
    files: list[CatalogFile],
    destination: Path,
    manifest_path: Path,
    retries: int = 3,
    backoff_seconds: float = 1.0,
    dry_run: bool = False,
) -> list[DownloadRecord]:
    """Baixa arquivos com retry e nomes versionados por hash, sem apagar dados locais."""
    if retries < 1:
        raise ValueError("retries deve ser pelo menos 1")
    if dry_run or not files:
        return []
    destination.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    # Os dois locks serializam destinos ou manifestos compartilhados por processos.
    lock_paths = sorted({
        destination.resolve() / "_download.lock",
        manifest_path.resolve().with_suffix(manifest_path.suffix + ".lock"),
    })
    with ExitStack() as stack:
        for lock_path in lock_paths:
            handle = stack.enter_context(lock_path.open("a"))
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        return _download_locked(files, destination, manifest_path, retries, backoff_seconds)


def _download_locked(
    files: list[CatalogFile],
    destination: Path,
    manifest_path: Path,
    retries: int,
    backoff_seconds: float,
) -> list[DownloadRecord]:
    """Publica versões somente após preparar todo o lote sob locks locais."""
    manifest = _load_manifest(manifest_path)
    records: list[DownloadRecord] = []
    for item in files:
        cached = manifest.get(item.url)
        remote_metadata = _remote_metadata(item.url) if cached else {}
        if cached and _cached_record_is_valid(cached):
            has_validator = bool(cached.get("final_url")) and bool(remote_metadata) and all(
                remote_metadata.get(key) == cached.get(key) for key in remote_metadata
            )
            if has_validator:
                cached_record = DownloadRecord(
                    url=str(cached["url"]),
                    local_path=str(cached["local_path"]),
                    sha256=str(cached["sha256"]),
                    size_bytes=cast(int, cached["size_bytes"]),
                    fetched_at=str(cached["fetched_at"]),
                )
                records.append(cached_record)
                continue
        content: bytes | None = None
        error: Exception | None = None
        for attempt in range(retries):
            try:
                content = _request(item.url)
                break
            except (HTTPError, URLError, TimeoutError, OSError) as exc:
                error = exc
                if attempt + 1 < retries:
                    time.sleep(backoff_seconds * (2**attempt))
        if content is None:
            raise DownloadError(f"Falha ao baixar {item.url}: {error}") from error
        sha256 = hashlib.sha256(content).hexdigest()
        basename = Path(unquote(urlparse(item.url).path)).name or "anp-data.csv"
        suffix = Path(basename).suffix.lower()
        if suffix not in {".csv", ".zip"}:
            suffix = ".csv"
        stem = Path(basename).stem
        originals = destination / "originals"
        originals.mkdir(parents=True, exist_ok=True)
        local_path = originals / f"{stem}.{sha256[:12]}{suffix}"
        if not local_path.exists():
            temporary_path = local_path.with_suffix(local_path.suffix + ".tmp")
            temporary_path.write_bytes(content)
            temporary_path.replace(local_path)
        staged_files = _stage_download(local_path, destination, sha256)
        record = DownloadRecord(
            url=item.url,
            local_path=str(local_path),
            sha256=sha256,
            size_bytes=len(content),
            fetched_at=datetime.now(UTC).isoformat(),
        )
        manifest[item.url] = {
            "url": record.url,
            "final_url": getattr(content, "final_url", item.url),
            "local_path": record.local_path,
            "sha256": record.sha256,
            "size_bytes": record.size_bytes,
            "fetched_at": record.fetched_at,
            "staged_files": staged_files,
            **_remote_metadata(item.url),
        }
        records.append(record)
    active_files = set()
    for entry in manifest.values():
        staged = entry.get("staged_files")
        if not isinstance(staged, list) or not staged or not all(
            (destination / name).is_file() for name in staged
        ):
            if not _cached_record_is_valid(entry):
                raise DownloadError(f"Original ausente ou inválido para {entry['url']}")
            staged = _stage_download(
                Path(str(entry["local_path"])), destination, str(entry["sha256"])
            )
            entry["staged_files"] = staged
        active_files.update(staged)
    _write_json(manifest_path, manifest)
    _write_json(destination / ACTIVE_FILES_NAME, sorted(active_files))
    return records


def prepare_csvs(source_dir: Path, destination: Path) -> list[Path]:
    """Valida cabeçalhos e gera CSVs canônicos preservando a linha original em JSON."""
    destination.mkdir(parents=True, exist_ok=True)
    prepared: list[Path] = []
    for source_path in sorted(source_dir.glob("*.csv")):
        source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
        prepared_path = _stage_csv(
            source_path.read_bytes(), source_path.name, source_hash, destination
        )
        prepared.append(prepared_path)
    if not prepared:
        raise DownloadError(f"Nenhum arquivo CSV encontrado em {source_dir}")
    return prepared


def active_csv_paths(raw_dir: str) -> str | list[str]:
    """Seleciona os CSVs ativos de um download ou o diretório de uma fixture."""
    directory = Path(raw_dir.removeprefix("file://"))
    index = directory / ACTIVE_FILES_NAME
    if not index.is_file():
        if any(
            _VERSIONED_ORIGINAL.search(path.name) for path in (directory / "originals").glob("*")
        ):
            raise DownloadError(
                f"Índice de versões ausente em {directory}. "
                "Execute o download novamente com o manifesto existente."
            )
        return raw_dir
    names = json.loads(index.read_text(encoding="utf-8"))
    if not isinstance(names, list) or not names or not all(
        isinstance(name, str)
        and Path(name).name == name
        and name.endswith(".csv")
        and (directory / name).is_file()
        for name in names
    ):
        raise DownloadError(f"Índice de versões inválido ou incompleto: {index}")
    return [str(directory / name) for name in names]


def _load_manifest(path: Path) -> dict[str, ManifestEntry]:
    """Lê o manifesto, aceitando um arquivo ausente como catálogo vazio."""
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("O manifesto precisa ser um objeto JSON indexado pela URL")
    return payload


def _cached_record_is_valid(payload: ManifestEntry) -> bool:
    """Confere existência, tamanho e SHA-256 antes de reutilizar um download local."""
    path = Path(str(payload.get("local_path", "")))
    if not path.is_file():
        return False
    content = path.read_bytes()
    return len(content) == payload.get("size_bytes") and hashlib.sha256(
        content
    ).hexdigest() == payload.get("sha256")


def _write_json(path: Path, data: object) -> None:
    """Substitui um documento JSON somente depois de gravá-lo por inteiro."""
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _stage_download(path: Path, destination: Path, checksum: str) -> list[str]:
    """Devolve os nomes canônicos da versão descarregada."""
    if path.suffix.lower() == ".zip":
        return [csv_path.name for csv_path in _extract_csvs(path, destination, checksum)]
    return [_stage_csv(path.read_bytes(), path.name, checksum, destination).name]


def _extract_csvs(archive_path: Path, destination: Path, archive_hash: str) -> list[Path]:
    """Extrai CSVs de ZIPs respeitando limites e rejeitando caminhos inseguros."""
    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = [
                item
                for item in archive.infolist()
                if not item.is_dir()
                and PurePosixPath(item.filename.replace("\\", "/")).suffix.lower() == ".csv"
            ]
            if not members:
                raise DownloadError("O ZIP não contém arquivos CSV")
            staged = []
            total_size = sum(item.file_size for item in members)
            if total_size > MAX_EXTRACTED_BYTES:
                raise DownloadError("Arquivos CSV extraídos excederiam o limite local de 512 MiB")
            if len(members) > 100:
                raise DownloadError("O ZIP contém mais de 100 arquivos CSV")
            for member in members:
                normalized = member.filename.replace("\\", "/")
                if (
                    PurePosixPath(normalized).is_absolute()
                    or ".." in PurePosixPath(normalized).parts
                ):
                    raise DownloadError("O ZIP contém caminho de arquivo inseguro")
                content = archive.read(member)
                file_hash = hashlib.sha256(content).hexdigest()
                base = PurePosixPath(normalized).name
                stem = Path(base).stem
                originals = destination / "originals"
                originals.mkdir(parents=True, exist_ok=True)
                original_path = originals / f"{stem}.{archive_hash[:12]}.{file_hash[:12]}.csv"
                if not original_path.exists():
                    temporary_path = original_path.with_suffix(original_path.suffix + ".tmp")
                    temporary_path.write_bytes(content)
                    temporary_path.replace(original_path)
                staged.append(
                    _stage_csv(
                        content, original_path.name, f"{archive_hash}.{file_hash}", destination
                    )
                )
            return staged
    except zipfile.BadZipFile as exc:
        raise DownloadError(f"Arquivo compactado inválido: {archive_path.name}") from exc


def _stage_csv(content: bytes, source_name: str, source_hash: str, destination: Path) -> Path:
    """Cria CSV canônico UTF-8 mantendo bytes e campos de origem em armazenamento local."""
    decoded: str | None = None
    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            decoded = content.decode(encoding)
            break
        except UnicodeDecodeError as exc:
            last_error = exc
    if decoded is None:
        raise DownloadError(f"Encoding não suportado em {source_name}: {last_error}")
    handle = io.StringIO(decoded, newline="")
    sample = handle.read(8192)
    handle.seek(0)
    fallback = False
    try:
        dialect_class = csv.Sniffer().sniff(sample, delimiters=";,\t,")
    except csv.Error:
        dialect_class = csv.excel
        fallback = True
    dialect = dialect_class()
    if fallback:
        dialect.delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(handle, dialect=dialect)
    if not reader.fieldnames:
        raise DownloadError(f"CSV sem cabeçalho: {source_name}")
    try:
        mapping = resolve_columns(reader.fieldnames)
    except (SchemaError, ValueError) as exc:
        raise DownloadError(f"Schema de {source_name} não reconhecido: {exc}") from exc
    output = io.StringIO(newline="")
    fieldnames = [
        "region",
        "state",
        "municipality",
        "product",
        "collection_date",
        "sale_price",
        "unit",
        "source_file",
        "source_row_hash",
        "schema_version",
        "source_payload_json",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    source_filename = Path(source_name).name
    for row in reader:
        raw_row = {str(key): value or "" for key, value in row.items() if key is not None}
        row_payload = json.dumps(raw_row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        row_hash = hashlib.sha256(row_payload.encode("utf-8")).hexdigest()
        canonical_row = {field: raw_row.get(source, "") for field, source in mapping.items()}
        try:
            canonical_row["collection_date"] = parse_collection_date(
                canonical_row["collection_date"]
            ).isoformat()
        except ValueError:
            # Preserve malformed values in staging so the Spark quarantine can count them.
            pass
        writer.writerow(
            canonical_row
            | {
                "source_file": source_filename,
                "source_row_hash": row_hash,
                "schema_version": "1",
                "source_payload_json": row_payload,
            }
        )
    stem = Path(source_name).stem
    path = destination / f"{stem}.{source_hash[:12]}.csv"
    if not path.exists():
        temporary_path = path.with_suffix(path.suffix + ".tmp")
        temporary_path.write_text(output.getvalue(), encoding="utf-8", newline="")
        temporary_path.replace(path)
    return path
