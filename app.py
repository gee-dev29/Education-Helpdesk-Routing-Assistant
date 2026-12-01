import argparse
import json
import logging
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).parent
DATA = ROOT / "data"
MAX_TEXT = 2000
MIN_SCORE = 1.5
MIN_CONFIDENCE = 0.65


def load_json(name):
    with (DATA / name).open(encoding="utf-8") as file:
        return json.load(file)


def tidy(text):
    text = re.sub(r"[^a-z0-9'\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def has_phrase(text, phrase):
    return re.search(rf"\b{re.escape(phrase)}\b", text) is not None


def parse_ticket(data):
    if not isinstance(data, dict):
        raise ValueError("Send a JSON object with a text field.")

    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Add a support request before submitting.")
    if len(text) > MAX_TEXT:
        raise ValueError(f"Keep the support request under {MAX_TEXT} characters.")

    return {"id": str(uuid.uuid4()), "text": text.strip()}


def classify(text, categories):
    clean = tidy(text)
    ranked = []

    for category in categories:
        evidence = [
            {"phrase": phrase, "weight": weight}
            for phrase, weight in category["terms"].items()
            if has_phrase(clean, phrase)
        ]
        score = sum(item["weight"] for item in evidence)
        ranked.append((score, category, evidence))

    ranked.sort(key=lambda item: item[0], reverse=True)
    top_score, top, evidence = ranked[0]
    next_score = ranked[1][0] if len(ranked) > 1 else 0
    confidence = top_score / (top_score + next_score + 1)
    assigned = (
        top_score >= MIN_SCORE
        and top_score - next_score >= 0.5
        and confidence >= MIN_CONFIDENCE
    )

    result = {
        "status": "assigned" if assigned else "needs_clarification",
        "category": {
            "id": top["id"],
            "label": top["label"],
            "team": top["team"],
        } if assigned else None,
        "candidate": top["label"] if top_score else None,
        "confidence": round(confidence, 2),
        "evidence": [item["phrase"] for item in evidence],
        "prompt": top["prompt"] if top_score else None,
        "reference": {
            "title": top["guide_title"],
            "text": top["guide"],
        } if top_score else None,
    }

    if not top_score:
        result["prompt"] = (
            "What do you need help with: academics, attendance, wellbeing, "
            "technology, or transportation?"
        )
    return result


class TicketHandler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > 16_384:
            raise ValueError("Request body is too large.")
        return json.loads(self.rfile.read(length))

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/categories":
            categories = [
                {"id": item["id"], "label": item["label"], "team": item["team"]}
                for item in self.server.categories
            ]
            self.send_json(200, {"categories": categories})
        elif path == "/api/samples":
            self.send_json(200, {"tickets": self.server.samples})
        elif path == "/":
            self.send_file("index.html", "text/html; charset=utf-8")
        elif path in ("/style.css", "/app.js"):
            content_type = "text/css; charset=utf-8" if path.endswith(".css") else "text/javascript; charset=utf-8"
            self.send_file(path.lstrip("/"), content_type)
        else:
            self.send_json(404, {"error": "Not found."})

    def send_file(self, name, content_type):
        try:
            body = (ROOT / "static" / name).read_bytes()
        except FileNotFoundError:
            self.send_json(404, {"error": "Page not found."})
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self.read_json()
            if path == "/api/classify":
                ticket = parse_ticket(data)
                ticket_id = data.get("ticket_id")
                if ticket_id is not None:
                    if not isinstance(ticket_id, str):
                        raise ValueError("Ticket ID must be text.")
                    if ticket_id not in self.server.tickets:
                        self.send_json(404, {"error": "Ticket not found. Start a new request."})
                        return
                    ticket["id"] = ticket_id
                result = classify(ticket["text"], self.server.categories)
                ticket["result"] = result
                self.server.tickets[ticket["id"]] = ticket
                self.send_json(200, {"ticket": ticket})
            elif path == "/api/override":
                self.apply_override(data)
            else:
                self.send_json(404, {"error": "Not found."})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except Exception:
            logging.exception("Request failed")
            self.send_json(500, {"error": "The request could not be completed."})

    def apply_override(self, data):
        if not isinstance(data, dict):
            raise ValueError("Send a JSON object with ticket_id and category_id.")
        ticket_id = data.get("ticket_id")
        category_id = data.get("category_id")
        if not isinstance(ticket_id, str) or not isinstance(category_id, str):
            raise ValueError("Ticket ID and category must be text.")
        ticket = self.server.tickets.get(ticket_id)
        if ticket is None:
            self.send_json(404, {"error": "Ticket not found. Classify it again first."})
            return

        category = next(
            (item for item in self.server.categories if item["id"] == category_id),
            None,
        )
        if category is None:
            raise ValueError("Choose a valid category.")

        ticket["result"]["status"] = "overridden"
        ticket["result"]["category"] = {
            "id": category["id"],
            "label": category["label"],
            "team": category["team"],
        }
        ticket["result"]["candidate"] = category["label"]
        ticket["result"]["evidence"] = []
        ticket["result"]["reference"] = {
            "title": category["guide_title"],
            "text": category["guide"],
        }
        ticket["result"]["override"] = True
        self.send_json(200, {"ticket": ticket})

    def log_message(self, message, *args):
        logging.info("%s - %s", self.address_string(), message % args)


class TicketServer(ThreadingHTTPServer):
    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.categories = load_json("categories.json")["categories"]
        self.samples = load_json("samples.json")["tickets"]
        self.tickets = {}


def main():
    parser = argparse.ArgumentParser(description="Run the school support ticket router.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    with TicketServer((args.host, args.port), TicketHandler) as server:
        print(f"Support ticket router is ready at http://{args.host}:{args.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


if __name__ == "__main__":
    main()
