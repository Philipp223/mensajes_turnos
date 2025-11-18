import streamlit as st
from supabase import create_client
import os
from dotenv import load_dotenv
from datetime import datetime, timezone, timedelta
import requests


# --- Load environment variables ---
load_dotenv()
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# --- Telegram bot credentials ---
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
# CHAT_ID = os.getenv("CHAT_ID")


def format_local_date(iso_str, tz_offset=-5):
    """
    Convert an ISO timestamp (e.g. '2025-11-14T20:31:24.922697+00:00')
    into a local time string (e.g. '14 Nov 2025 – 15:31').

    Default timezone offset: UTC-5 (Colombia).
    """
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        local_dt = dt.astimezone(timezone(timedelta(hours=tz_offset)))
        return local_dt.strftime("%d %b %Y – %H:%M")
    except Exception:
        return iso_str

def send_telegram_message(CHAT_ID, message_text):
    TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
    if not TELEGRAM_TOKEN:
        st.error("Missing TELEGRAM_TOKEN in environment.")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message_text, "parse_mode": "Markdown"}

    try:
        r = requests.post(url, json=payload)
        if r.status_code != 200:
            st.warning(f"Telegram error {r.status_code}: {r.text}")
    except Exception as e:
        st.error(f"Telegram send failed: {e}")


st.title("Mensajes de Turnos")

# --- Cached functions for performance ---
@st.cache_data
def get_trabajadores():
    resp = supabase.table("trabajadores").select("Nombre, Area, Chat_id").execute()
    return resp.data or []



