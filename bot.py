"""
bot.py — Bot de Inventario TI

Flujos:
  📦 Ingresar Stock  → Categoría → Producto → Cantidad → Fecha → Confirmar
  📤 Registrar Salida → Producto → Cantidad → Fecha → Usuario → Centro Costo → Observación → Confirmar
  📊 Ver Stock Actual → Muestra resumen
"""

import asyncio
import logging
from datetime import datetime

from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, filters, ContextTypes,
)

from config import TELEGRAM_BOT_TOKEN
from ocr import identificar_producto
from excel_manager import (
    get_categorias, get_productos_por_categoria,
    get_productos_con_stock, get_centros_de_costo,
    get_resumen_stock, ingresar_stock, registrar_salida,
)

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

# ─── Estados ──────────────────────────────────────────────────────────────────
MENU = 0
# Ingreso
ING_CATEGORIA, ING_PRODUCTO, ING_CANTIDAD, ING_FECHA, ING_CONFIRMAR = range(1, 6)
# Salida
SAL_PRODUCTO, SAL_CANTIDAD, SAL_FECHA, SAL_USUARIO, SAL_CENTRO, SAL_OBS, SAL_CONFIRMAR = range(6, 13)

# ─── Helpers ──────────────────────────────────────────────────────────────────

MENU_KB = ReplyKeyboardMarkup(
    [["📦 Ingresar Stock", "📤 Registrar Salida"], ["📊 Ver Stock Actual", "❌ Cancelar"]],
    resize_keyboard=True,
)

def make_kb(items: list, cols: int = 2) -> ReplyKeyboardMarkup:
    rows = [items[i : i + cols] for i in range(0, len(items), cols)]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, one_time_keyboard=True)

def hoy() -> str:
    return datetime.now().strftime("%d/%m/%Y")

def validar_fecha(texto: str) -> bool:
    try:
        datetime.strptime(texto, "%d/%m/%Y")
        return True
    except ValueError:
        return False


# ═══════════════════════════════════════════════════════════════════════════════
# MENU / START
# ═══════════════════════════════════════════════════════════════════════════════

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "👋 ¡Hola! Soy el bot de *Inventario TI*.\n\n"
        "Gestiono el stock de equipos y periféricos.\n"
        "Elige una opción del menú 👇",
        parse_mode="Markdown",
        reply_markup=MENU_KB,
    )
    return MENU

async def volver_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Menú principal:", reply_markup=MENU_KB)
    return MENU

async def cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "🚫 Operación cancelada.",
        reply_markup=MENU_KB,
    )
    return MENU

async def desconocido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Usa el menú para gestionar el inventario 👇",
        reply_markup=MENU_KB,
    )
    return MENU


# ═══════════════════════════════════════════════════════════════════════════════
# VER STOCK
# ═══════════════════════════════════════════════════════════════════════════════

