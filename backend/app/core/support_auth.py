import hmac

from fastapi import Header, HTTPException, status

from .config import get_settings


def exigir_chave_suporte(
    x_support_key: str | None = Header(default=None),
) -> None:
    expected = get_settings().support_api_key
    if len(expected) < 32 or expected.lower().startswith(
        ("replace_", "change_me", "your_")
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Acesso interno não configurado",
        )
    if not x_support_key or not hmac.compare_digest(x_support_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acesso não autorizado",
        )
