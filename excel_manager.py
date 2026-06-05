"""
excel_manager.py — Gestión del Excel de Inventario TI en OneDrive personal.

Hojas del Excel:
  - "Centro de costo"  → CENTRO_COSTOS | FAENA
  - "INVENTARIO"       → CATEGORÍA | PRODUCTO | STOCK | STOCK INGRESADO [fecha]...
  - "SALIDA PRODUCTOS" → Fecha | Producto | Cantidad | Usuario | Centro de Costo | Observación
"""

import io
import logging
import os
import requests
import msal
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from config import (
    AZURE_CLIENT_ID, AZURE_CLIENT_SECRET,
    AZURE_TENANT_ID, ONEDRIVE_FILE_PATH
)

log = logging.getLogger(__name__)

SHEET_CENTROS    = "Centro de costo"
SHEET_INVENTARIO = "INVENTARIO"
SHEET_SALIDA     = "SALIDA PRODUCTOS"

TOKEN_CACHE_FILE = "token_cache.json"
SCOPES = ["https://graph.microsoft.com/Files.ReadWrite"]


# ═══════════════════════════════════════════════════════════════════════════════
# AUTENTICACIÓN
# ═══════════════════════════════════════════════════════════════════════════════

def _get_app():
    cache = msal.SerializableTokenCache()
    if os.path.exists(TOKEN_CACHE_FILE):
        cache.deserialize(open(TOKEN_CACHE_FILE).read())
    app = msal.PublicClientApplication(
        client_id=AZURE_CLIENT_ID,
        authority=f"https://login.microsoftonline.com/{AZURE_TENANT_ID}",
        token_cache=cache,
    )
    return app, cache

def _guardar_cache(cache):
    if cache.has_state_changed:
        with open(TOKEN_CACHE_FILE, "w") as f:
            f.write(cache.serialize())

def get_access_token() -> str:
    app, cache = _get_app()

    accounts = app.get_accounts()
    if accounts:
        result = app.acquire_token_silent(SCOPES, account=accounts[0])
        if result and "access_token" in result:
            _guardar_cache(cache)
            return result["access_token"]

    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        raise Exception(f"Error flujo: {flow.get('error_description')}")

    print("\n" + "=" * 55)
    print("🔐 AUTENTICACIÓN ONEDRIVE REQUERIDA")
    print(f"   1. Abre: {flow['verification_uri']}")
    print(f"   2. Ingresa el código: {flow['user_code']}")
    print("=" * 55 + "\n")

    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        raise Exception(f"Autenticación fallida: {result.get('error_description')}")

    _guardar_cache(cache)
    return result["access_token"]

def _headers():
    return {"Authorization": f"Bearer {get_access_token()}"}


# ═══════════════════════════════════════════════════════════════════════════════
# OPERACIONES EXCEL ↔ ONEDRIVE
# ═══════════════════════════════════════════════════════════════════════════════

def _descargar_excel() -> openpyxl.Workbook:
    url = f"https://graph.microsoft.com/v1.0/me/drive/root:{ONEDRIVE_FILE_PATH}:/content"
    r = requests.get(url, headers=_headers(), timeout=30)
    if r.status_code == 404:
        log.info("Archivo no encontrado. Creando nuevo Excel...")
        return _crear_excel_nuevo()
    r.raise_for_status()
    return openpyxl.load_workbook(io.BytesIO(r.content))

def _subir_excel(wb: openpyxl.Workbook):
    headers = _headers()
    headers["Content-Type"] = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    url = f"https://graph.microsoft.com/v1.0/me/drive/root:{ONEDRIVE_FILE_PATH}:/content"
    r = requests.put(url, headers=headers, data=buf.read(), timeout=30)
    r.raise_for_status()

def _crear_excel_nuevo() -> openpyxl.Workbook:
    wb = openpyxl.Workbook()

    # Hoja 1: Centro de costo
    ws_c = wb.active
    ws_c.title = SHEET_CENTROS
    for col, val in enumerate(["CENTRO_COSTOS", "FAENA"], start=1):
        c = ws_c.cell(row=1, column=col, value=val)
        _estilo_header(c, "1F4E79")
    ws_c.column_dimensions["A"].width = 18
    ws_c.column_dimensions["B"].width = 45

    # Hoja 2: INVENTARIO
    ws_i = wb.create_sheet(SHEET_INVENTARIO)
    for col, val in enumerate(["CATEGORÍA", "PRODUCTO", "STOCK"], start=1):
        c = ws_i.cell(row=1, column=col, value=val)
        _estilo_header(c, "1F4E79")
    ws_i.column_dimensions["A"].width = 22
    ws_i.column_dimensions["B"].width = 38
    ws_i.column_dimensions["C"].width = 10

    # Hoja 3: SALIDA PRODUCTOS
    ws_s = wb.create_sheet(SHEET_SALIDA)
    headers_salida = ["Fecha", "Producto", "Cantidad", "Usuario", "Centro de Costo", "Observación"]
    anchos_salida  = [14, 38, 12, 25, 30, 35]
    for col, (val, w) in enumerate(zip(headers_salida, anchos_salida), start=1):
        c = ws_s.cell(row=1, column=col, value=val)
        _estilo_header(c, "1F4E79")
        ws_s.column_dimensions[openpyxl.utils.get_column_letter(col)].width = w

    return wb

