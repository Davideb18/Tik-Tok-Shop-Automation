import React, { useEffect, useState, useCallback } from 'react'
import {
  Sparkles,
  Film,
  Upload,
  ShoppingBag,
  Search,
  TrendingUp,
  Download,
  Copy,
  Trash2,
  Play,
  Layers,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
} from 'lucide-react'

const mediaUrl = (path) => `/api/media?path=${encodeURIComponent(path)}`
const isVideoPath = (p = '') => /\.(mp4|mov|m4v)$/i.test(p)

export default function App() {
  const [tab, setTab] = useState('studio')
  const [health, setHealth] = useState(null)
  const [products, setProducts] = useState([])
  const [selectedProductId, setSelectedProductId] = useState('')
  const [campaigns, setCampaigns] = useState([])
  const [selectedCampaign, setSelectedCampaign] = useState(null)
  const [mediaPool, setMediaPool] = useState({ hook_clips: [], app_clips: [], product_photos: [], ui_frames: [], drop_zone: { hooks: [], app_clips: [], product_photos: [] } })
  const [analytics, setAnalytics] = useState(null)
  const [competitors, setCompetitors] = useState([])
  const [busy, setBusy] = useState('')
  const [toast, setToast] = useState('')

  // Studio controls
  const [batchCount, setBatchCount] = useState(3)
  const [batchFormat, setBatchFormat] = useState('SHORT_VIDEO')
  const [audioMode, setAudioMode] = useState('SILENT_TRENDING_BEAT')
  const [customAngle, setCustomAngle] = useState('')

  // Drop-Zone controls
  const [uploadBucket, setUploadBucket] = useState('hooks')

  // TikTok Shop form
  const [shopName, setShopName] = useState('')
  const [shopPrice, setShopPrice] = useState('34.90')
  const [shopComm, setShopComm] = useState('20')
  const [shopCat, setShopCat] = useState('HOODIES')
  const [shopUrl, setShopUrl] = useState('')

  // Competitor form
  const [compUrl, setCompUrl] = useState('')

  // Memory ROI form
  const [perfCampId, setPerfCampId] = useState('')
  const [perfViews, setPerfViews] = useState('18500')
  const [perfLikes, setPerfLikes] = useState('1420')
  const [perfSaves, setPerfSaves] = useState('680')
  const [perfOrders, setPerfOrders] = useState('9')
  const [perfEur, setPerfEur] = useState('45.0')
  const [lastPostMortem, setLastPostMortem] = useState(null)

  const notify = (msg) => {
    setToast(msg)
    setTimeout(() => setToast(''), 3600)
  }

  const refreshAll = useCallback(async () => {
    try {
      const [hRes, pRes, cRes, mRes, aRes] = await Promise.all([
        fetch('/health'),
        fetch('/api/products'),
        fetch('/api/campaigns?limit=40'),
        fetch('/api/media-pool'),
        fetch('/api/memory/analytics'),
      ])
      if (hRes.ok) setHealth(await hRes.json())
      if (pRes.ok) {
        const prods = await pRes.json()
        setProducts(prods)
        if (!selectedProductId && prods.length > 0) {
          const glow = prods.find((x) => (x.product_name || '').toLowerCase().includes('glow')) || prods[0]
          setSelectedProductId(glow.id)
        }
      }
      if (cRes.ok) {
        const camps = await cRes.json()
        setCampaigns(camps)
        if (!perfCampId && camps.length > 0) setPerfCampId(camps[0].id)
      }
      if (mRes.ok) setMediaPool(await mRes.json())
      if (aRes.ok) setAnalytics(await aRes.json())
    } catch (e) {
      console.error(e)
    }
  }, [selectedProductId, perfCampId])

  useEffect(() => {
    refreshAll()
  }, [refreshAll])

  const loadCampaignDetail = async (campId) => {
    const res = await fetch(`/api/campaigns/${campId}`)
    if (res.ok) {
      const detail = await res.json()
      setSelectedCampaign(detail)
    }
  }

  const loadCompetitors = useCallback(async (pid) => {
    if (!pid) return
    const res = await fetch(`/api/competitors/${pid}`)
    if (res.ok) setCompetitors(await res.json())
  }, [])

  useEffect(() => {
    if (selectedProductId) loadCompetitors(selectedProductId)
  }, [selectedProductId, loadCompetitors])

  const handleIngestGlowRay = async () => {
    setBusy('Caricamento progetto GlowRay...')
    try {
      const res = await fetch('/api/apps/ingest-local', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project_path: '/Users/davide/Desktop/Personal_project/SunTanApp',
          estimated_ltv_eur: 5.99,
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      const prod = await res.json()
      setSelectedProductId(prod.id)
      await refreshAll()
      notify(`App ${prod.product_name} caricata (0€)!`)
    } catch (e) {
      notify(`Errore: ${e.message}`)
    } finally {
      setBusy('')
    }
  }

  const handleOneClick = async (fmt) => {
    if (!selectedProductId) return notify('Seleziona prima GlowRay o un prodotto.')
    setBusy(fmt === 'SHORT_VIDEO' ? 'Creo video 9:16 + testo CapCut...' : 'Creo carosello 5 slide...')
    try {
      const res = await fetch('/api/campaigns/one-click-generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_id: selectedProductId,
          preferred_format: fmt,
          custom_angle_hint: customAngle || null,
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data = await res.json()
      await refreshAll()
      await loadCampaignDetail(data.plan.campaign_id)
      notify(`Pronto! QA ${data.production.qa_final_score}/10 — Costo 0€`)
    } catch (e) {
      notify(`Errore: ${e.message}`)
    } finally {
      setBusy('')
    }
  }

  const handleBatchGenerate = async () => {
    if (!selectedProductId) return notify('Seleziona prima GlowRay o un prodotto.')
    setBusy(`Fabbrica Batch: genero ${batchCount} contenuti unici anti-duplicato (0€)...`)
    try {
      const res = await fetch('/api/campaigns/batch-generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_id: selectedProductId,
          count: Number(batchCount),
          preferred_format: batchFormat,
          audio_mode_override: audioMode,
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data = await res.json()
      await refreshAll()
      if (data.items && data.items.length > 0) {
        await loadCampaignDetail(data.items[0].campaign_id)
      }
      notify(`Generati ${data.generated_count} video/caroselli unici a 0.00€!`)
    } catch (e) {
      notify(`Errore batch: ${e.message}`)
    } finally {
      setBusy('')
    }
  }

  const handleUploadDropZone = async (files) => {
    if (!files || files.length === 0) return
    setBusy(`Caricamento ${files.length} file nella Drop-Zone...`)
    try {
      for (const file of files) {
        const fd = new FormData()
        fd.append('file', file)
        const res = await fetch(`/api/drop-zone/upload?bucket=${uploadBucket}`, {
          method: 'POST',
          body: fd,
        })
        if (!res.ok) throw new Error(await res.text())
      }
      await refreshAll()
      notify(`Aggiunti ${files.length} file in Drop-Zone (${uploadBucket})!`)
    } catch (e) {
      notify(`Errore upload: ${e.message}`)
    } finally {
      setBusy('')
    }
  }

  const handleDeleteDropFile = async (bucket, filename) => {
    const res = await fetch(`/api/drop-zone/${bucket}/${encodeURIComponent(filename)}`, { method: 'DELETE' })
    if (res.ok) {
      await refreshAll()
      notify(`Rimosso ${filename}`)
    }
  }

  const handleEvaluateProduct = async (e) => {
    e.preventDefault()
    if (!shopName.trim()) return
    setBusy('Valutazione Avvocato del Diavolo...')
    try {
      const res = await fetch('/api/products/manual-evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_name: shopName,
          price_eur: parseFloat(shopPrice) || 29.9,
          commission_pct: parseFloat(shopComm) || 15,
          category: shopCat,
          shop_url: shopUrl || null,
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      const prod = await res.json()
      setShopName('')
      setShopUrl('')
      await refreshAll()
      notify(`Verdetto: ${prod.status} (AI Score ${prod.ai_feasibility_score}/10)`)
    } catch (err) {
      notify(`Errore: ${err.message}`)
    } finally {
      setBusy('')
    }
  }

  const handleAnalyzeLocalTop = async () => {
    if (!selectedProductId) return notify('Seleziona prima GlowRay.')
    setBusy('Gemini 3.8 Flash sta analizzando i tuoi top video (16 TOP.mp4, 112.mp4)...')
    try {
      const res = await fetch('/api/competitors/analyze-local-library', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product_id: selectedProductId, max_videos: 2 }),
      })
      if (!res.ok) throw new Error(await res.text())
      const list = await res.json()
      await loadCompetitors(selectedProductId)
      notify(`Analizzati ${list.length} video vincenti e salvati nella memoria AI!`)
    } catch (e) {
      notify(`Errore analisi: ${e.message}`)
    } finally {
      setBusy('')
    }
  }

  const handleAnalyzeUrl = async (e) => {
    e.preventDefault()
    if (!compUrl.trim() || !selectedProductId) return
    setBusy('Download e analisi multimodale competitor...')
    try {
      const res = await fetch('/api/competitors/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product_id: selectedProductId, url_or_path: compUrl }),
      })
      if (!res.ok) throw new Error(await res.text())
      setCompUrl('')
      await loadCompetitors(selectedProductId)
      notify('Post competitor analizzato!')
    } catch (err) {
      notify(`Errore: ${err.message}`)
    } finally {
      setBusy('')
    }
  }

  const handleLogPerformance = async (e) => {
    e.preventDefault()
    if (!perfCampId) return
    setBusy('Aggiorno pesi evolutivi e memoria AI...')
    try {
      const res = await fetch('/api/memory/log-performance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          campaign_id: perfCampId,
          checkpoint: '24H',
          views_count: parseInt(perfViews, 10) || 0,
          likes_count: parseInt(perfLikes, 10) || 0,
          saves_count: parseInt(perfSaves, 10) || 0,
          orders_count: parseInt(perfOrders, 10) || 0,
          commission_earned_eur: parseFloat(perfEur) || 0,
          capture_source: 'MANUAL_STUDIO',
        }),
      })
      if (!res.ok) throw new Error(await res.text())
      const report = await res.json()
      setLastPostMortem(report)
      await refreshAll()
      notify(`AI aggiornata! Tier: ${report.performance_tier}`)
    } catch (err) {
      notify(`Errore: ${err.message}`)
    } finally {
      setBusy('')
    }
  }

  const copyText = (txt, label = 'Copiato!') => {
    navigator.clipboard?.writeText(txt)
    notify(label)
  }

  // Extract preview assets from selectedCampaign
  const finalVideoAsset = selectedCampaign?.assets?.find((a) => a.asset_type === 'FINAL_VIDEO')
  const slideAssets = selectedCampaign?.assets?.filter((a) => a.asset_type === 'COMPOSITED_SLIDE') || []
  const selectedBp = selectedCampaign?.campaign?.slide_or_scene_blueprint_json || null

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">G</div>
          <div>
            <h1>TikTok &amp; GlowRay AI Studio</h1>
            <p>Fabbrica Video &amp; Caroselli 100% Locale · Costo 0.00€</p>
          </div>
        </div>
        <div className="status-pills">
          <span className={`pill ${health?.dynamic_models?.has_api_key ? 'green' : 'coral'}`}>
            {health?.dynamic_models?.has_api_key ? 'Gemini Free API Attiva (0€)' : 'Modalità Offline'}
          </span>
          <span className="pill gold">
            Clip Pronte: {(mediaPool.hook_clips?.length || 0) + (mediaPool.app_clips?.length || 0)}
          </span>
          <span className="pill">
            Campagne: {analytics?.rendered_campaigns ?? campaigns.length}
          </span>
          <button className="btn btn-sm" onClick={refreshAll} title="Aggiorna">
            <RefreshCw size={14} />
          </button>
        </div>
      </header>

      <nav className="nav-tabs">
        <button className={`tab-btn ${tab === 'studio' ? 'active' : ''}`} onClick={() => setTab('studio')}>
          <Film size={16} /> Studio &amp; Batch (0€)
        </button>
        <button className={`tab-btn ${tab === 'dropzone' ? 'active' : ''}`} onClick={() => setTab('dropzone')}>
          <Upload size={16} /> Drop-Zone Clip ({(mediaPool.drop_zone?.hooks?.length || 0) + (mediaPool.drop_zone?.app_clips?.length || 0) + (mediaPool.drop_zone?.product_photos?.length || 0)})
        </button>
        <button className={`tab-btn ${tab === 'shop' ? 'active' : ''}`} onClick={() => setTab('shop')}>
          <ShoppingBag size={16} /> TikTok Shop Hunter
        </button>
        <button className={`tab-btn ${tab === 'analyze' ? 'active' : ''}`} onClick={() => setTab('analyze')}>
          <Search size={16} /> Analisi Top Video
        </button>
        <button className={`tab-btn ${tab === 'memory' ? 'active' : ''}`} onClick={() => setTab('memory')}>
          <TrendingUp size={16} /> Memoria &amp; ROI
        </button>
      </nav>

      {busy && (
        <div className="card" style={{ marginBottom: 18, borderColor: 'var(--cyan)', display: 'flex', alignItems: 'center', gap: 12 }}>
          <Sparkles size={18} color="#25f4ee" />
          <strong>{busy}</strong>
        </div>
      )}

      {/* TAB 1: STUDIO & COMBINATORIAL BATCH FACTORY */}
      {tab === 'studio' && (
        <div className="grid-2">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div className="card">
              <h2><Sparkles size={18} color="#ffde00" /> Fabbrica Video &amp; Caroselli (0€)</h2>
              <div className="row" style={{ marginBottom: 14 }}>
                <div style={{ flex: 1, minWidth: 200 }}>
                  <label style={{ fontSize: '0.78rem', color: 'var(--muted)', display: 'block', marginBottom: 4 }}>
                    App o Prodotto Target
                  </label>
                  <select value={selectedProductId} onChange={(e) => setSelectedProductId(e.target.value)}>
                    <option value="">-- Seleziona --</option>
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.product_name} ({p.category} · {p.status})
                      </option>
                    ))}
                  </select>
                </div>
                <button className="btn btn-gold" style={{ marginTop: 18 }} onClick={handleIngestGlowRay} disabled={!!busy}>
                  Carica GlowRay
                </button>
              </div>

              <div className="grid-3" style={{ marginBottom: 12 }}>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Quanti Video Unici (Batch)</label>
                  <select value={batchCount} onChange={(e) => setBatchCount(e.target.value)}>
                    <option value={2}>2 Video Unici</option>
                    <option value={3}>3 Video Unici</option>
                    <option value={5}>5 Video Unici</option>
                    <option value={10}>10 Video Unici</option>
                  </select>
                </div>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Formato</label>
                  <select value={batchFormat} onChange={(e) => setBatchFormat(e.target.value)}>
                    <option value="SHORT_VIDEO">Video 9:16 (30fps)</option>
                    <option value="PHOTO_CAROUSEL">Carosello 5 Slide</option>
                  </select>
                </div>
                <div className="field" style={{ marginBottom: 0 }}>
                  <label>Stile Audio</label>
                  <select value={audioMode} onChange={(e) => setAudioMode(e.target.value)}>
                    <option value="SILENT_TRENDING_BEAT">Muto + Musica su TikTok</option>
                    <option value="SPOKEN_ITALIAN_VOICEOVER">Voce Italiana AI (0€)</option>
                  </select>
                </div>
              </div>

              <div className="field">
                <label>Angolo / Idea opzionale (lascia vuoto per rotazione automatica)</label>
                <input
                  value={customAngle}
                  onChange={(e) => setCustomAngle(e.target.value)}
                  placeholder="Es. Sfida abbronzatura con le amiche / errore UV a mezzogiorno"
                />
              </div>

              <div className="row">
                <button className="btn btn-primary" onClick={handleBatchGenerate} disabled={!!busy || !selectedProductId}>
                  <Layers size={16} /> Genera Batch ({batchCount} Unici · 0€)
                </button>
                <button className="btn btn-cyan" onClick={() => handleOneClick('SHORT_VIDEO')} disabled={!!busy || !selectedProductId}>
                  <Play size={16} /> 1 Video Rapido
                </button>
                <button className="btn" onClick={() => handleOneClick('PHOTO_CAROUSEL')} disabled={!!busy || !selectedProductId}>
                  1 Carosello
                </button>
              </div>
            </div>

            <div className="card">
              <h2>Campagne Generate ({campaigns.length})</h2>
              <div className="campaign-list">
                {campaigns.length === 0 && <p className="muted">Nessun video ancora generato. Premi "Carica GlowRay" e poi "Genera Batch".</p>}
                {campaigns.map((c) => {
                  const bp = c.slide_or_scene_blueprint_json || {}
                  const active = selectedCampaign?.campaign?.id === c.id
                  return (
                    <div
                      key={c.id}
                      className={`campaign-item ${active ? 'selected' : ''}`}
                      onClick={() => loadCampaignDetail(c.id)}
                    >
                      <div className="row" style={{ justifyContent: 'space-between' }}>
                        <strong style={{ fontSize: '0.9rem' }}>{c.title_hook || 'Campagna TikTok'}</strong>
                        <span className="pill">{c.selected_format === 'SHORT_VIDEO' ? 'VIDEO' : 'CAROSELLO'}</span>
                      </div>
                      <div className="row" style={{ marginTop: 6, justifyContent: 'space-between' }}>
                        <span className="muted">{bp.creative_archetype || 'DYNAMIC'} · {c.status}</span>
                        {c.qa_final_score && <span className="pill green">QA {c.qa_final_score}/10</span>}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </div>

          <div className="card">
            <h2>Anteprima 9:16 &amp; Export TikTok</h2>
            {!selectedCampaign ? (
              <p className="muted">Clicca una campagna a sinistra per vedere il video MP4 o le slide e scaricare lo ZIP.</p>
            ) : (
              <div>
                {finalVideoAsset ? (
                  <div className="phone-preview">
                    <video key={finalVideoAsset.file_path} controls playsInline src={mediaUrl(finalVideoAsset.file_path)} />
                  </div>
                ) : slideAssets.length > 0 ? (
                  <div className="slides-strip">
                    {slideAssets.map((s) => (
                      <div key={s.id} className="slide-thumb">
                        <img src={mediaUrl(s.file_path)} alt={`Slide ${s.sequence_order}`} />
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted">Questa campagna è solo pianificata (non ancora renderizzata).</p>
                )}

                <div className="row" style={{ marginTop: 16, justifyContent: 'center' }}>
                  <a
                    className="btn btn-primary"
                    href={`/api/campaigns/${selectedCampaign.campaign.id}/download-zip`}
                    style={{ textDecoration: 'none' }}
                  >
                    <Download size={16} /> Scarica ZIP Pronto
                  </a>
                  {selectedBp?.seo_caption && (
                    <button
                      className="btn"
                      onClick={() => copyText(`${selectedBp.seo_caption}\n\n${(selectedBp.hashtags || []).join(' ')}`, 'Caption + Hashtag copiati!')}
                    >
                      <Copy size={15} /> Copia Caption
                    </button>
                  )}
                </div>

                {selectedBp && (
                  <div style={{ marginTop: 18 }}>
                    <h3>Prompt pronti per Gemini Pro Web / Flow (0€ extra)</h3>
                    <p className="muted" style={{ marginTop: -6 }}>
                      Se vuoi nuove clip AI gratis dal tuo abbonamento Pro, copia un prompt su gemini.google.com o labs.google/flow e trascina il file nella Drop-Zone.
                    </p>
                    {(selectedBp.slides || []).slice(0, 3).map((sl) => (
                      <div key={sl.slide_number} className="prompt-box">
                        <div className="row" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
                          <strong>Scena {sl.slide_number}: {sl.text_headline}</strong>
                          <button
                            className="btn btn-sm"
                            onClick={() => copyText(sl.motion_prompt || sl.ugc_prompt, `Prompt Scena ${sl.slide_number} copiato!`)}
                          >
                            <Copy size={12} /> Copia
                          </button>
                        </div>
                        <div className="muted">{sl.motion_prompt || sl.ugc_prompt}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: DROP-ZONE MEDIA POOL */}
      {tab === 'dropzone' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div className="card">
            <h2><Upload size={18} color="#25f4ee" /> Drop-Zone Media (Trascina Clip da Gemini Pro / iPhone / Pinterest)</h2>
            <div className="row" style={{ marginBottom: 14 }}>
              <label className="muted">Salva file in:</label>
              <select value={uploadBucket} onChange={(e) => setUploadBucket(e.target.value)} style={{ width: 260 }}>
                <option value="hooks">Hook Video / Foto (spiaggia, UGC, Gemini Pro)</option>
                <option value="app_clips">Screen Recording App GlowRay</option>
                <option value="product_photos">Foto Prodotti TikTok Shop</option>
              </select>
            </div>
            <label
              className="dropzone-box"
              style={{ display: 'block' }}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                handleUploadDropZone(e.dataTransfer.files)
              }}
            >
              <input
                type="file"
                multiple
                accept="video/*,image/*"
                style={{ display: 'none' }}
                onChange={(e) => handleUploadDropZone(e.target.files)}
              />
              <Upload size={28} color="#25f4ee" style={{ marginBottom: 8 }} />
              <div style={{ fontWeight: 700 }}>Trascina qui video (.mp4/.mov) o foto (.jpg/.png) oppure clicca</div>
              <div className="muted" style={{ marginTop: 4 }}>
                Ogni clip aggiunta qui viene subito moltiplicata dalla Fabbrica Batch a 0€!
              </div>
            </label>
          </div>

          <div className="card">
            <h2>Pool Hook Video Pronti ({mediaPool.hook_clips?.length || 0})</h2>
            <div className="media-grid">
              {(mediaPool.hook_clips || []).slice(0, 16).map((item) => (
                <div key={item.path} className="media-card">
                  <div className="thumb">
                    {isVideoPath(item.path) ? (
                      <video src={mediaUrl(item.path)} muted playsInline preload="metadata" onMouseEnter={(e) => e.target.play().catch(() => {})} onMouseLeave={(e) => { e.target.pause(); e.target.currentTime = 0 }} />
                    ) : (
                      <img src={mediaUrl(item.path)} alt={item.name} />
                    )}
                  </div>
                  <div className="meta">
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.name}</span>
                    {item.path.includes('drop_zone/hooks') && (
                      <button className="btn btn-sm" onClick={() => handleDeleteDropFile('hooks', item.name)}>
                        <Trash2 size={12} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card">
            <h2>Screen Recording App Puliti ({mediaPool.app_clips?.length || 0})</h2>
            <div className="media-grid">
              {(mediaPool.app_clips || []).map((item) => (
                <div key={item.path} className="media-card">
                  <div className="thumb">
                    <video src={mediaUrl(item.path)} muted playsInline preload="metadata" onMouseEnter={(e) => e.target.play().catch(() => {})} onMouseLeave={(e) => { e.target.pause(); e.target.currentTime = 0 }} />
                  </div>
                  <div className="meta">
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.name}</span>
                    {item.path.includes('drop_zone/app_clips') && (
                      <button className="btn btn-sm" onClick={() => handleDeleteDropFile('app_clips', item.name)}>
                        <Trash2 size={12} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: TIKTOK SHOP HUNTER */}
      {tab === 'shop' && (
        <div className="grid-2">
          <div className="card">
            <h2><ShoppingBag size={18} color="#fe2c55" /> Valuta Prodotto TikTok Shop (Avvocato del Diavolo)</h2>
            <form onSubmit={handleEvaluateProduct}>
              <div className="field">
                <label>Nome Prodotto</label>
                <input value={shopName} onChange={(e) => setShopName(e.target.value)} placeholder="Es. Felpa Boxy Oversize 480gsm" required />
              </div>
              <div className="grid-3">
                <div className="field">
                  <label>Prezzo (€)</label>
                  <input type="number" step="0.1" value={shopPrice} onChange={(e) => setShopPrice(e.target.value)} />
                </div>
                <div className="field">
                  <label>Commissione (%)</label>
                  <input type="number" step="1" value={shopComm} onChange={(e) => setShopComm(e.target.value)} />
                </div>
                <div className="field">
                  <label>Categoria</label>
                  <select value={shopCat} onChange={(e) => setShopCat(e.target.value)}>
                    <option value="HOODIES">Felpe / Streetwear</option>
                    <option value="FITNESS">Palestra / Fitness</option>
                    <option value="SKINCARE">Skincare / Beauty</option>
                    <option value="HOME">Casa / Gadget</option>
                    <option value="GENERAL">Altro</option>
                  </select>
                </div>
              </div>
              <div className="field">
                <label>Link TikTok Shop (opzionale)</label>
                <input value={shopUrl} onChange={(e) => setShopUrl(e.target.value)} placeholder="https://..." />
              </div>
              <button className="btn btn-primary" type="submit" disabled={!!busy}>Valuta Prodotto</button>
            </form>
          </div>

          <div className="card">
            <h2>Prodotti &amp; App nel Database ({products.length})</h2>
            <div className="campaign-list">
              {products.map((p) => (
                <div key={p.id} className="campaign-item" onClick={() => { setSelectedProductId(p.id); setTab('studio'); notify(`Selezionato ${p.product_name}`) }}>
                  <div className="row" style={{ justifyContent: 'space-between' }}>
                    <strong>{p.product_name}</strong>
                    <span className={`pill ${p.status === 'APPROVED' ? 'green' : 'coral'}`}>
                      {p.status === 'APPROVED' ? <CheckCircle2 size={12} /> : <AlertTriangle size={12} />} {p.status}
                    </span>
                  </div>
                  <div className="muted" style={{ marginTop: 6 }}>
                    €{p.price_eur} · Comm {p.commission_pct}% · AI Feasibility {p.ai_feasibility_score}/10
                  </div>
                  {p.devils_advocate_notes && (
                    <div className="muted" style={{ marginTop: 4, fontSize: '0.78rem' }}>{p.devils_advocate_notes}</div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: ANALISI TOP VIDEO & COMPETITOR */}
      {tab === 'analyze' && (
        <div className="grid-2">
          <div className="card">
            <h2><Search size={18} color="#25f4ee" /> Reverse-Engineering con Gemini 3.8 Flash (0€)</h2>
            <p className="muted">
              L'AI guarda i tuoi video migliori in <code>VIDEO CAP CUT/Glowy</code> (<code>16 TOP.mp4</code>, <code>112.mp4</code>) o un URL competitor e salva hook &amp; leve vincenti nella sua memoria.
            </p>
            <button className="btn btn-gold" onClick={handleAnalyzeLocalTop} disabled={!!busy || !selectedProductId} style={{ marginBottom: 18 }}>
              <Sparkles size={16} /> Analizza i miei Top Video (16 TOP + 112)
            </button>
            <form onSubmit={handleAnalyzeUrl}>
              <div className="field">
                <label>Oppure incolla URL TikTok competitor</label>
                <input value={compUrl} onChange={(e) => setCompUrl(e.target.value)} placeholder="https://www.tiktok.com/@.../video/..." />
              </div>
              <button className="btn btn-cyan" type="submit" disabled={!!busy || !compUrl.trim()}>Analizza URL TikTok</button>
            </form>
          </div>

          <div className="card">
            <h2>Analisi Salvate ({competitors.length})</h2>
            <div className="campaign-list">
              {competitors.length === 0 && <p className="muted">Premi "Analizza i miei Top Video" per estrarre i pattern reali di GlowRay!</p>}
              {competitors.map((c) => (
                <div key={c.id} className="campaign-item">
                  <div className="row" style={{ justifyContent: 'space-between' }}>
                    <strong>{c.source_url}</strong>
                    <span className="pill">{c.hook_type}</span>
                  </div>
                  <div style={{ marginTop: 6, fontSize: '0.86rem' }}>Hook: "{c.hook_text}"</div>
                  <div className="muted" style={{ marginTop: 4 }}>Setting: {c.visual_setting}</div>
                  <div className="row" style={{ marginTop: 6 }}>
                    {(c.conversion_triggers || []).slice(0, 3).map((t, i) => (
                      <span key={i} className="pill">{t}</span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: MEMORIA EVOLUTIVA & ROI */}
      {tab === 'memory' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div className="grid-4">
            <div className="kpi-card">
              <div className="muted">Campagne Renderizzate</div>
              <div className="val">{analytics?.rendered_campaigns ?? 0}</div>
            </div>
            <div className="kpi-card">
              <div className="muted">Views Registrate</div>
              <div className="val">{(analytics?.total_views ?? 0).toLocaleString()}</div>
            </div>
            <div className="kpi-card">
              <div className="muted">Conversioni / Download</div>
              <div className="val">{analytics?.total_conversions ?? 0}</div>
            </div>
            <div className="kpi-card">
              <div className="muted">Valore / Commissioni (€)</div>
              <div className="val" style={{ color: 'var(--green)' }}>€{analytics?.total_commission_eur ?? 0}</div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <h2><TrendingUp size={18} color="#22c55e" /> Registra Risultati &amp; Allena l'AI</h2>
              <form onSubmit={handleLogPerformance}>
                <div className="field">
                  <label>Campagna pubblicata</label>
                  <select value={perfCampId} onChange={(e) => setPerfCampId(e.target.value)}>
                    {campaigns.map((c) => (
                      <option key={c.id} value={c.id}>{c.title_hook} ({c.selected_format})</option>
                    ))}
                  </select>
                </div>
                <div className="grid-3">
                  <div className="field"><label>Views</label><input type="number" value={perfViews} onChange={(e) => setPerfViews(e.target.value)} /></div>
                  <div className="field"><label>Likes</label><input type="number" value={perfLikes} onChange={(e) => setPerfLikes(e.target.value)} /></div>
                  <div className="field"><label>Saves</label><input type="number" value={perfSaves} onChange={(e) => setPerfSaves(e.target.value)} /></div>
                </div>
                <div className="grid-2">
                  <div className="field"><label>Download / Ordini</label><input type="number" value={perfOrders} onChange={(e) => setPerfOrders(e.target.value)} /></div>
                  <div className="field"><label>Guadagno Stimato (€)</label><input type="number" step="0.1" value={perfEur} onChange={(e) => setPerfEur(e.target.value)} /></div>
                </div>
                <button className="btn btn-primary" type="submit" disabled={!!busy || !perfCampId}>Registra &amp; Evolvi Pesi AI</button>
              </form>
              {lastPostMortem && (
                <div className="prompt-box" style={{ marginTop: 14, borderColor: 'var(--green)' }}>
                  <strong>Post-Mortem ({lastPostMortem.performance_tier})</strong>
                  <div style={{ marginTop: 4 }}>{lastPostMortem.extracted_rule}</div>
                </div>
              )}
            </div>

            <div className="card">
              <h2>Classifica Archetipi Vincenti (Auto-Priorità AI)</h2>
              <table>
                <thead>
                  <tr>
                    <th>Archetipo</th>
                    <th>Video</th>
                    <th>Media Views</th>
                    <th>Save %</th>
                    <th>ROI Score</th>
                  </tr>
                </thead>
                <tbody>
                  {(analytics?.archetype_leaderboard || []).map((row) => (
                    <tr key={row.archetype}>
                      <td><strong>{row.archetype}</strong></td>
                      <td>{row.campaigns_count}</td>
                      <td>{row.avg_views}</td>
                      <td>{row.save_rate_pct}%</td>
                      <td><span className="pill green">{row.roi_score}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <h3 style={{ marginTop: 18 }}>Regole Apprese dall'AI</h3>
              <div className="campaign-list" style={{ maxHeight: 210 }}>
                {(analytics?.top_learned_rules || []).map((r) => (
                  <div key={r.id} className="prompt-box" style={{ marginTop: 0 }}>
                    <span className="pill gold" style={{ marginRight: 8 }}>Peso {r.confidence_weight}</span>
                    {r.rule_statement}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  )
}
