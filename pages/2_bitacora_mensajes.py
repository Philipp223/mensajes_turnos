import streamlit as st
from supabase import create_client
import os
from dotenv import load_dotenv
from datetime import datetime, timezone, timedelta



# --- Load environment variables ---
load_dotenv()
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

st.title("Bitacora de Mensajes turnos")

@st.cache_data
def load_mensajes():
    """
    Fetch all rows from the 'asistencia' table.
    Returns a list of dicts that Streamlit can display.
    """
    try:
        # If you have a 'created_at' column and want newest first, you can add:
        # response = supabase.table("asistencia").select("*").order("created_at", desc=True).execute()
        columns = ["Nombre", "Prep", "Tener_en_cuenta", "Agotado", "Comentario", "created_at"]
        response = supabase.table("mensajes_turnos").select(",".join(columns)).execute()
    except Exception as e:
        # Technical problem (network, wrong URL, etc.)
        st.error(f"Error consultando Supabase: {e}")
        return []

    # If supabase-py returns an error field, handle it safely
    error = getattr(response, "error", None)
    if error:
        st.error(f"Supabase error: {error}")
        return []

    data = response.data or []
    return data

# --- Load and display data ---
bitacora_mensajes = load_mensajes()

if not bitacora_mensajes:
    st.info("No hay registros en la tabla 'mensajes_turnos'.")
else:
    st.subheader("Bitacora de Mensajes de Turnos")
    # Streamlit can display a list of dicts directly
    st.dataframe(bitacora_mensajes)
    