@st.cache_data
def get_ultimo_mensaje(area):
    if isinstance(area, str):
        areas = [area]
    elif isinstance(area, list):
        areas = area
    else:
        st.error(f"Unexpected Area type: {type(area)}")
        return None

    trabajadores_area = supabase.table("trabajadores").select("Nombre, Area").execute()

    nombres = []
    for t in trabajadores_area.data or []:
        worker_areas = t.get("Area")
        if isinstance(worker_areas, str):
            worker_areas = [worker_areas]
        if any(a in worker_areas for a in areas):
            nombres.append(t["Nombre"])

    if not nombres:
        return None

    latest_resp = (
        supabase.table("mensajes_turnos")
        .select("*")
        .in_("Nombre", nombres)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if not latest_resp.data:
        return None

    latest_msg = latest_resp.data[0]
    created_at = latest_msg.get("created_at")
    if not created_at:
        return [latest_msg]
    msg_date = datetime.fromisoformat(created_at.replace("Z", "+00:00")).date()

    all_resp = (
        supabase.table("mensajes_turnos")
        .select("*")
        .in_("Nombre", nombres)
        .order("created_at", desc=True)
        .execute()
    )

    same_day_msgs = []
    for m in all_resp.data or []:
        ts = m.get("created_at")
        if not ts:
            continue
        try:
            if datetime.fromisoformat(ts.replace("Z", "+00:00")).date() == msg_date:
                same_day_msgs.append(m)
        except Exception:
            continue

    return same_day_msgs

# --- UI ---
trabajadores = get_trabajadores()

# Dropdown names
nombres = ["— Selecciona trabajador —"] + [t["Nombre"] for t in trabajadores]

# User selects a name
nombre = st.selectbox("Selecciona tu nombre:", nombres)

# Find the matching worker dictionary
trabajador = next((t for t in trabajadores if t["Nombre"] == nombre), None)

# Get Chat ID safely
if trabajador:
    CHAT_ID = trabajador.get("Chat_id")
    st.write("CHAT_ID:", CHAT_ID)
else:
    CHAT_ID = None

submitted = False

accion = None
if "accion" not in st.session_state:
    st.session_state.accion = None

col1, col2 = st.columns(2)
with col1:
    if st.button("✨ Entrada"):
        st.session_state.accion = "Entrada"
with col2:
    if st.button("📤 Salida"):
        st.session_state.accion = "Salida"
accion = st.session_state.accion


if accion == "Entrada":
    trabajador = next((t for t in trabajadores if t["Nombre"] == nombre), None)
    if not trabajador:
        st.error("No se encontró el trabajador seleccionado.")
    else:
        area = trabajador["Area"]
        mensajes = get_ultimo_mensaje(area)  # ✅ now defined

        if mensajes:
            st.subheader(f"Mensajes del área ({len(mensajes)}) del último día registrado:")
            # Combined Telegram message (same content for all mensajes)
            full_message = f"👋 Hola {nombre}!\n"
            full_message += f"Aquí están los mensajes previos de tu área: *{area}*\n\n"

            for msg in mensajes:
                created_str = format_local_date(msg.get("created_at"))

                # --- Define ONE block of text (used for both Streamlit & Telegram) ---
                message_block = f"""
                👋 Hola {nombre}!
                Aquí están los mensajes previos de tu área ({area}):
                **De:** {msg['Nombre']}  
                **Prioridad para hacer:** {msg.get('Prep', '—')}  
                **Tener en cuenta:** {msg.get('Tener_en_cuenta', '—')}  
                **Agotado en Menú:** {msg.get('Agotado', '—')}  
                **📋 Comentario general:** {msg.get('Comentario', '—')}  
                **Fecha:** {created_str}  
                ---
                """
                # --- 1) Show in Streamlit ---
                st.markdown(message_block)
                # --- 2) Add same text to Telegram message ---
                # Convert to Telegram-friendly formatting (Markdown → plain Markdown)
                telegram_block = message_block.replace("**", "*")  
                full_message += telegram_block + "\n"
            # Sends Telegram message
            CHAT_ID = trabajador.get("Chat_id")
            if CHAT_ID:
                send_telegram_message(CHAT_ID, full_message)
            else:
                    st.info("⚠️ Este trabajador no tiene Chat_id registrado.")
        else:
            st.warning("No hay mensajes previos de esta área.")

elif accion == "Salida":
    with st.form("salida_form"):
        prep = st.text_input("Prep *")
        tener = st.text_input("Tener en cuenta")
        agotado = st.text_input("Agotado en Menú")
        comentario = st.text_area("Comentario")
        submitted = st.form_submit_button("Guardar salida")
        if submitted:
            # st.write("DEBUG - submitted =", submitted)
            # st.write("DEBUG - accion:", accion)
            if not prep:
                st.error("⚠️ Todos los campos son obligatorios. Por favor complétalos.")
                st.stop()   # ⛔ stop execution inside the form

        # If everything is OK → continue
            data = {
                "Nombre": nombre,
                "Prep": prep,
                "Tener_en_cuenta": tener,
                "Agotado": agotado,
                "Comentario": comentario
            }
            try:
                supabase.table("mensajes_turnos").insert(data).execute()
                st.success(f"Salida guardada para {nombre}")
                st.cache_data.clear()
            except Exception as e:
                st.error(f"Error al guardar: {e}")

st.markdown("<hr style='border:2px solid #444;'>", unsafe_allow_html=True)

st.title("Menjase instantáneo")

# Load workers
trabajadores = get_trabajadores()

# Select workers
worker_names = [t["Nombre"] for t in trabajadores]

selected_workers = st.multiselect(
    "Mensaje general para:",
    worker_names
)

# Enter general message
mensaje = f"{st.text_area('Mensaje general:')}{"-- enviado a "}{selected_workers}"

# Send
if st.button("📤 Enviar mensaje"):
    if not selected_workers:
        st.warning("Selecciona al menos un trabajador.")
    elif not mensaje.strip():
        st.warning("Escribe un mensaje.")
    else:
        data = {
                "Nombre": nombre,
                "Comentario": mensaje
                }
        try:
            supabase.table("mensajes_turnos").insert(data).execute()
            st.success(f"Mensaje general guardado para {nombre}")
            st.cache_data.clear()
        except Exception as e:
                st.error(f"Error al guardar: {e}")
        for t in trabajadores:
            if t["Nombre"] in selected_workers:
                chat_id = t.get("Chat_id")
                if chat_id:
                    send_telegram_message(chat_id, mensaje)

                else:
                    st.error(f"⚠️ {t['Nombre']} no tiene un Chat_id registrado.")

        st.success("Mensaje enviado.")
