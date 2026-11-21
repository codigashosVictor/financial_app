"""Catálogo único de categorías de gasto.

Agregar una categoría aquí la muestra en los formularios (category_picker),
en presupuestos y en los mapas de emoji de listas, calendario y reportes.
"""

EXPENSE_CATEGORIES = [
    ("Alimentación", "🍔"),
    ("Mandado", "🛒"),
    ("Carro", "🚗"),
    ("Gasolina", "⛽"),
    ("Entretenimiento", "🎬"),
    ("Salud", "💊"),
    ("Ropa", "👕"),
    ("Tecnología", "💻"),
    ("Hogar", "🏠"),
    ("Café", "☕"),
    ("Educación", "🎓"),
    ("Cita Bby", "💑"),
    ("Vacaciones", "🌴"),
    ("Servicios", "⚡"),
    ("Regalos", "🎁"),
    ("Seguros/Mtto", "🛡️"),
    ("Inversión", "📈"),
    ("Otro", "📦"),
]

CATEGORY_NAMES = [name for name, _ in EXPENSE_CATEGORIES]
CATEGORY_EMOJI = dict(EXPENSE_CATEGORIES)
DEFAULT_EMOJI = "📦"

# Las suscripciones usan un subconjunto corto.
SUBSCRIPTION_CATEGORIES = [
    (name, CATEGORY_EMOJI[name])
    for name in ["Alimentación", "Carro", "Entretenimiento", "Salud", "Ropa", "Tecnología", "Hogar", "Café", "Otro"]
]


def category_emoji(category: str | None) -> str:
    return CATEGORY_EMOJI.get(category or "", DEFAULT_EMOJI)
