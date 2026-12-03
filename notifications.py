import json
import os
from max_api import MaxApiClient

def build_registration_message(registration):
    return (
        "📢 Новая заявка на студенческий конкурс\n"
        f"Номер заявки: {registration['registration_id']}\n"
        f"Участник: {registration['full_name']}\n"
        f"Группа: {registration['group_name']}\n"
        f"Конкурс: {registration['competition_name']}"
    )

def chat_id_for_group(group_name):
    raw = os.getenv("MAX_CHAT_IDS_JSON", "{}")
    try:
        mapping = json.loads(raw)
    except json.JSONDecodeError:
        mapping = {}
    return str(mapping.get(group_name) or os.getenv("MAX_CHAT_ID_DEFAULT", "")).strip()

def notify_group(registration):
    message = build_registration_message(registration)
    mode = os.getenv("NOTIFICATION_MODE", "demo").lower()
    if mode != "live":
        print("[MAX DEMO] " + message)
        return {
            "status": "demo",
            "details": "Текст уведомления сформирован. Реальная отправка отключена."
        }

    chat_id = chat_id_for_group(registration["group_name"])
    result = MaxApiClient().send_message(chat_id, message)
    if result["ok"]:
        message_id = str(result["data"].get("body", {}).get("mid", result["data"].get("mid", "")))
        return {"status": "sent", "details": "MAX API подтвердил отправку сообщения.", "message_id": message_id}
    return {"status": "error", "details": result["error"]}