def _estilo_header(cell, color: str):
    cell.font      = Font(bold=True, color="FFFFFF")
    cell.fill      = PatternFill(fill_type="solid", fgColor=color)
    cell.alignment = Alignment(horizontal="center", vertical="center")

def _ultima_fila_datos(ws) -> int:
    for r in range(ws.max_row, 0, -1):
        if ws.cell(row=r, column=1).value is not None:
            return r + 1
    return 2


# ═══════════════════════════════════════════════════════════════════════════════
# LECTURAS
# ═══════════════════════════════════════════════════════════════════════════════

def get_categorias() -> list:
    wb = _descargar_excel()
    ws = wb[SHEET_INVENTARIO]
    cats = set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0]:
            cats.add(str(row[0]))
    return sorted(list(cats))

def get_productos_por_categoria(categoria: str) -> list:
    wb = _descargar_excel()
    ws = wb[SHEET_INVENTARIO]
    prods = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] and str(row[0]) == categoria and row[1]:
            prods.append(str(row[1]))
    return prods

def get_productos_con_stock() -> list:
    wb = _descargar_excel()
    ws = wb[SHEET_INVENTARIO]
    prods = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[1]:
            stock = int(row[2] or 0)
            prods.append(f"{row[1]} (Stock: {stock})")
    return prods

def get_centros_de_costo() -> list:
    wb = _descargar_excel()
    ws = wb[SHEET_CENTROS]
    centros = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0]:
            centros.append(str(row[0]))
    return centros

def get_resumen_stock() -> list:
    wb = _descargar_excel()
    ws = wb[SHEET_INVENTARIO]
    items = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[1]:
            items.append({
                "categoria": str(row[0] or ""),
                "producto":  str(row[1]),
                "stock":     int(row[2] or 0),
            })
    return items


# ═══════════════════════════════════════════════════════════════════════════════
# ESCRITURAS
# ═══════════════════════════════════════════════════════════════════════════════

def ingresar_stock(categoria: str, producto: str, cantidad: int, fecha_str: str) -> bool:
    try:
        wb = _descargar_excel()
        ws = wb[SHEET_INVENTARIO]

        # Buscar fila del producto
        fila_producto = None
        for row in ws.iter_rows(min_row=2):
            if row[1].value and str(row[1].value).strip().lower() == producto.strip().lower():
                fila_producto = row[1].row
                break

        # Buscar o crear columna STOCK INGRESADO [fecha]
        encabezado_buscado = f"STOCK INGRESADO {fecha_str}"
        col_fecha = None
        for cell in ws[1]:
            if cell.value and str(cell.value).strip() == encabezado_buscado:
                col_fecha = cell.column
                break

        if col_fecha is None:
            col_fecha = ws.max_column + 1
            nueva_cab = ws.cell(row=1, column=col_fecha, value=encabezado_buscado)
            _estilo_header(nueva_cab, "2E75B6")
            ws.column_dimensions[openpyxl.utils.get_column_letter(col_fecha)].width = 26

        if fila_producto:
            stock_actual = ws.cell(row=fila_producto, column=3).value or 0
            ws.cell(row=fila_producto, column=3, value=int(stock_actual) + cantidad)
            ws.cell(row=fila_producto, column=col_fecha, value=cantidad)
        else:
            nueva_fila = ws.max_row + 1
            ws.cell(row=nueva_fila, column=1, value=categoria)
            ws.cell(row=nueva_fila, column=2, value=producto)
            ws.cell(row=nueva_fila, column=3, value=cantidad)
            ws.cell(row=nueva_fila, column=col_fecha, value=cantidad)

        _subir_excel(wb)
        return True

    except Exception as e:
        log.error(f"[ingresar_stock] {e}")
        return False


def registrar_salida(fecha: str, producto: str, cantidad: int,
                     usuario: str, centro_costo: str, observacion: str) -> bool:
    try:
        wb = _descargar_excel()

        # Agregar fila en SALIDA PRODUCTOS
        ws_s   = wb[SHEET_SALIDA]
        next_r = _ultima_fila_datos(ws_s)
        for col, val in enumerate([fecha, producto, cantidad, usuario, centro_costo, observacion], start=1):
            ws_s.cell(row=next_r, column=col, value=val)

        # Descontar stock en INVENTARIO
        ws_i = wb[SHEET_INVENTARIO]
        for row in ws_i.iter_rows(min_row=2):
            if row[1].value and str(row[1].value).strip().lower() == producto.strip().lower():
                stock_actual = row[2].value or 0
                row[2].value = max(0, int(stock_actual) - cantidad)
                break

        _subir_excel(wb)
        return True

    except Exception as e:
        log.error(f"[registrar_salida] {e}")
        return False