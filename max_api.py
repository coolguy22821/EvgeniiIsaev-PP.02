import os
import requests

class MaxApiClient:
    """Минимальный клиент официального MAX Bot API."""
    BASE_URL = "https://platform-api2.max.ru"

    def __init__(self, token=None, timeout=15):
        self.token = token if token is not None else os.getenv("MAX_BOT_TOKEN", "").strip()
        self.timeout = timeout

    def _headers(self):
        return {
            "Authorization": self.token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def get_me(self):
        if not self.token:
            return {"ok": False, "error": "Не задан MAX_BOT_TOKEN в файле .env"}
        try:
            response = requests.get(
                f"{self.BASE_URL}/me",
                headers=self._headers(),
                timeout=self.timeout,
            )
            if response.ok:
                return {"ok": True, "data": response.json()}
            return {"ok": False, "error": f"MAX API вернул HTTP {response.status_code}: {response.text[:500]}"}
        except requests.RequestException as exc:
            return {"ok": False, "error": f"Ошибка соединения: {exc}"}

    def send_message(self, chat_id, text):
        if not self.token:
            return {"ok": False, "error": "Не задан MAX_BOT_TOKEN"}
        if not chat_id:
            return {"ok": False, "error": "Не задан ID чата MAX для этой группы"}
        try:
            response = requests.post(
                f"{self.BASE_URL}/messages",
                params={"chat_id": str(chat_id)},
                headers=self._headers(),
                json={"text": text},
                timeout=self.timeout,
            )
            if response.ok:
                payload = response.json() if response.content else {}
                message = payload.get("message", payload)
                return {"ok": True, "data": message}
            return {"ok": False, "error": f"MAX API вернул HTTP {response.status_code}: {response.text[:500]}"}
        except requests.RequestException as exc:
            return {"ok": False, "error": f"Ошибка соединения: {exc}"}
