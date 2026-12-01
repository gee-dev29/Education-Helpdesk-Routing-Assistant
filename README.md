# School Support Router

A small local prototype for sorting school support requests. It has a browser form, sample tickets, a JSON API, category-specific follow-up questions, confidence-based routing, and a staff override.

## Run it

Requires Python 3.10 or newer. No packages to install.

```sh
python3 app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Use a sample or enter a request. If the details are vague or point to multiple teams, answer the follow-up question; no team is assigned until the request is clear enough. To demonstrate human control, use **Route this request to a different team**.

Run the tests with:

```sh
python3 -m unittest discover -s tests -v
```

## What it does

- **Ticket parser:** accepts plain-language requests, trims whitespace, and rejects blank or oversized input.
- **Category prompts:** keeps each team's clarifying question, routing destination, and short guide in `data/categories.json`.
- **Confidence routing:** looks for configured phrases and compares category scores. Confidence is `top / (top + runner-up + 1)`. A route needs a leading score of at least 1.5, a lead of at least 0.5, and confidence of at least 0.65. Requests with weak or competing matches are held for clarification. These are simple safeguards, not statistically calibrated probabilities.
- **Retrieval:** returns the matching category's local guide and matched phrases as evidence. This is intentionally small, transparent keyword retrieval—not a vector database or a claim of semantic understanding.
- **Manual override:** staff can choose a team for any classified request. The override applies to the current in-memory demo ticket.
- **API:** `GET /api/categories`, `GET /api/samples`, `POST /api/classify`, and `POST /api/override`.

The classifier is rule-based so the demo works without an API key and does not send student information to an external service. Category phrases, teams, prompts, and example requests are demonstration content; replace them with school-approved material before real use. The server binds to localhost by default and stores nothing permanently. This prototype is not a student records system and should not be used for real student data.

## Short demo

1. Start the server and click **Sample 01**. The device and Wi-Fi evidence routes the request to School IT Helpdesk.
2. Click **Sample 02**. It has no clear category, so the router asks what kind of help is needed and assigns no team.
3. Click **Sample 03**. Transportation and attendance signals compete, so it asks for clarification rather than guessing.
4. On any result, change the destination under **Route this request to a different team**. The result shows the manual override.
