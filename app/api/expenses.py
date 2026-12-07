from fastapi import APIRouter, Depends, Request, Form, File, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from app.core.csrf import configure_templates, verify_csrf
from app.core.ownership import get_owned_account, get_owned_card
from app.db.supabase_client import get_supabase
from app.core.billing_cycle import get_billing_period
from app.core.net_worth import latest_balance_by_owner
from app.core.ocr_processor import process_receipt_image
from app.core.redirects import redirect_with_toast
from app.core.clock import today as get_today
from datetime import date
from typing import Optional
import uuid

router = APIRouter()
templates = configure_templates(Jinja2Templates(directory="app/templates"))

def require_user(request: Request):
    return request.session.get("user")

def validate_expense_amounts(amount: float, tax_amount: float = 0.0) -> Optional[str]:
    if amount <= 0:
        return "El monto debe ser mayor a $0."
    if tax_amount < 0:
        return "El impuesto no puede ser negativo."
    return None

@router.get("/", response_class=HTMLResponse)
async def expenses_list(request: Request):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])

    # Filtros desde query params
    period = request.query_params.get("period", get_today().strftime("%Y-%m"))
    card_id = request.query_params.get("card_id", "")

    query = supabase.table("expenses")\
        .select("*, credit_cards(name), accounts(name)")\
        .eq("user_id", user["id"])\
        .eq("billing_period", period)\
        .order("expense_date", desc=True)

    if card_id:
        query = query.eq("card_id", card_id)

    expenses_res = query.execute()

    cards_res = supabase.table("credit_cards")\
        .select("id, name")\
        .eq("user_id", user["id"])\
        .eq("is_active", True)\
        .execute()

    total = sum(e["amount"] for e in (expenses_res.data or []))

    return templates.TemplateResponse("expenses/list.html", {
        "request": request,
        "user": user,
        "expenses": expenses_res.data or [],
        "cards": cards_res.data or [],
        "current_period": period,
        "selected_card": card_id,
        "total": total,
    })

@router.get("/nuevo", response_class=HTMLResponse)
async def expense_new(request: Request):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])
    cards_res = supabase.table("credit_cards")\
        .select("id, name, cut_day")\
        .eq("user_id", user["id"])\
        .eq("is_active", True)\
        .execute()

    return templates.TemplateResponse("expenses/form.html", {
        "request": request,
        "user": user,
        "cards": cards_res.data or [],
        "expense": None,
        "error": None,
        "today": get_today().isoformat(),
    })

@router.post("/nuevo")
async def expense_create(
    request: Request,
    _csrf: None = Depends(verify_csrf),
    card_id: str = Form(...),
    merchant: str = Form(""),
    amount: float = Form(...),
    tax_amount: float = Form(0.0),
    category: str = Form("Otro"),
    notes: str = Form(""),
    expense_date: str = Form(...),
):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    submitted = {
        "card_id": card_id, "merchant": merchant, "amount": amount,
        "tax_amount": tax_amount, "category": category, "notes": notes,
        "expense_date": expense_date,
    }

    async def rerender(error: str):
        supabase = get_supabase(user["access_token"])
        cards_res = supabase.table("credit_cards")\
            .select("id, name, cut_day")\
            .eq("user_id", user["id"])\
            .eq("is_active", True)\
            .execute()
        return templates.TemplateResponse("expenses/form.html", {
            "request": request, "user": user, "cards": cards_res.data or [],
            "submitted": submitted, "error": error, "today": get_today().isoformat(),
        })

    error = validate_expense_amounts(amount, tax_amount)
    if error:
        return await rerender(error)

    supabase = get_supabase(user["access_token"])

    # Obtener cut_day de la tarjeta
    card = get_owned_card(supabase, user["id"], card_id, "cut_day")
    cut_day = card["cut_day"]
    exp_date = date.fromisoformat(expense_date)
    billing_period = get_billing_period(exp_date, cut_day)

    try:
        supabase.table("expenses").insert({
            "user_id": user["id"],
            "card_id": card_id if card_id else None,
            "merchant": merchant or None,
            "amount": amount,
            "tax_amount": tax_amount,
            "category": category,
            "notes": notes or None,
            "expense_date": expense_date,
            "billing_period": billing_period,
            "source": "manual",
        }).execute()
    except Exception:
        return await rerender("No se pudo guardar el gasto. Intenta de nuevo.")

    return redirect_with_toast("/expenses/", "Gasto guardado")

@router.get("/efectivo/nuevo", response_class=HTMLResponse)
async def cash_expense_new(request: Request):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])
    accounts_res = supabase.table("accounts")\
        .select("id, name")\
        .eq("user_id", user["id"])\
        .eq("is_active", True)\
        .eq("is_liquid", True)\
        .execute()

    return templates.TemplateResponse("expenses/cash_form.html", {
        "request": request,
        "user": user,
        "accounts": accounts_res.data or [],
        "error": None,
        "today": get_today().isoformat(),
    })

