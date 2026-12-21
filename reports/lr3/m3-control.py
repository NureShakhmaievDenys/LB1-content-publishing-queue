"""M3 control request: create two articles and read each back by the returned id.

Run from the repository root: python reports/lr3/m3-control.py
The script uses a fresh temporary SQLite file and never touches data/app.db.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402

TITLES = ("Save button", "O'Brien")

with tempfile.TemporaryDirectory() as tmp:
    app = create_app(Path(tmp) / "control.db")
    with TestClient(app, raise_server_exceptions=False) as client:
        for title in TITLES:
            created = client.post("/articles", json={"title": title})
            line = f"POST title={title!r}: {created.status_code}"
            if created.status_code == 201:
                article_id = created.json()["id"]
                fetched = client.get(f"/articles/{article_id}")
                stored = fetched.json()["title"]
                line += (
                    f"; GET /articles/{article_id}: {fetched.status_code}, "
                    f"title={stored!r}, exact={stored == title}"
                )
            else:
                line += f"; body={created.text}"
            print(line)
        listed = client.get("/articles").json()
        print(f"GET /articles: count={len(listed)}, titles={[a['title'] for a in listed]}")
