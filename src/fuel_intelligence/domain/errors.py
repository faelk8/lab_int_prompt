"""Erros explícitos da aplicação."""


class FuelIntelligenceError(Exception):
    """Erro base para falhas esperadas do domínio da aplicação."""


class CatalogError(FuelIntelligenceError):
    """A página pública não pôde ser interpretada como catálogo de arquivos."""


class DownloadError(FuelIntelligenceError):
    """Um arquivo público não pôde ser baixado após as tentativas configuradas."""


class SchemaError(FuelIntelligenceError):
    """Um arquivo não contém as colunas mínimas para produzir observações."""
