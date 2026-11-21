from jinja2 import Environment, FileSystemLoader

from app.core.categories import CATEGORY_EMOJI, EXPENSE_CATEGORIES, SUBSCRIPTION_CATEGORIES, category_emoji


def _render(source: str, **ctx) -> str:
    env = Environment(loader=FileSystemLoader("app/templates"), autoescape=True)
    env.globals.update(
        csrf_token=lambda request: "TOKEN",
        EXPENSE_CATEGORIES=EXPENSE_CATEGORIES,
        SUBSCRIPTION_CATEGORIES=SUBSCRIPTION_CATEGORIES,
        CATEGORY_EMOJI=CATEGORY_EMOJI,
    )
    return env.from_string(source).render(**ctx)


PICKER = '{% from "components/molecules/category_picker.html" import category_picker %}'


def test_category_picker_renders_all_expense_categories_with_default_checked():
    html = _render(PICKER + "{{ category_picker() }}")
    for cat, emoji in EXPENSE_CATEGORIES:
        assert f'value="{cat}"' in html
        assert emoji in html
    assert html.count("checked") == 1
    assert 'value="Otro" class="sr-only" checked' in html
    assert "x-data=\"{ selected: 'Otro' }\"" in html


def test_category_picker_selected_and_exclude():
    html = _render(PICKER + '{{ category_picker(selected="Tecnología", exclude=["Inversión"]) }}')
    assert 'value="Inversión"' not in html
    assert 'value="Tecnología" class="sr-only" checked' in html


def test_category_picker_custom_category_list():
    html = _render(PICKER + "{{ category_picker(categories=SUBSCRIPTION_CATEGORIES) }}")
    assert 'value="Carro"' in html
    assert 'value="Inversión"' not in html


def test_button_variants_and_extra_attrs():
    html = _render(
        '{% from "components/atoms/button.html" import button %}'
        '{{ button("Borrar", variant="danger", type="button", full=false, **{"x-on:click": "open = false"}) }}'
    )
    assert 'type="button"' in html
    assert "text-red-400" in html
    assert "w-full" not in html
    assert 'x-on:click="open = false"' in html
    assert "Borrar" in html


def test_input_prefix_and_boolean_attrs():
    html = _render(
        '{% from "components/atoms/input.html" import input %}'
        '{{ input("amount", type="number", prefix="$", step="0.01", required=true, disabled=false) }}'
    )
    assert '<span class="absolute' in html and ">$</span>" in html
    assert 'name="amount"' in html and 'step="0.01"' in html
    assert " required" in html and 'required="' not in html
    assert "disabled" not in html
    assert "value=" not in html


def test_field_label_optional_and_csrf_field():
    html = _render(
        '{% from "components/atoms/label.html" import field_label %}'
        '{% from "components/atoms/csrf.html" import csrf_field %}'
        '{{ field_label("Notas", optional=true) }}{{ csrf_field(request) }}',
        request=object(),
    )
    assert ">Notas <span class=\"text-slate-600\">— opcional</span></label>" in html
    assert '<input type="hidden" name="csrf_token" value="TOKEN">' in html


def test_categories_use_carro_not_transporte():
    names = [name for name, _ in EXPENSE_CATEGORIES + SUBSCRIPTION_CATEGORIES]
    assert "Carro" in names
    assert "Transporte" not in names
    assert category_emoji("Carro") == "🚗"
    assert category_emoji("Transporte") == "📦"
    assert category_emoji(None) == "📦"


def test_category_emoji_global_renders_as_js_object():
    import json

    html = _render("{{ CATEGORY_EMOJI|tojson }}")
    assert json.loads(html) == CATEGORY_EMOJI


def test_all_templates_compile():
    import os
    env = Environment(loader=FileSystemLoader("app/templates"))
    for root, _, files in os.walk("app/templates"):
        for f in files:
            if f.endswith(".html"):
                env.get_template(os.path.relpath(os.path.join(root, f), "app/templates"))