@router.post("/efectivo/nuevo")
async def cash_expense_create(
    request: Request,
    _csrf: None = Depends(verify_csrf),
    account_id: str = Form(...),
    merchant: str = Form(""),
    amount: float = Form(...),
    category: str = Form("Otro"),
    notes: str = Form(""),
    expense_date: str = Form(...),
):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    submitted = {
        "account_id": account_id, "merchant": merchant, "amount": amount,
        "category": category, "notes": notes, "expense_date": expense_date,
    }

    async def rerender(error: str):
        supabase = get_supabase(user["access_token"])
        accounts_res = supabase.table("accounts")\
            .select("id, name")\
            .eq("user_id", user["id"])\
            .eq("is_active", True)\
            .eq("is_liquid", True)\
            .execute()
        return templates.TemplateResponse("expenses/cash_form.html", {
            "request": request, "user": user, "accounts": accounts_res.data or [],
            "submitted": submitted, "error": error, "today": get_today().isoformat(),
        })

    error = validate_expense_amounts(amount)
    if error:
        return await rerender(error)

    supabase = get_supabase(user["access_token"])
    account = get_owned_account(supabase, user["id"], account_id, "id, name", active_only=True)

    balances_res = supabase.table("account_balances")\
        .select("account_id, balance, snapshot_date")\
        .eq("user_id", user["id"])\
        .eq("account_id", account_id)\
        .execute()
    current_balance = latest_balance_by_owner(balances_res.data or [], "account_id").get(account_id, 0)
    new_balance = round(current_balance - amount, 2)

    if new_balance < 0:
        return await rerender(
            f"Ese gasto excede el saldo registrado de \"{account['name']}\" (${current_balance:,.2f}). "
            f"Corrige el monto o actualiza el saldo de la cuenta en Patrimonio Neto si ya depositaste más."
        )

    exp_date = date.fromisoformat(expense_date)
    billing_period = exp_date.strftime("%Y-%m")

    try:
        supabase.table("expenses").insert({
            "user_id": user["id"],
            "card_id": None,
            "account_id": account_id,
            "merchant": merchant or None,
            "amount": amount,
            "tax_amount": 0,
            "category": category,
            "notes": notes or None,
            "expense_date": expense_date,
            "billing_period": billing_period,
            "source": "cash",
        }).execute()

        # Refleja el gasto de inmediato en el saldo de la cuenta líquida, para
        # que "Mi Mes Financiero" no dependa de que el usuario actualice el
        # saldo manualmente cada vez.
        supabase.table("account_balances").insert({
            "user_id": user["id"],
            "account_id": account_id,
            "balance": new_balance,
            "snapshot_date": get_today().isoformat(),
        }).execute()
    except Exception:
        return await rerender("No se pudo guardar el gasto. Intenta de nuevo.")

    return redirect_with_toast("/expenses/", "Gasto guardado")

@router.get("/scan", response_class=HTMLResponse)
async def scan_page(request: Request):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])
    cards_res = supabase.table("credit_cards")\
        .select("id, name, cut_day")\
        .eq("user_id", user["id"])\
        .eq("is_active", True)\
        .execute()

    return templates.TemplateResponse("expenses/scan.html", {
        "request": request,
        "user": user,
        "cards": cards_res.data or [],
        "today": get_today().isoformat(),
    })

@router.post("/ocr")
async def process_ocr(
    request: Request,
    _csrf: None = Depends(verify_csrf),
    image: UploadFile = File(...),
):
    user = require_user(request)
    if not user:
        return JSONResponse({"error": "No autorizado"}, status_code=401)

    image_bytes = await image.read()
    result = await process_receipt_image(image_bytes, image.content_type)
    return JSONResponse(result)

@router.post("/scan/guardar")
async def scan_save(
    request: Request,
    _csrf: None = Depends(verify_csrf),
    card_id: str = Form(...),
    merchant: str = Form(""),
    amount: float = Form(...),
    tax_amount: float = Form(0.0),
    category: str = Form("Otro"),
    expense_date: str = Form(...),
    notes: str = Form(""),
):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    if validate_expense_amounts(amount, tax_amount):
        return RedirectResponse("/expenses/scan?error=1", status_code=302)

    supabase = get_supabase(user["access_token"])
    card = get_owned_card(supabase, user["id"], card_id, "cut_day")
    cut_day = card["cut_day"]
    exp_date = date.fromisoformat(expense_date)
    billing_period = get_billing_period(exp_date, cut_day)

    try:
        supabase.table("expenses").insert({
            "user_id": user["id"],
            "card_id": card_id,
            "merchant": merchant or None,
            "amount": amount,
            "tax_amount": tax_amount,
            "category": category,
            "notes": notes or None,
            "expense_date": expense_date,
            "billing_period": billing_period,
            "source": "ocr",
        }).execute()
    except Exception:
        return RedirectResponse("/expenses/scan?error=1", status_code=302)

    return redirect_with_toast("/expenses/", "Gasto guardado")

@router.post("/{expense_id}/eliminar")
async def expense_delete(request: Request, expense_id: str, _csrf: None = Depends(verify_csrf)):
    user = require_user(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    supabase = get_supabase(user["access_token"])
    supabase.table("expenses")\
        .delete()\
        .eq("id", expense_id)\
        .eq("user_id", user["id"])\
        .execute()

    return redirect_with_toast("/expenses/", "Gasto eliminado")
