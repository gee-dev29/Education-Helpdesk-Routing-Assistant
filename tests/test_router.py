import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import TicketHandler, TicketServer, classify, load_json


class ClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.categories = load_json("categories.json")["categories"]

    def test_clear_request_gets_a_team_and_reference(self):
        result = classify(
            "I forgot my password and cannot log in to the student portal.",
            self.categories,
        )

        self.assertEqual(result["status"], "assigned")
        self.assertEqual(result["category"]["id"], "technology")
        self.assertEqual(result["category"]["team"], "School IT Helpdesk")
        self.assertTrue(result["reference"]["title"])

    def test_sample_device_and_wifi_request_routes(self):
        sample = load_json("samples.json")["tickets"][0]
        result = classify(sample["text"], self.categories)

        self.assertEqual(result["status"], "assigned")
        self.assertEqual(result["category"]["id"], "technology")

    def test_unclear_request_is_held_for_a_follow_up(self):
        result = classify("My child needs some help, but I am not sure.", self.categories)

        self.assertEqual(result["status"], "needs_clarification")
        self.assertIsNone(result["category"])
        self.assertIn("What do you need help with", result["prompt"])

    def test_competing_intents_are_not_routed_automatically(self):
        result = classify(
            "The school bus was late and my child missed school.",
            self.categories,
        )

        self.assertEqual(result["status"], "needs_clarification")
        self.assertIsNone(result["category"])


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = TicketServer(("127.0.0.1", 0), TicketHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def post(self, path, body):
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urlopen(request)

    def test_clarification_keeps_ticket_and_override_changes_team(self):
        ticket = json.load(self.post("/api/classify", {
            "text": "I need some help, but I am not sure where to start.",
        }))["ticket"]
        self.assertEqual(ticket["result"]["status"], "needs_clarification")

        clarified = json.load(self.post("/api/classify", {
            "ticket_id": ticket["id"],
            "text": "I need help with homework and an assignment.",
        }))["ticket"]
        self.assertEqual(clarified["id"], ticket["id"])
        self.assertEqual(clarified["result"]["category"]["id"], "academics")

        response = self.post("/api/override", {
            "ticket_id": clarified["id"],
            "category_id": "attendance",
        })
        updated = json.load(response)["ticket"]["result"]

        self.assertEqual(updated["status"], "overridden")
        self.assertEqual(updated["category"]["team"], "Attendance Office")
        self.assertEqual(updated["reference"]["title"], "Attendance guide")
        self.assertEqual(updated["evidence"], [])
        self.assertTrue(updated["override"])

    def test_empty_request_returns_a_clear_validation_error(self):
        with self.assertRaises(HTTPError) as caught:
            self.post("/api/classify", {"text": "  "})

        self.assertEqual(caught.exception.code, 400)
        body = json.loads(caught.exception.read().decode("utf-8"))
        caught.exception.close()
        self.assertIn("Add a support request", body["error"])


if __name__ == "__main__":
    unittest.main()
