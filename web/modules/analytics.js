function bars(entries, labels = {}) {
  const max = Math.max(1, ...entries.map(([, n]) => n));
  return entries.map(([k, n]) => `<div class="bar"><span>${esc(labels[k] || k)}</span><span class="track"><i style="width:${Math.round(n / max * 100)}%"></i></span><b>${n}</b></div>`).join('') || '<p class="fine">No data yet.</p>';
}
async function loadAnalytics() {
  try {
    const d = await api('/analytics'), act = d.interactions || {};
    $('analytics').innerHTML = [['Customers', d.users], ['Products', d.products], ['Reviews', d.reviews], ['Try-on sessions', d.tryon_sessions || act.try_on || 0], ['Pending reviews', d.pending_reviews], ['Pending products', d.pending_products], ['Try-on records', d.tryon_sessions], ['Image review', d.product_images_pending]]
      .map(([label, n]) => `<div class="stat"><small>${label}</small><b data-to="${Number(n||0)}">${Number(n||0)}</b></div>`).join('');
    window.Motion?.stagger('#analytics .stat', { y: 12, each: .06 });
    document.querySelectorAll('#analytics b[data-to]').forEach(b => window.Motion?.countUp(b, Number(b.dataset.to)));
    $('catBars').innerHTML = bars(Object.entries(d.products_by_category || {}), Object.fromEntries(Object.entries(CATEGORY).map(([k, c]) => [k, c.label])));
    $('actBars').innerHTML = bars(Object.entries(act), Object.fromEntries(Object.entries(ACTIVITY).map(([k, v]) => [k, v[1]])));
    $('searchInsights').innerHTML = (d.top_searches || []).map(x => `<div class="bar"><span>${esc(x.keyword)}</span><span class="track"><i style="width:${Math.min(100,x.count*12)}%"></i></span><b>${x.count}</b></div>`).join('') || '<p class="fine">No searches recorded yet.</p>';
    $('popularInsights').innerHTML = (d.top_products || []).map(x => `<div class="bar"><span>${esc(x.name)}</span><span class="track"><i style="width:${Math.min(100,x.views*12)}%"></i></span><b>${x.views}</b></div>`).join('') || '<p class="fine">No product views recorded yet.</p>';
    $('pendingReviewBadge').textContent = `${d.pending_reviews || 0} pending reviews`;
  } catch (e) { msg(e.message); }
}

async function loadReviewQueue() {
  try { const rows=await api('/admin/reviews'); $('reviewQueue').innerHTML=rows.map(r=>`<article class="queue-item"><div><b>${esc(r.product_name)}</b><small>${esc(r.user_name)} · ${'★'.repeat(r.rating)}${'☆'.repeat(5-r.rating)}</small><p>${esc(r.text)}</p></div><div class="row"><button class="btn primary sm" onclick="moderateReview(${r.id},'approved')">Approve</button><button class="btn ghost sm" onclick="moderateReview(${r.id},'rejected')">Reject</button></div></article>`).join('')||'<p class="fine">No reviews waiting for approval.</p>'; }
  catch(e){ $('reviewQueue').innerHTML=`<p class="fine">${esc(e.message)}</p>`; }
}
async function moderateReview(id,status){try{await api(`/admin/reviews/${id}`,{method:'PATCH',body:{status}});toast(`Review ${status}`);await Promise.all([loadReviewQueue(),loadAnalytics()]);}catch(e){msg(e.message);}}
async function loadImageQueue(){
  try{const rows=await api('/admin/product-images');$('imageQueue').innerHTML=rows.map(r=>`<article class="queue-item"><div><b>${esc(r.product_name)} · ${esc(r.angle||'angle not set')}</b><small>${esc(r.filename)} · ${esc(r.status)}</small><img class="queue-preview" src="${esc(r.path.startsWith('/')?r.path:'/uploads/'+encodeURIComponent(r.path.split(/[\\/]/).pop()))}" alt="${esc(r.angle||'Product angle')}"></div><div class="row">${r.status==='pending'?`<button class="btn primary sm" onclick="moderateImage(${r.id},'approved')">Approve</button><button class="btn ghost sm" onclick="moderateImage(${r.id},'rejected')">Reject</button>`:r.status==='approved'?`<button class="btn ghost sm" onclick="moderateImage(${r.id},'approved',true)">Set as cover</button>`:''}</div></article>`).join('')||'<p class="fine">No additional product angles uploaded.</p>';}
  catch(e){$('imageQueue').innerHTML=`<p class="fine">${esc(e.message)}</p>`;}
}
async function moderateImage(id,status,cover=false){try{await api(`/admin/product-images/${id}`,{method:'PATCH',body:{status,cover}});toast(cover?'Cover image updated':`Image ${status}`);await Promise.all([loadImageQueue(),loadAdminProducts(),loadProducts(),loadAnalytics()]);}catch(e){msg(e.message);}}
async function uploadProductImages(){
  const id=$('multiImageProduct').value,files=[...$('multiImageFiles').files];if(!id)return msg('Choose a product first');if(!files.length)return msg('Choose one or more images');
  try{for(const file of files){const form=new FormData();form.append('file',file);const angle=file.name.replace(/\.[^.]+$/,'').slice(0,80);await api(`/admin/products/${id}/images?angle=${encodeURIComponent(angle)}`,{method:'POST',body:form});} $('multiImageFiles').value='';toast(`${files.length} image${files.length===1?'':'s'} sent for review`);await Promise.all([loadImageQueue(),loadAnalytics()]);}
  catch(e){msg(e.message);}
}
async function loadScrapeJobs(){try{const rows=await api('/admin/scrape-jobs');$('scrapeJobs').innerHTML=rows.map(r=>`<article class="queue-item"><div><b>${esc(r.status)} · ${esc(r.category)}</b><small>${esc(r.url)}</small>${r.error?`<p>${esc(r.error)}</p>`:''}</div><small>${new Date(r.created).toLocaleString()}</small></article>`).join('')||'<p class="fine">No scrape jobs yet.</p>';}catch(e){$('scrapeJobs').innerHTML=`<p class="fine">${esc(e.message)}</p>`;}}
async function loadRecommendationsAdmin(){try{const rows=await api('/recommendations');$('adminRecommendations').innerHTML=rows.map(p=>`<div class="queue-line"><span>${esc(p.name)}</span><small>${CATEGORY[p.category]?.label||esc(p.category)} · ${money(p.price)}</small></div>`).join('')||'<p class="fine">No recommended products.</p>';}catch(e){msg(e.message);}}
