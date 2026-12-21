"""Public domain contracts; SQLAlchemy construction is loaded on demand."""

from repositories.contracts import Page, Repositories


def __getattr__(name: str):
    # Importing repositories.contracts must not import SQLAlchemy indirectly.
    if name == "build_repositories":
        from repositories.factory import build_repositories

        return build_repositories
    if name in {"DomainMapper", "DomainRepositoryFacade", "build_domain_repositories"}:
        from repositories import domain_mapping

        return getattr(domain_mapping, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "Page", "Repositories", "build_repositories", "DomainMapper",
    "DomainRepositoryFacade", "build_domain_repositories",
]
