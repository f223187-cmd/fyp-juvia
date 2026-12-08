# Juvia

Juvia is a web-only accessories commerce prototype. Its product API restricts product categories to watches, bracelets, rings, and necklaces. It includes authentication, catalogue management, scraping, reviews, a product assistant, interaction history, 3D asset upload, webcam landmark estimation, and analytics.

Each backend module has its own router file under `juvia/`: `auth.py`, `catalogue.py`, `scraping.py`, `reviews.py`, `assistant.py`, `history.py`, `assets.py`, `vto.py`, and `analytics.py`. Matching web UI logic lives in `web/modules/` with a separate JavaScript file for each module. Shared database, token, and validation helpers live in `juvia/core.py`; `app.py` assembles the routers and serves the web client.

## Run

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://127.0.0.1:8000. Set `JUVIA_ADMIN_EMAIL` to the email of the initial administrator and `JUVIA_SECRET` to a long random value before deployment. Firebase Email/Password sign-in is enabled for project `juvia-b0ed2`; the API verifies Firebase ID tokens.

### Firestore on Vercel

In the **customer API** Vercel project, add these Production (and Preview, if needed) environment variables, then redeploy:

- `FIREBASE_PROJECT_ID` = `juvia-b0ed2`
- `FIREBASE_SERVICE_ACCOUNT_JSON` = the complete downloaded service-account JSON file contents (paste the JSON as the value; never commit it or share it in chat)
- `JUVIA_ADMIN_EMAIL` = the email that should receive the admin role
- `JUVIA_SECRET` = a long random application secret

The service account needs the **Cloud Datastore User** role on project `juvia-b0ed2`. At startup, the API validates the credentials by writing `_juvia_meta/connection`; Firestore errors stop startup rather than silently routing data into SQLite. With valid credentials, user accounts, products, reviews, history, try-on sessions, moderation, scrape jobs, and analytics use Firestore. The Admin Studio status shows the active backend and Firebase project. Without credentials, local development retains SQLite.

Firestore document data persists on the Spark plan. User-uploaded image and GLB file bytes still go to Vercel `/tmp`, which is temporary and isolated per serverless instance. Do not rely on uploaded files persisting after redeploys; built-in models and externally hosted product image URLs remain available. Durable user uploads need an object storage service; Firebase Storage may require a billing upgrade. Existing local SQLite records are not automatically migrated into Firestore.

## Tests

```bash
node --test tests/vto/wristpose.test.mjs
```

Focused try-on solver tests run on landmarks and pixels from real phone frames (scale, forearm alignment, fallback, rotation and jitter robustness, ring and necklace poses).

## Module endpoints

- Auth: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- Catalogue: `GET/POST /api/products`, `GET/PATCH/DELETE /api/products/{id}`
- Scraper: `POST /api/scrape` (admin; accepts allowed-category product pages)
- Reviews: `POST /api/products/{id}/reviews`, `GET /api/products/{id}/reviews`
- Assistant: `POST /api/chat`
- History: `GET /api/history`
- 3D assets: `POST /api/assets` (admin; self-contained GLB files up to 50 MB), `GET /api/assets`
- VTO: `GET /api/vto/status`; live MediaPipe inference runs in the phone browser
- Analytics: `GET /api/analytics` (admin)

The stylist (assistant) uses TF-IDF vector retrieval over published products with budget, category, and gift understanding; it works for guests and logs chats for signed-in users. Live try-on runs MediaPipe Tasks Vision in the browser and renders each product's GLB with Three.js (`web/modules/vto3d.js`, poses from `web/modules/wristpose.js`): watches and bracelets follow the wrist and forearm, rings the ring finger, and necklaces the shoulders and chin. Lighting, colour, and reflections are estimated from the live frame, the piece casts soft shadows and contact shading on the skin, and depth-only occluders hide parts behind the body. Every product comes in S/M/L (watch case 36/40/44 mm, bangle 16.5/18/19.5 cm inside, ring US 6/8/10, necklace 16/18/20 in); the chosen size changes the 3D piece and a fit badge compares it with the wearer's wrist or finger. A soft-tape reading sizes the body exactly; otherwise it is estimated from the hand. Camera frames and photos stay on the device; models and the WASM runtime load from Google's model host and jsDelivr. Demo ring, bracelet, and necklace models are generated with `python tools/make_demo_models.py` and seeded with the bundled watch on startup.

The Firebase Web App is registered and the client uses Firebase Auth. Firestore access is server-side through the API service account, while client rules remain closed. Firebase rejected the Vercel hostname in Authorized Domains; the UI falls back to Juvia API auth for that specific error. Add a custom authorized domain for native Firebase sign-in. True 3D try-on requires a suitable self-contained GLB asset for each product; the bundled watch demo is at `web/assets/models/juvia-watch.glb`. The scraper fetches public HTTP(S) HTML only, rejects redirects to private networks, limits page responses to 3 MB, and imports only pages with a product image.

## Admin Studio and project alignment

### FYP_EVL_3 presentation branch

This evaluation branch keeps the customer shop, API, Firebase/Firestore integration, and Admin Studio. Its try-on page intentionally opens a camera preview only; accessory detection, pose tracking, 3D camera overlays, and camera photo capture are disabled for the presentation. Product models remain available in the shop's 3D viewers. The main branch retains the full try-on implementation.

The customer site now includes profile editing, saved product sizes, signed-in try-on records, customer recommendations, search logging, behavior analytics, review moderation, multi-angle image approval, and scrape-job history. Admin controls are also available in the separate static app at `web/admin-panel`.

To deploy Admin Studio at a separate Vercel hostname, create a second Vercel project from this repository with Root Directory set to `web/admin-panel`. Point it at the customer site's API origin. Then use **Set separate panel URL** from the customer site's Admin workspace to save the new hostname. Firebase-native login needs that hostname added to Firebase Authorized Domains.

The separate panel shares the customer API; it does not have a duplicate database. Configure the service-account environment variables on the customer API Vercel project (not the static admin project). Admin changes are read by the customer catalogue on its existing eight-second refresh cycle. Uploaded file bytes are temporary on Vercel unless a persistent object store is configured.

The PyTorch wrist pose calibrator is trained with synthetic landmarks by `tools/train_pose_model.py`, which exports both a PyTorch checkpoint and an ONNX model. PyTorch and ONNX are listed in `requirements-ml.txt` for training. The Vercel API serves the trained ONNX model through the smaller CPU-only ONNX Runtime dependency; `/api/pose/ml-status` reports its availability and `/api/pose/estimate` runs inference. The live camera continues using the established on-device MediaPipe solver, so the estimator does not alter its behavior.

## Try VTO on a phone

For the current phone test, open https://fyp-juvia.vercel.app and tap **Try on** (or **Try on** on any product); no account is needed to browse or try on. Pick a watch, bracelet, ring or necklace, allow camera access, use the flip button to switch lenses, and follow the on-screen hint. Accounts, reviews, and activity persist in Firestore. Camera frames and photos stay on the device.
