# Juvia Admin Studio deployment

This is a separate static Vercel project that calls the customer site's `/api` endpoints. It does not copy or maintain a second database.

1. Import the same Git repository as a **new Vercel project**.
2. Set **Root Directory** to `web/admin-panel` and deploy. The resulting hostname is the separate admin link.
3. On the customer site's Admin workspace, choose **Set separate panel URL** and enter that hostname. The **Open separate admin panel** button then opens it.
4. In Admin Studio, sign in with the same administrator account and API origin `https://juvia-accessories.vercel.app` (or your customer site's origin).
5. For Firebase-native sign in, add the new Vercel hostname under Firebase Authentication → Settings → Authorized domains. Until then, Juvia API login works for API-password accounts.

The customer API enables bearer-token CORS for the separate static origin. The current Vercel SQLite database and `/tmp` uploads are ephemeral; cross-function persistence requires the customer API to be migrated to Firestore or another durable database. Keep both panels pointed at the same customer API.

## PyTorch pose model

The synthetic landmark calibrator is trained with PyTorch by `tools/train_pose_model.py`, which writes `juvia/pose_model.pt` and exports `juvia/pose_model.onnx`. Vercel loads the exported model through CPU-only ONNX Runtime, keeping the larger PyTorch package out of the serverless function. `/api/pose/ml-status` reports readiness and `/api/pose/estimate` runs inference. The existing live camera try-on continues using its on-device MediaPipe solver.
