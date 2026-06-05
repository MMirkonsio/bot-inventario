import base64
import requests
from groq import Groq
from config import GROQ_API_KEY, TELEGRAM_BOT_TOKEN

client = Groq(api_key=GROQ_API_KEY)

PROMPT = (
    "Eres un experto en productos tecnológicos. "
    "Analiza esta imagen con detalle, puede ser la caja o el producto mismo. "
    "Lee cualquier texto visible. "
    "Responde SOLO con el nombre comercial completo en español. "
    "Ejemplo: 'Impresora Multifuncional Epson EcoTank L4360'"
)

def identificar_producto(file_id: str) -> str:
    r = requests.get(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getFile",
        params={"file_id": file_id}, timeout=10
    )
    r.raise_for_status()
    file_path = r.json()["result"]["file_path"]

    img = requests.get(
        f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_path}",
        timeout=15
    )
    img.raise_for_status()
    image_b64 = base64.b64encode(img.content).decode("utf-8")

    response = client.chat.completions.create(
        model="meta-llama/llama-4-scout-17b-16e-instruct",
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{image_b64}"
                    }
                },
                {
                    "type": "text",
                    "text": PROMPT
                }
            ]
        }],
        max_tokens=100,
        temperature=0
    )
    return response.choices[0].message.content.strip()