from fastapi import APIRouter, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.core.csrf import configure_templates, verify_csrf
from app.core.ownership import get_owned_card
from app.core.redirects import redirect_with_toast
from app.db.supabase_client import get_supabase
from typing import Optional

router = APIRouter()
templates = configure_templates(Jinja2Templates(directory="app/templates"))

def require_user(request: Request):
    return request.session.get("user")

def validate_card_days(cut_day: int, payment_due_day: int) -> Optional[str]:
    if not (1 <= cut_day <= 31):
        return "El día de corte debe estar entre 1 y 31."
    if not (1 <= payment_due_day <= 31):
        return "El día límite de pago debe estar entre 1 y 31."
    return None

@router.get("/", response_class=HTMLResponse)
async def cards_list(request: Request):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])
    res = supabase.table("credit_cards")\
        .select("*")\
        .eq("user_id", user["id"])\
        .eq("is_active", True)\
        .order("created_at", desc=False)\
        .execute()

    return templates.TemplateResponse("cards/list.html", {
        "request": request,
        "user": user,
        "cards": res.data or []
    })

@router.get("/nuevo", response_class=HTMLResponse)
async def card_new(request: Request):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)
    return templates.TemplateResponse("cards/form.html", {
        "request": request, "user": user, "card": None, "error": None
    })

@router.post("/nuevo")
async def card_create(
    request: Request,
    _csrf: None = Depends(verify_csrf),
    name: str = Form(...),
    cut_day: int = Form(...),
    payment_due_day: int = Form(...),
    credit_limit: Optional[float] = Form(None)
):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    submitted = {
        "name": name, "cut_day": cut_day,
        "payment_due_day": payment_due_day, "credit_limit": credit_limit,
    }

    error = validate_card_days(cut_day, payment_due_day)
    if error:
        return templates.TemplateResponse("cards/form.html", {
            "request": request, "user": user, "card": submitted, "error": error
        })

    try:
        supabase = get_supabase(user["access_token"])
        supabase.table("credit_cards").insert({
            "user_id": user["id"],
            **submitted,
        }).execute()
        return redirect_with_toast("/cards/", "Tarjeta creada")
    except Exception:
        return templates.TemplateResponse("cards/form.html", {
            "request": request, "user": user, "card": submitted,
            "error": "No se pudo guardar la tarjeta. Intenta de nuevo."
        })

@router.get("/{card_id}/editar", response_class=HTMLResponse)
async def card_edit(request: Request, card_id: str):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])
    card = get_owned_card(supabase, user["id"], card_id)

    return templates.TemplateResponse("cards/form.html", {
        "request": request, "user": user, "card": card, "error": None
    })

@router.post("/{card_id}/editar")
async def card_update(
    request: Request, card_id: str,
    _csrf: None = Depends(verify_csrf),
    name: str = Form(...),
    cut_day: int = Form(...),
    payment_due_day: int = Form(...),
    credit_limit: Optional[float] = Form(None)
):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    submitted = {
        "id": card_id, "name": name, "cut_day": cut_day,
        "payment_due_day": payment_due_day, "credit_limit": credit_limit,
    }

    error = validate_card_days(cut_day, payment_due_day)
    if error:
        return templates.TemplateResponse("cards/form.html", {
            "request": request, "user": user, "card": submitted, "error": error
        })

    try:
        supabase = get_supabase(user["access_token"])
        supabase.table("credit_cards").update({
            "name": name, "cut_day": cut_day,
            "payment_due_day": payment_due_day, "credit_limit": credit_limit,
        }).eq("id", card_id).eq("user_id", user["id"]).execute()
        return redirect_with_toast("/cards/", "Tarjeta actualizada")
    except Exception:
        return templates.TemplateResponse("cards/form.html", {
            "request": request, "user": user, "card": submitted,
            "error": "No se pudieron guardar los cambios. Intenta de nuevo."
        })

@router.post("/{card_id}/eliminar")
async def card_delete(request: Request, card_id: str, _csrf: None = Depends(verify_csrf)):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])
    supabase.table("credit_cards")\
        .update({"is_active": False})\
        .eq("id", card_id).eq("user_id", user["id"]).execute()

    return redirect_with_toast("/cards/", "Tarjeta eliminada")
