from urllib.parse import quote
from fastapi.responses import RedirectResponse


def redirect_with_toast(url: str, message: str) -> RedirectResponse:
    """Redirige a `url` agregando ?toast=mensaje (o &toast= si ya trae query),
    para que base.html muestre un Toast de éxito tras el post-redirect-get."""
    separator = "&" if "?" in url else "?"
    return RedirectResponse(f"{url}{separator}toast={quote(message)}", status_code=302)