async def ver_stock(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("📊 Cargando inventario...")
    try:
        items = await asyncio.to_thread(get_resumen_stock)
        if not items:
            await msg.edit_text("📭 El inventario está vacío.")
            return MENU

        texto = "📊 *Stock Actual — Inventario TI*\n────────────────────────\n"
        cat_actual = ""
        for item in sorted(items, key=lambda x: (x["categoria"], x["producto"])):
            if item["categoria"] != cat_actual:
                cat_actual = item["categoria"]
                texto += f"\n*{cat_actual}*\n"
            stock = item["stock"]
            icono = "🔴" if stock == 0 else "🟡" if stock <= 2 else "🟢"
            texto += f"  {icono} {item['producto']}: *{item['stock']}* uni\n"

        await msg.edit_text(texto, parse_mode="Markdown")
    except Exception as e:
        logging.error(f"ver_stock: {e}")
        await msg.edit_text("⚠️ Error al cargar el inventario.")
    return MENU


# ═══════════════════════════════════════════════════════════════════════════════
# FLUJO: INGRESO DE STOCK
# ═══════════════════════════════════════════════════════════════════════════════

async def iniciar_ingreso(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["ing"] = {}

    cats = await asyncio.to_thread(get_categorias)
    cats.append("➕ Nueva categoría")
    await update.message.reply_text(
        "📦 *Ingreso de Stock*\n\n"
        "1️⃣ Selecciona la *categoría*\n"
        "_(o envía una foto del producto para identificarlo)_",
        parse_mode="Markdown",
        reply_markup=make_kb(cats),
    )
    return ING_CATEGORIA

# ── Foto de producto (desde cualquier punto del flujo ingreso) ────────────────
async def foto_ingreso(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "ing" not in context.user_data:
        context.user_data["ing"] = {}

    file_id = (
        update.message.photo[-1].file_id
        if update.message.photo
        else update.message.document.file_id
    )
    msg = await update.message.reply_text("📸 Identificando producto con IA... ⏳")

    try:
        detectado = await asyncio.to_thread(identificar_producto, file_id)
        context.user_data["ing"]["producto_foto"] = detectado
        await msg.edit_text(f"✅ Producto detectado: *{detectado}*", parse_mode="Markdown")
    except Exception:
        await msg.edit_text("❌ No pude identificar el producto. Continúa manualmente.")

    # Mostrar categorías
    cats = await asyncio.to_thread(get_categorias)
    cats.append("➕ Nueva categoría")
    await update.message.reply_text(
        "1️⃣ Ahora selecciona la *categoría*:",
        parse_mode="Markdown",
        reply_markup=make_kb(cats),
    )
    return ING_CATEGORIA

# ── Paso 1: Categoría ─────────────────────────────────────────────────────────
async def recibir_categoria(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = update.message.text.strip()
    ing   = context.user_data["ing"]

    # Sub-estado: esperando nombre de nueva categoría
    if ing.get("_esperando_nueva_cat"):
        ing["categoria"] = texto
        ing.pop("_esperando_nueva_cat")
        # Sin productos existentes → directamente a nombre producto
        prods = ["➕ Nuevo producto"]
        if ing.get("producto_foto"):
            prods.insert(0, f"✅ {ing['producto_foto']}")
        await update.message.reply_text(
            "2️⃣ Selecciona o confirma el *producto*:",
            parse_mode="Markdown",
            reply_markup=make_kb(prods),
        )
        return ING_PRODUCTO

    if texto == "➕ Nueva categoría":
        ing["_esperando_nueva_cat"] = True
        await update.message.reply_text(
            "Escribe el nombre de la *nueva categoría*:",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardRemove(),
        )
        return ING_CATEGORIA

    ing["categoria"] = texto
    prods = await asyncio.to_thread(get_productos_por_categoria, texto)
    prods.append("➕ Nuevo producto")
    if ing.get("producto_foto"):
        prods.insert(0, f"✅ {ing['producto_foto']}")

    await update.message.reply_text(
        "2️⃣ Selecciona el *producto*:",
        parse_mode="Markdown",
        reply_markup=make_kb(prods),
    )
    return ING_PRODUCTO

# ── Paso 2: Producto ──────────────────────────────────────────────────────────
async def recibir_producto_ingreso(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = update.message.text.strip()
    ing   = context.user_data["ing"]

    # Sub-estado: esperando nombre de nuevo producto
    if ing.get("_esperando_nuevo_prod"):
        ing["producto"] = texto
        ing.pop("_esperando_nuevo_prod")
    elif texto == "➕ Nuevo producto":
        ing["_esperando_nuevo_prod"] = True
        await update.message.reply_text(
            "Escribe el nombre del *nuevo producto*:",
            parse_mode="Markdown",
            reply_markup=ReplyKeyboardRemove(),
        )
        return ING_PRODUCTO
    elif texto.startswith("✅ "):
        ing["producto"] = texto[2:].strip()
    else:
        ing["producto"] = texto

    await update.message.reply_text(
        "3️⃣ ¿Cuántas unidades ingresas?",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ING_CANTIDAD

# ── Paso 3: Cantidad ──────────────────────────────────────────────────────────
async def recibir_cantidad_ingreso(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        cant = int(update.message.text.strip())
        if cant <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Ingresa un número entero mayor a 0.")
        return ING_CANTIDAD

    context.user_data["ing"]["cantidad"] = cant
    fecha_hoy = hoy()
    await update.message.reply_text(
        f"4️⃣ ¿Fecha de ingreso?\n_(Toca *{fecha_hoy}* para usar hoy)_",
        parse_mode="Markdown",
        reply_markup=make_kb([fecha_hoy, "Otra fecha"], cols=2),
    )
    return ING_FECHA

# ── Paso 4: Fecha ─────────────────────────────────────────────────────────────
async def recibir_fecha_ingreso(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = update.message.text.strip()
    ing   = context.user_data["ing"]

    if texto == "Otra fecha":
        ing["_esperando_fecha"] = True
        await update.message.reply_text(
            "Escribe la fecha (DD/MM/YYYY):",
            reply_markup=ReplyKeyboardRemove(),
        )
        return ING_FECHA

    if not validar_fecha(texto):
        await update.message.reply_text("⚠️ Formato inválido. Usa DD/MM/YYYY")
        return ING_FECHA

    ing["fecha"] = texto

    resumen = (
        f"📦 *Resumen de Ingreso*\n"
        f"──────────────────────\n"
        f"📂 Categoría:   {ing.get('categoria', 'Nueva')}\n"
        f"📦 Producto:    {ing['producto']}\n"
        f"🔢 Cantidad:    {ing['cantidad']} unidades\n"
        f"📅 Fecha:       {ing['fecha']}\n"
        f"──────────────────────\n"
        f"¿Confirmas el ingreso?"
    )
    await update.message.reply_text(
        resumen,
        parse_mode="Markdown",
        reply_markup=make_kb(["✅ SI, confirmar", "❌ NO, cancelar"]),
    )
    return ING_CONFIRMAR

# ── Paso 5: Confirmar ingreso ─────────────────────────────────────────────────
async def confirmar_ingreso(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "SI" in update.message.text.upper():
        ing = context.user_data["ing"]
        await update.message.reply_text(
            "⏳ Guardando en Excel OneDrive...",
            reply_markup=ReplyKeyboardRemove(),
        )
        ok = await asyncio.to_thread(
            ingresar_stock,
            ing.get("categoria", "Sin categoría"),
            ing["producto"],
            ing["cantidad"],
            ing["fecha"],
        )
        if ok:
            await update.message.reply_text(
                f"✅ *Ingreso registrado*\n\n"
                f"📦 {ing['producto']} → +{ing['cantidad']} uni\n"
                f"📅 {ing['fecha']}",
                parse_mode="Markdown",
            )
        else:
            await update.message.reply_text("⚠️ Error al guardar. Intenta nuevamente.")
    else:
        await update.message.reply_text(
            "❌ Ingreso cancelado.",
            reply_markup=ReplyKeyboardRemove(),
        )

    context.user_data.clear()
    await update.message.reply_text("¿Qué más necesitas?", reply_markup=MENU_KB)
    return MENU


# ═══════════════════════════════════════════════════════════════════════════════
# FLUJO: SALIDA DE PRODUCTO
# ═══════════════════════════════════════════════════════════════════════════════

async def iniciar_salida(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data["sal"] = {}

    prods = await asyncio.to_thread(get_productos_con_stock)
    if not prods:
        await update.message.reply_text("⚠️ No hay productos con stock en el inventario.")
        return MENU

    await update.message.reply_text(
        "📤 *Salida de Producto*\n\n"
        "1️⃣ Selecciona el *producto*:",
        parse_mode="Markdown",
        reply_markup=make_kb(prods),
    )
    return SAL_PRODUCTO

# ── Paso 1: Producto ──────────────────────────────────────────────────────────
async def recibir_producto_salida(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = update.message.text.strip()
    # Quitar "(Stock: N)" si viene del menú
    if " (Stock:" in texto:
        texto = texto.split(" (Stock:")[0]
    context.user_data["sal"]["producto"] = texto
    await update.message.reply_text(
        "2️⃣ ¿Cuántas unidades salen?",
        reply_markup=ReplyKeyboardRemove(),
    )
    return SAL_CANTIDAD

# ── Paso 2: Cantidad ──────────────────────────────────────────────────────────
async def recibir_cantidad_salida(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        cant = int(update.message.text.strip())
        if cant <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Ingresa un número entero mayor a 0.")
        return SAL_CANTIDAD

    context.user_data["sal"]["cantidad"] = cant
    fecha_hoy = hoy()
    await update.message.reply_text(
        f"3️⃣ ¿Fecha de salida?\n_(Toca *{fecha_hoy}* para usar hoy)_",
        parse_mode="Markdown",
        reply_markup=make_kb([fecha_hoy, "Otra fecha"], cols=2),
    )
    return SAL_FECHA

# ── Paso 3: Fecha ─────────────────────────────────────────────────────────────
async def recibir_fecha_salida(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = update.message.text.strip()
    if texto == "Otra fecha":
        await update.message.reply_text(
            "Escribe la fecha (DD/MM/YYYY):",
            reply_markup=ReplyKeyboardRemove(),
        )
        return SAL_FECHA

    if not validar_fecha(texto):
        await update.message.reply_text("⚠️ Formato inválido. Usa DD/MM/YYYY")
        return SAL_FECHA

    context.user_data["sal"]["fecha"] = texto
    await update.message.reply_text(
        "4️⃣ ¿*Nombre* del usuario que retira el producto?",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return SAL_USUARIO

# ── Paso 4: Usuario ───────────────────────────────────────────────────────────
async def recibir_usuario(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["sal"]["usuario"] = update.message.text.strip()

    centros = await asyncio.to_thread(get_centros_de_costo)
    await update.message.reply_text(
        "5️⃣ Selecciona el *Centro de Costo*:",
        parse_mode="Markdown",
        reply_markup=make_kb(centros),
    )
    return SAL_CENTRO

# ── Paso 5: Centro de Costo ───────────────────────────────────────────────────
async def recibir_centro(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["sal"]["centro"] = update.message.text.strip()
    await update.message.reply_text(
        "6️⃣ ¿Observación?\n_(Escribe *ninguna* si no aplica)_",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return SAL_OBS

# ── Paso 6: Observación ───────────────────────────────────────────────────────
async def recibir_obs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    sal = context.user_data["sal"]
    obs = update.message.text.strip()
    sal["obs"] = "" if obs.lower() == "ninguna" else obs

    resumen = (
        f"📤 *Resumen de Salida*\n"
        f"──────────────────────────\n"
        f"📦 Producto:         {sal['producto']}\n"
        f"🔢 Cantidad:         {sal['cantidad']} unidades\n"
        f"📅 Fecha:            {sal['fecha']}\n"
        f"👤 Usuario:          {sal['usuario']}\n"
        f"🏦 Centro de Costo:  {sal['centro']}\n"
        f"📝 Observación:      {sal['obs'] or 'Ninguna'}\n"
        f"──────────────────────────\n"
        f"¿Confirmas la salida?"
    )
    await update.message.reply_text(
        resumen,
        parse_mode="Markdown",
        reply_markup=make_kb(["✅ SI, confirmar", "❌ NO, cancelar"]),
    )
    return SAL_CONFIRMAR

# ── Paso 7: Confirmar salida ──────────────────────────────────────────────────
async def confirmar_salida(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "SI" in update.message.text.upper():
        sal = context.user_data["sal"]
        await update.message.reply_text(
            "⏳ Guardando en Excel OneDrive...",
            reply_markup=ReplyKeyboardRemove(),
        )
        ok = await asyncio.to_thread(
            registrar_salida,
            sal["fecha"],
            sal["producto"],
            sal["cantidad"],
            sal["usuario"],
            sal["centro"],
            sal.get("obs", ""),
        )
        if ok:
            await update.message.reply_text(
                f"✅ *Salida registrada*\n\n"
                f"📤 {sal['producto']} → -{sal['cantidad']} uni\n"
                f"👤 {sal['usuario']} | 🏦 {sal['centro']}",
                parse_mode="Markdown",
            )
        else:
            await update.message.reply_text("⚠️ Error al guardar. Intenta nuevamente.")
    else:
        await update.message.reply_text(
            "❌ Salida cancelada.",
            reply_markup=ReplyKeyboardRemove(),
        )

    context.user_data.clear()
    await update.message.reply_text("¿Qué más necesitas?", reply_markup=MENU_KB)
    return MENU


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CommandHandler("menu", volver_menu),
        ],
        states={
            MENU: [
                MessageHandler(filters.Regex("^📦 Ingresar Stock$"), iniciar_ingreso),
                MessageHandler(filters.Regex("^📤 Registrar Salida$"), iniciar_salida),
                MessageHandler(filters.Regex("^📊 Ver Stock Actual$"), ver_stock),
                MessageHandler(filters.Regex("^❌ Cancelar$"), cancelar),
                MessageHandler(filters.PHOTO | filters.Document.IMAGE, foto_ingreso),
                MessageHandler(filters.TEXT & ~filters.COMMAND, desconocido),
            ],
            # ── Ingreso ──────────────────────────────────────────────────────
            ING_CATEGORIA: [
                MessageHandler(filters.PHOTO | filters.Document.IMAGE, foto_ingreso),
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_categoria),
                
            ],
            ING_PRODUCTO: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_producto_ingreso),
            ],
            ING_CANTIDAD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_cantidad_ingreso),
            ],
            ING_FECHA: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_fecha_ingreso),
            ],
            ING_CONFIRMAR: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirmar_ingreso),
            ],
            # ── Salida ───────────────────────────────────────────────────────
            SAL_PRODUCTO: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_producto_salida),
            ],
            SAL_CANTIDAD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_cantidad_salida),
            ],
            SAL_FECHA: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_fecha_salida),
            ],
            SAL_USUARIO: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_usuario),
            ],
            SAL_CENTRO: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_centro),
            ],
            SAL_OBS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_obs),
            ],
            SAL_CONFIRMAR: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirmar_salida),
            ],
        },
        fallbacks=[
            CommandHandler("cancelar", cancelar),
            CommandHandler("menu", volver_menu),
        ],
        allow_reentry=True,
    )

    app.add_handler(conv)
    print("🤖 Bot Inventario TI iniciado. Ctrl+C para detener.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
