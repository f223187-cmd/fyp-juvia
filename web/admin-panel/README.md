# Juvia Admin Studio deployment

This is a separate static Vercel project that calls the customer site's `/api` endpoints. It does not copy or maintain a second database.

1. Import the same Git repository as a **new Vercel project**.
2. Set **Root Directory** to `web/admin-panel` and deploy. The resulting hostname is the separate admin link.
3. On the customer site's Admin workspace, choose **Set separate panel URL** and enter that hostname. The **Open separate admin panel** button then opens it.
4. In Admin Studio, sign in with the same administrator account and API origin `https://juvia-accessories.vercel.app` (or your customer site's origin).
5. For Firebase-native sign in, add the new Vercel hostname under Firebase Authentication → Settings → Authorized domains. Until then, Juvia API login works for API-password accounts.

The customer API enables bearer-token CORS for the separate static origin. The current Vercel SQLite database and `/tmp` uploads are ephemeral; cross-function persistence requires the customer API to be migrated to Firestore or another durable database. Keep both panels pointed at the same customer API.

## Optional PyTorch wrist pose service

The estimator is deliberately excluded from the main Vercel dependency set to protect the working try-on deployment from PyTorch's package size and startup costs. To train the synthetic landmark calibrator in a Python environment with PyTorch installed, run `python tools/train_pose_model.py`; this writes `juvia/pose_model.pt`. Install `requirements-ml.txt` in a separate compatible API deployment to enable `/api/pose/ml-status` and `/api/pose/estimate`. The current camera try-on remains on its existing on-device MediaPipe solver; the model is an optional calibration endpoint and has not been substituted into live tracking.
