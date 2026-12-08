// The customer API and Admin Studio currently share this Vercel project.
const juviaApiOrigin = 'https://fyp-juvia.vercel.app';
const savedJuviaApiOrigin = localStorage.getItem('juvia_admin_api');
// Migrate the old alias, which no longer routes to this FastAPI deployment.
if (!savedJuviaApiOrigin || savedJuviaApiOrigin === 'https://juvia-accessories.vercel.app') {
  localStorage.setItem('juvia_admin_api', juviaApiOrigin);
}
window.JUVIA_API_BASE = localStorage.getItem('juvia_admin_api') || juviaApiOrigin;
