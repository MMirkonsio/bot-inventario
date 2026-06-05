# 🤖 Bot Inventario TI — Guía de Configuración

## Estructura del Excel (se crea automáticamente si no existe)

```
inventario_ti.xlsx
├── Centro de costo   → CENTRO_COSTOS | FAENA
├── INVENTARIO        → CATEGORÍA | PRODUCTO | STOCK | STOCK INGRESADO [fecha]...
└── SALIDA PRODUCTOS  → Fecha | Producto | Cantidad | Usuario | Centro de Costo | Observación
```

⚠️ Si ya tienes el Excel con datos, sube el archivo a OneDrive en la ruta
   configurada en ONEDRIVE_FILE_PATH y el bot lo leerá tal cual.

---

## PASO 1 — Crear el bot en Telegram (5 min)

1. Abre Telegram → busca **@BotFather**
2. Escribe: `/newbot`
3. Nombre del bot: `Inventario TI`
4. Username: `inventario_ti_tuempresa_bot`
5. Copia el token → **TELEGRAM_BOT_TOKEN**

---

## PASO 2 — Registrar app en Azure (15 min)

1. Ir a https://portal.azure.com
   (usa la cuenta Microsoft personal donde está tu OneDrive)

2. Buscar **"Registros de aplicaciones"** → Nueva

3. Configurar:
   - Nombre: `bot-inventario-ti`
   - Tipos de cuenta: **"Cuentas de Microsoft personales únicamente"**
   - Registrar

4. Copiar:
   - **Application (client) ID** → `AZURE_CLIENT_ID`
   - En `AZURE_TENANT_ID` escribe literalmente: `consumers`

5. **Certificados y secretos** → Nuevo secreto:
   - Descripción: `bot-inventario`
   - Expiración: 24 meses
   - ⚠️ Copiar el VALOR inmediatamente → `AZURE_CLIENT_SECRET`

6. **Permisos de API** → Agregar → Microsoft Graph → **Permisos delegados**:
   - ✅ `Files.ReadWrite`
   - ✅ `offline_access`
   - Clic en "Agregar permisos"

---

## PASO 3 — Instalar el bot

```bash
# Crear entorno virtual
python -m venv venv
source venv/bin/activate        # Mac/Linux
venv\Scripts\activate           # Windows

# Instalar dependencias
pip install -r requirements.txt

# Copiar y editar configuración
cp .env.example .env
```

Editar `.env`:
```
TELEGRAM_BOT_TOKEN=7xxxxxxxxx:AAxxxxxxxxxxxx
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxx
AZURE_CLIENT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
AZURE_CLIENT_SECRET=tu-secreto-aqui
AZURE_TENANT_ID=consumers
ONEDRIVE_FILE_PATH=/Inventario TI/inventario_ti.xlsx
```

---

## PASO 4 — Primera autenticación OneDrive (solo una vez)

```bash
python bot.py
```

Al arrancar verás en consola:
```
===========================================================
🔐 AUTENTICACIÓN ONEDRIVE REQUERIDA
   1. Abre: https://microsoft.com/devicelogin
   2. Ingresa el código: XXXX-XXXX
===========================================================
```

- Abre la URL → ingresa el código → inicia sesión con tu cuenta Microsoft
- ✅ El token se guarda en `token_cache.json` y se renueva automático

---

## PASO 5 — Usar el bot

### 📦 Ingresar Stock
```
Bot: Menú principal
Tú:  📦 Ingresar Stock
Bot: Selecciona categoría [Periférico] [Monitor] [Impresora]...
Tú:  Periférico
Bot: Selecciona producto [Mouse Logitech G305] [Teclado...] [➕ Nuevo]
Tú:  Mouse Inalámbrico Logitech G305
Bot: ¿Cuántas unidades?
Tú:  5
Bot: ¿Fecha? [05/06/2026] [Otra fecha]
Tú:  05/06/2026
Bot: ── Resumen ──
     Categoría: Periférico
     Producto: Mouse Inalámbrico Logitech G305
     Cantidad: 5 unidades
     Fecha: 05/06/2026
     ¿Confirmas?
Tú:  ✅ SI, confirmar
Bot: ✅ Ingreso registrado → +5 unidades
```

### Con foto del producto:
```
Tú:  [envía foto del producto]
Bot: ✅ Producto detectado: Mouse Inalámbrico Logitech G305
     Selecciona la categoría...
```

### 📤 Registrar Salida
```
Bot: Selecciona producto [Mouse (Stock: 5)] [Monitor (Stock: 3)]...
Tú:  Mouse Inalámbrico Logitech G305 (Stock: 5)
Bot: ¿Cuántas unidades?
Tú:  1
Bot: ¿Fecha? → ¿Usuario? → ¿Centro de Costo? [01-01-06] [GERENCIA]...
Bot: ── Resumen ── ¿Confirmas?
Tú:  ✅ SI, confirmar
Bot: ✅ Salida registrada → -1 unidades
```

### 📊 Ver Stock
```
Tú:  📊 Ver Stock Actual
Bot: 📊 Stock Actual — Inventario TI
     Periférico
       🟢 Mouse Logitech G305: 4 uds
       🟡 Teclado Slim: 2 uds
     Monitor
       🔴 Monitor 24 Pulgadas: 0 uds
```

---

## Comandos disponibles
| Comando | Acción |
|---|---|
| `/start` | Iniciar bot y ver menú |
| `/menu` | Volver al menú principal |
| `/cancelar` | Cancelar operación actual |

---

## Correr en producción (24/7)

**Opción A — Railway (recomendado)**
1. Subir a GitHub (sin `.env` ni `token_cache.json`)
2. railway.app → New Project → desde GitHub
3. Agregar variables de `.env` en Railway
4. ⚠️ Autenticar OneDrive localmente primero y subir `token_cache.json` manualmente

**Opción B — VPS Linux**
```bash
nohup python bot.py > bot.log 2>&1 &
```

---

## Solución de problemas

| Error | Solución |
|---|---|
| "Error de autenticación Azure" | Verificar que `AZURE_TENANT_ID=consumers` y permisos sean *delegados* |
| "No hay productos con stock" | El inventario está vacío — agrega productos primero |
| "Error al guardar" | Revisar conexión OneDrive, verificar que el token no expiró |
| Bot no responde | Verificar `TELEGRAM_BOT_TOKEN` y que `python bot.py` esté corriendo |
