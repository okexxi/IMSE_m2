# Food delivery (IMSE M2)
Requirements: Docker with Compose, unzip.

    docker compose up --build -d

Open https://localhost:8443 (self-signed certificate, accept the warning).
1. Import random data. 2. Use "Place order" and the report. 3. Migrate to MongoDB and repeat.

Index statistics (after migration):

    docker compose cp mongo_explain.js mongo:/tmp/e.js
    docker compose exec mongo mongosh delivery /tmp/e.js

Reset everything: `docker compose down -v`
