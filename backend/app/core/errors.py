class DomainError(Exception):
    """A safe, actionable error. Never include a credential or raw DB exception."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def missing() -> DomainError:
    return DomainError("not_found", "Запись не найдена", 404)


def forbidden() -> DomainError:
    return DomainError("forbidden", "Недостаточно прав для этого действия", 403)


def unauthorized() -> DomainError:
    return DomainError("unauthorized", "Войдите в систему", 401)


def conflict(message: str) -> DomainError:
    return DomainError("conflict", message, 409)


def check_version(current: int, expected: int) -> None:
    if current != expected:
        raise DomainError("stale_version", "Запись уже изменена. Обновите страницу", 409)
