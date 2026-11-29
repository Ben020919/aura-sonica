import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../context/AuthContext.jsx'
import { api, apiUpload } from '../lib/api.js'
import { AnnounceBar } from '../components/Announce.jsx'
import { GiftCard } from '../components/GiftPopup.jsx'
import '../styles/admin.css'

const ORDER_STATUS = [
  { v: 'new', label: '新單' },
  { v: 'paid', label: '已付款' },
  { v: 'shipped', label: '已寄出' },
  { v: 'done', label: '完成' },
  { v: 'cancelled', label: '取消' },
]
const PAY_STATUS = [
  { v: 'unpaid', label: '未付' },
  { v: 'paid', label: '已付' },
  { v: 'refunded', label: '已退' },
]
const RETURN_STATUS = [
  { v: 'requested', label: '審核中' },
  { v: 'approved', label: '批准' },
  { v: 'rejected', label: '拒絕' },
  { v: 'refunded', label: '已退款' },
]

export default function Admin() {
  const { user, login, logout, ready } = useAuth()
  const [tab, setTab] = useState('orders')

  if (!ready) {
    return (
      <div className="admin-center">
        <p className="muted">載入中…</p>
      </div>
    )
  }

  if (!user) return <AdminLogin login={login} />

  if (!user.is_admin) {
    return (
      <div className="admin-center">
        <div className="admin-card">
          <h2>唔係管理員帳戶</h2>
          <p className="muted">「{user.name}」冇後台權限。</p>
          <button className="admin-btn ghost" onClick={logout}>
            登出換帳戶
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="admin-wrap">
      <div className="admin-top">
        <h1>AURA_Sonica 後台</h1>
        <div>
          <span>{user.name}（管理員）</span>
          <button className="admin-btn ghost sm" onClick={logout}>
            登出
          </button>
        </div>
      </div>

      <div className="admin-tabs">
        <button
          className={tab === 'orders' ? 'active' : ''}
          onClick={() => setTab('orders')}
        >
          訂單
        </button>
        <button
          className={tab === 'products' ? 'active' : ''}
          onClick={() => setTab('products')}
        >
          商品
        </button>
        <button
          className={tab === 'notes' ? 'active' : ''}
          onClick={() => setTab('notes')}
        >
          留言
        </button>
        <button
          className={tab === 'stats' ? 'active' : ''}
          onClick={() => setTab('stats')}
        >
          流量
        </button>
        <button
          className={tab === 'announce' ? 'active' : ''}
          onClick={() => setTab('announce')}
        >
          設定
        </button>
      </div>

      {tab === 'orders' ? (
        <OrdersPanel />
      ) : tab === 'products' ? (
        <ProductsPanel />
      ) : tab === 'announce' ? (
        <AnnouncePanel />
      ) : tab === 'stats' ? (
        <StatsPanel />
      ) : (
        <NotesPanel />
      )}
    </div>
  )
}

function AdminLogin({ login }) {
  const [form, setForm] = useState({ email: '', password: '' })
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setErr('')
    const r = await login(form)
    setBusy(false)
    if (!r.ok) setErr(r.error)
  }

  return (
    <div className="admin-center">
      <form className="admin-card" onSubmit={submit}>
        <h2>後台登入</h2>
        <p className="muted">請用管理員帳戶登入</p>
        <input
          type="email"
          required
          placeholder="Email"
          value={form.email}
          onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
        />
        <input
          type="password"
          required
          placeholder="密碼"
          value={form.password}
          onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
        />
        {err && <div className="admin-err">{err}</div>}
        <button type="submit" className="admin-btn" disabled={busy}>
          {busy ? '登入中…' : '登入'}
        </button>
      </form>
    </div>
  )
}

const ORDER_FILTERS = [
  { v: 'all', label: '全部' },
  { v: 'new', label: '新單' },
  { v: 'paid', label: '已付款' },
  { v: 'shipped', label: '已寄出' },
  { v: 'done', label: '完成' },
  { v: 'returns', label: '退貨中' },
  { v: 'cancelled', label: '取消' },
]

// 只用關鍵欄位做「有冇變」嘅指紋，自動刷新時冇變就唔重繪（唔會打斷緊揀嘅下拉）
function orderSig(arr) {
  return arr
    .map((o) => `${o.id}:${o.status}:${o.payment_status}:${o.return_status || ''}:${o.return_note || ''}`)
    .join('|')
}

function OrdersPanel() {
  const [orders, setOrders] = useState(null)
  const [err, setErr] = useState('')
  const [filter, setFilter] = useState('all')
  const [query, setQuery] = useState('')

  async function load() {
    try {
      const data = await api('/api/admin/orders')
      setOrders((prev) => (prev && orderSig(prev) === orderSig(data) ? prev : data))
      setErr('')
    } catch (e) {
      setErr(e.message)
    }
  }

  useEffect(() => {
    load()
    const t = setInterval(load, 30000) // 每 30 秒自動更新
    return () => clearInterval(t)
  }, [])

  async function remove(o) {
    if (!confirm(`確定刪除訂單 ${o.order_no}？\n刪咗就冇得返轉頭（未出貨嘅單會回補庫存）。`)) return
    try {
      await api('/api/admin/orders/' + o.id, { method: 'DELETE' })
      setOrders((os) => os.filter((x) => x.id !== o.id))
    } catch (e) {
      alert(e.message)
    }
  }

  async function change(id, field, value) {
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const updated = await api('/api/admin/orders/' + id, {
          method: 'PATCH',
          body: { [field]: value },
        })
        setOrders((os) => os.map((o) => (o.id === id ? updated : o)))
        return
      } catch (e) {
        // 後端可能啱 redeploy → 網絡錯誤自動重試一次
        const transient = /failed to fetch|networkerror|load failed/i.test(e.message || '')
        if (transient && attempt === 0) {
          await new Promise((r) => setTimeout(r, 1500))
          continue
        }
        alert(
          transient
            ? '連線唔到伺服器（後端可能啱啱更新緊）。等一兩分鐘，撳「↻ 更新」再試。'
            : e.message,
        )
        return
      }
    }
  }

  function changeReturnNote(o) {
    const note = window.prompt(
      '退貨備註（批准 → 填退貨編號 / 寄件方式；拒絕 → 填原因）',
      o.return_note || '',
    )
    if (note === null) return
    change(o.id, 'return_note', note)
  }

  if (err) return <p className="admin-err">{err}</p>
  if (!orders) return <p className="muted">載入中…</p>

  const countFor = (v) =>
    v === 'all'
      ? orders.length
      : v === 'returns'
      ? orders.filter((o) => ['requested', 'approved'].includes(o.return_status)).length
      : orders.filter((o) => o.status === v).length

  const q = query.trim().toLowerCase()
  const shown = orders.filter((o) => {
    if (filter === 'returns') {
      if (!['requested', 'approved'].includes(o.return_status)) return false
    } else if (filter !== 'all' && o.status !== filter) {
      return false
    }
    if (q) {
      const hay = `${o.order_no || ''} ${o.contact_name || ''} ${o.contact_phone || ''} ${o.contact_email || ''}`.toLowerCase()
      if (!hay.includes(q)) return false
    }
    return true
  })

  return (
    <>
      <div className="admin-filters">
        {ORDER_FILTERS.map((f) => (
          <button
            key={f.v}
            className={`filter-pill ${filter === f.v ? 'active' : ''}`}
            onClick={() => setFilter(f.v)}
          >
            {f.label} <span className="filter-count">{countFor(f.v)}</span>
          </button>
        ))}
        <input
          className="admin-input admin-search"
          placeholder="搜尋 編號 / 名 / 電話…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button className="admin-btn ghost sm" onClick={load} title="立即重新整理">
          ↻ 更新
        </button>
      </div>
      <p className="admin-updated muted">
        🟢 每 30 秒自動更新 · 有新訂單亦會即時 email 通知 Venus
      </p>

      {!shown.length ? (
        <p className="muted">{orders.length ? '冇符合嘅訂單。' : '仲未有訂單。'}</p>
      ) : (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th>訂單編號</th>
                <th>客人 / 地址</th>
                <th>聯絡</th>
                <th>商品</th>
                <th>合計</th>
                <th>訂單狀態</th>
                <th>付款</th>
                <th>時間</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((o) => (
                <tr key={o.id} className={o.status === 'cancelled' ? 'row-cancelled' : ''}>
              <td>{o.order_no || `#${o.id}`}</td>
              <td>
                {o.contact_name}
                <br />
                <small>{o.shipping_address}</small>
              </td>
              <td>
                {o.contact_phone}
                <br />
                <small>{o.contact_email}</small>
              </td>
              <td>
                {o.items.map((it, i) => (
                  <div key={i}>
                    {it.product_name} × {it.quantity}
                  </div>
                ))}
                {o.note && (
                  <div>
                    <small>備註：{o.note}</small>
                  </div>
                )}
                {o.return_status && (
                  <div
                    style={{
                      marginTop: 6,
                      padding: '6px 8px',
                      background: '#fff6e9',
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  >
                    <div>↩︎ 退貨 {o.return_no}</div>
                    <div style={{ color: '#8a7350' }}>原因：{o.return_reason}</div>
                    <div style={{ display: 'flex', gap: 4, marginTop: 4, alignItems: 'center' }}>
                      <select
                        className="admin-input"
                        value={o.return_status}
                        onChange={(e) => change(o.id, 'return_status', e.target.value)}
                      >
                        {RETURN_STATUS.map((s) => (
                          <option key={s.v} value={s.v}>
                            {s.label}
                          </option>
                        ))}
                      </select>
                      <button
                        className="admin-btn ghost sm"
                        onClick={() => changeReturnNote(o)}
                      >
                        備註
                      </button>
                    </div>
                    {o.return_note && (
                      <div style={{ color: '#8a7350', marginTop: 2 }}>
                        備註：{o.return_note}
                      </div>
                    )}
                  </div>
                )}
              </td>
              <td>HKD {o.total}</td>
              <td>
                <select
                  className="admin-input"
                  value={o.status}
                  disabled={o.status === 'cancelled'}
                  title={o.status === 'cancelled' ? '客人已取消，狀態已鎖定' : undefined}
                  onChange={(e) => change(o.id, 'status', e.target.value)}
                >
                  {ORDER_STATUS.map((s) => (
                    <option key={s.v} value={s.v}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </td>
              <td>
                <select
                  className="admin-input"
                  value={o.payment_status}
                  onChange={(e) => change(o.id, 'payment_status', e.target.value)}
                >
                  {PAY_STATUS.map((s) => (
                    <option key={s.v} value={s.v}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </td>
              <td>
                <small>{new Date(o.created_at).toLocaleString('zh-HK')}</small>
                <div style={{ marginTop: 6 }}>
                  <button
                    className="admin-btn ghost sm"
                    style={{ color: '#a06b6b', whiteSpace: 'nowrap' }}
                    onClick={() => remove(o)}
                    title="刪除呢張訂單"
                  >
                    🗑 刪除
                  </button>
                </div>
              </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

// 頂部公告橫幅設定：文字 / 字大細 / 速度 / 顏色，改完即刻有預覽
function AnnouncePanel() {
  const [form, setForm] = useState(null)
  const [err, setErr] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [uploading, setUploading] = useState(false)
  // 載入時嘅剩餘數量：冇改過就唔送返去，免得蓋過期間客人落單用咗嘅數
  const loadedRemaining = useRef(null)
  const giftFileRef = useRef(null)
  const [products, setProducts] = useState([]) // 贈品相可以直接用商店產品張相

  function load(data) {
    loadedRemaining.current = data.gift_remaining
    setForm(data)
  }

  useEffect(() => {
    api('/api/admin/settings')
      .then(load)
      .catch((e) => setErr(e.message))
    api('/api/admin/products')
      .then((ps) => setProducts(ps.filter((x) => x.img)))
      .catch(() => {})
  }, [])

  async function onPickGiftImage(e) {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    setErr('')
    try {
      const fd = new FormData()
      fd.append('file', file)
      const r = await apiUpload('/api/admin/upload', fd)
      up('gift_img', r.url)
    } catch (e2) {
      setErr(e2.message || '上載失敗')
    } finally {
      setUploading(false)
      if (giftFileRef.current) giftFileRef.current.value = ''
    }
  }

  function up(k, v) {
    setForm((f) => ({ ...f, [k]: v }))
    setSaved(false)
  }

  async function save(e) {
    e.preventDefault()
    setSaving(true)
    setErr('')
    try {
      const saved = await api('/api/admin/settings', {
        method: 'PATCH',
        body: {
          announce_enabled: form.announce_enabled,
          announce_text: form.announce_text,
          announce_font_size: Number(form.announce_font_size),
          announce_speed: Number(form.announce_speed),
          announce_bg: form.announce_bg,
          announce_color: form.announce_color,
          free_shipping_min: Number(form.free_shipping_min),
          gift_enabled: form.gift_enabled,
          gift_min: Number(form.gift_min),
          gift_name: form.gift_name.trim() || 'Woven Bag',
          gift_img: form.gift_img,
          gift_popup_text: form.gift_popup_text,
          ...(Number(form.gift_remaining) !== loadedRemaining.current && {
            gift_remaining: Number(form.gift_remaining),
          }),
        },
      })
      load(saved)
      setSaved(true)
    } catch (e) {
      setErr(e.message)
    } finally {
      setSaving(false)
    }
  }

  if (!form) return err ? <p className="admin-err">{err}</p> : <p className="muted">載入中…</p>

  const giftLive = form.gift_enabled && Number(form.gift_remaining) > 0
  // 數字欄：滑鼠喺上面捲會偷偷改數（例如 50 變 38），一捲就放開 focus
  const noWheel = (e) => e.currentTarget.blur()

  return (
    <form className="admin-editor" onSubmit={save}>
      <h3>頂部公告橫幅</h3>
      <p className="muted" style={{ fontSize: '0.8rem', margin: 0 }}>
        出喺「忘聲海」同「商店」兩頁最頂，不停由右向左捲。
      </p>

      <AnnounceBar
        settings={form}
        style={{ borderRadius: 8, opacity: form.announce_enabled ? 1 : 0.4 }}
      />

      <label className="row-check">
        <input
          type="checkbox"
          checked={form.announce_enabled}
          onChange={(e) => up('announce_enabled', e.target.checked)}
        />
        開啟橫幅（熄咗就兩頁都唔會出）
      </label>

      <label>
        文字
        <textarea
          rows="2"
          value={form.announce_text}
          onChange={(e) => up('announce_text', e.target.value)}
          placeholder="例如：僅適用於網站購買 : 購物滿港幣200元即享免運費"
        />
      </label>

      <div className="admin-row">
        <label>
          字大細（px）
          <input
            type="number"
            onWheel={noWheel}
            min="8"
            max="32"
            value={form.announce_font_size}
            onChange={(e) => up('announce_font_size', e.target.value)}
          />
        </label>
        <label>
          捲字秒數（行一個螢幕要幾耐，大＝慢）
          <input
            type="number"
            onWheel={noWheel}
            min="5"
            max="120"
            value={form.announce_speed}
            onChange={(e) => up('announce_speed', e.target.value)}
          />
        </label>
      </div>

      <div className="admin-row">
        <label>
          底色
          <input
            type="color"
            value={form.announce_bg}
            onChange={(e) => up('announce_bg', e.target.value)}
          />
        </label>
        <label>
          字色
          <input
            type="color"
            value={form.announce_color}
            onChange={(e) => up('announce_color', e.target.value)}
          />
        </label>
      </div>

      <hr style={{ border: 0, borderTop: '1px solid #eef3f9', margin: '6px 0' }} />
      <h3>運費</h3>
      <label>
        免運門檻（HKD）
        <input
          type="number"
            onWheel={noWheel}
          min="0"
          value={form.free_shipping_min}
          onChange={(e) => up('free_shipping_min', e.target.value)}
        />
      </label>
      <p className="muted" style={{ fontSize: '0.8rem', margin: 0, lineHeight: 1.7 }}>
        商品合計夠呢個數 → 客人見到「免運費」；唔夠 → 「順豐到付」（運費客人收貨時畀速遞，
        唔會計入訂單金額）。落單一刻會計一次同埋記入訂單，之後改門檻唔會影響舊單。
      </p>

      <hr style={{ border: 0, borderTop: '1px solid #eef3f9', margin: '6px 0' }} />
      <h3>滿額贈品</h3>
      <p className="muted" style={{ fontSize: '0.8rem', margin: 0, lineHeight: 1.7 }}>
        商品合計夠門檻，每張訂單自動加一份 $0 贈品（後台訂單、email、收據、WhatsApp 都見到）。
        開咗之後，客人每次開網站或者重新整理都會彈出小窗（站內轉頁唔會再彈）。送晒（剩 0）會自動停。
      </p>

      <div style={{ opacity: giftLive ? 1 : 0.5 }}>
        <GiftCard settings={form} onShop={() => {}} />
      </div>
      <GiftStatus form={form} />

      <label className="row-check">
        <input
          type="checkbox"
          checked={form.gift_enabled}
          onChange={(e) => up('gift_enabled', e.target.checked)}
        />
        開啟滿額贈品
      </label>

      <div className="admin-row">
        <label>
          門檻（HKD）
          <input
            type="number"
            onWheel={noWheel}
            min="0"
            value={form.gift_min}
            onChange={(e) => up('gift_min', e.target.value)}
          />
        </label>
        <label>
          剩餘數量（送一份減一）
          <input
            type="number"
            onWheel={noWheel}
            min="0"
            value={form.gift_remaining}
            onChange={(e) => up('gift_remaining', e.target.value)}
          />
        </label>
      </div>

      <label>
        贈品名
        <input
          value={form.gift_name}
          maxLength={120}
          onChange={(e) => up('gift_name', e.target.value)}
          placeholder="Woven Bag"
        />
      </label>

      <label>
        彈窗標題（留空就自動用下面兩行；撳 Enter 可以自己分行）
        <textarea
          rows="2"
          value={form.gift_popup_text}
          maxLength={300}
          onChange={(e) => up('gift_popup_text', e.target.value)}
          placeholder={`買滿 HKD ${Number(form.gift_min)}\n即送 ${form.gift_name} 一個 🎁`}
        />
      </label>

      <label>
        贈品相：用商店產品張相
        <select
          value={products.find((x) => x.img === form.gift_img)?.slug ?? ''}
          onChange={(e) => {
            const prod = products.find((x) => x.slug === e.target.value)
            if (prod) up('gift_img', prod.img)
          }}
        >
          <option value="">— 揀一件產品 —</option>
          {products.map((x) => (
            <option key={x.slug} value={x.slug}>
              {x.name}
            </option>
          ))}
        </select>
      </label>

      <label>
        或者自己上載贈品相（兩樣都冇就用 🎁 代替）
        <input
          ref={giftFileRef}
          type="file"
          accept="image/*"
          onChange={onPickGiftImage}
          disabled={uploading}
        />
      </label>
      {uploading && <p className="muted" style={{ margin: 0 }}>上載中…</p>}
      {form.gift_img && (
        <button
          type="button"
          className="admin-btn ghost sm"
          style={{ alignSelf: 'flex-start' }}
          onClick={() => up('gift_img', '')}
        >
          移除贈品相
        </button>
      )}

      <GiftStatus form={form} />

      {err && <div className="admin-err">{err}</div>}
      <button type="submit" className="admin-btn" disabled={saving}>
        {saving ? '儲存中…' : '儲存'}
      </button>
      {saved && <p className="muted" style={{ margin: 0 }}>已儲存 ✅ 前台重新整理就見到</p>}
    </form>
  )
}

// 贈品活動而家喺前台有冇效，一眼睇到（最常見係填咗數量但未剔「開啟」）
function GiftStatus({ form }) {
  const remaining = Number(form.gift_remaining)
  const [bg, color, text] = !form.gift_enabled
    ? remaining > 0
      ? ['#fdf1e3', '#9a5b13', '⚠️ 未剔「開啟滿額贈品」：客人唔會見到彈窗，落單亦唔會送贈品']
      : ['#eef3f9', '#5b6b85', '⏸ 活動未開']
    : remaining > 0
      ? ['#e6f4ee', '#2f7a5b', `✅ 活動開咗：仲剩 ${remaining} 份`]
      : ['#fdf1e3', '#9a5b13', '⚠️ 剩餘數量係 0：已送晒，前台唔會顯示']
  return (
    <p style={{ margin: 0, padding: '8px 12px', borderRadius: 10, background: bg, color, fontSize: '0.85rem' }}>
      {text}
    </p>
  )
}

function NotesPanel() {
  const [notes, setNotes] = useState(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    api('/api/admin/notes').then(setNotes).catch((e) => setErr(e.message))
  }, [])

  async function remove(n) {
    if (!confirm('確定刪除呢則留言？刪咗就冇得返轉頭。')) return
    try {
      await api('/api/admin/notes/' + n.id, { method: 'DELETE' })
      setNotes((ns) => ns.filter((x) => x.id !== n.id))
    } catch (e) {
      alert(e.message)
    }
  }

  if (err) return <p className="admin-err">{err}</p>
  if (!notes) return <p className="muted">載入中…</p>
  if (!notes.length) return <p className="muted">仲未有留言。</p>

  return (
    <>
      <div className="admin-bar">
        <span className="muted">{notes.length} 則留言</span>
      </div>
      <div className="admin-table-wrap">
        <table className="admin-table" style={{ tableLayout: 'fixed', minWidth: 560 }}>
          <thead>
            <tr>
              <th style={{ width: 168 }}>時間</th>
              <th style={{ width: 110 }}>簡稱</th>
              <th>留言</th>
              <th style={{ width: 90 }}></th>
            </tr>
          </thead>
          <tbody>
            {notes.map((n) => (
              <tr key={n.id}>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <small>{new Date(n.created_at).toLocaleString('zh-HK')}</small>
                </td>
                <td>{n.nickname || '—'}</td>
                <td style={{ whiteSpace: 'pre-wrap' }}>{n.message}</td>
                <td>
                  <button
                    className="admin-btn ghost sm"
                    style={{ color: '#a06b6b', whiteSpace: 'nowrap' }}
                    onClick={() => remove(n)}
                    title="刪除呢則留言"
                  >
                    🗑 刪除
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

const STATS_RANGES = [
  { days: 7, label: '7 日' },
  { days: 30, label: '30 日' },
  { days: 90, label: '90 日' },
]

function StatsPanel() {
  const [days, setDays] = useState(30)
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [hover, setHover] = useState(null)

  useEffect(() => {
    setErr('')
    api('/api/admin/stats?days=' + days).then(setData).catch((e) => setErr(e.message))
  }, [days])

  if (err) return <p className="admin-err">{err}</p>
  if (!data) return <p className="muted">載入中…</p>

  const max = Math.max(1, ...data.daily.map((d) => d.views))
  const shortDate = (iso) => iso.slice(5).replace('-', '/')
  const tip = hover != null ? data.daily[hover] : null

  return (
    <>
      <div className="admin-bar">
        <div className="admin-filters" style={{ margin: 0 }}>
          {STATS_RANGES.map((r) => (
            <button
              key={r.days}
              className={'filter-pill' + (days === r.days ? ' active' : '')}
              onClick={() => setDays(r.days)}
            >
              {r.label}
            </button>
          ))}
        </div>
        <span className="muted">香港時間 · 後台自己唔計</span>
      </div>

      <div className="stats-tiles">
        {[
          ['今日', data.today],
          ['最近 7 日', data.last7],
          [`最近 ${data.days} 日`, data.period],
        ].map(([name, s]) => (
          <div className="stats-tile" key={name}>
            <div className="stats-tile-name">{name}</div>
            <div className="stats-tile-num">{s.views.toLocaleString()}</div>
            <div className="muted">次瀏覽 · {s.visitors.toLocaleString()} 位訪客</div>
          </div>
        ))}
      </div>

      <div className="stats-chart-card">
        <div className="stats-chart-head">
          <strong>每日瀏覽次數</strong>
          <span className="muted">
            {tip
              ? `${tip.date}：${tip.views} 次瀏覽 · ${tip.visitors} 位訪客`
              : '滑鼠移到（或者撳）棒上睇當日數字'}
          </span>
        </div>
        <div className="stats-chart" onMouseLeave={() => setHover(null)}>
          {data.daily.map((d, i) => (
            <div
              key={d.date}
              className={'stats-col' + (hover === i ? ' hover' : '')}
              onMouseEnter={() => setHover(i)}
              onClick={() => setHover(i)}
              title={`${d.date}：${d.views} 次瀏覽 · ${d.visitors} 位訪客`}
            >
              <div className="stats-bar" style={{ height: `${(d.views / max) * 100}%` }} />
            </div>
          ))}
        </div>
        <div className="stats-axis">
          <span>{shortDate(data.daily[0].date)}</span>
          <span>最高 {max} 次</span>
          <span>{shortDate(data.daily[data.daily.length - 1].date)}</span>
        </div>
      </div>

      <div className="admin-table-wrap">
        <table className="admin-table" style={{ minWidth: 480 }}>
          <thead>
            <tr>
              <th>最多人睇嘅頁面</th>
              <th style={{ width: 110, textAlign: 'right' }}>瀏覽次數</th>
              <th style={{ width: 90, textAlign: 'right' }}>訪客</th>
            </tr>
          </thead>
          <tbody>
            {data.pages.map((p) => (
              <tr key={p.path}>
                <td>
                  {p.label}
                  <br />
                  <small className="muted">{p.path}</small>
                </td>
                <td style={{ textAlign: 'right' }}>{p.views.toLocaleString()}</td>
                <td style={{ textAlign: 'right' }}>{p.visitors.toLocaleString()}</td>
              </tr>
            ))}
            {!data.pages.length && (
              <tr>
                <td colSpan={3} className="muted">呢段時間仲未有瀏覽紀錄。</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  )
}

function ProductsPanel() {
  const [products, setProducts] = useState(null)
  const [categories, setCategories] = useState([])
  const [err, setErr] = useState('')
  const [editing, setEditing] = useState(null) // product 物件 or 'new' or null

  function load() {
    api('/api/admin/products').then(setProducts).catch((e) => setErr(e.message))
  }
  useEffect(() => {
    load()
    api('/api/categories').then(setCategories).catch(() => {})
  }, [])

  async function toggleActive(p) {
    const u = await api('/api/admin/products/' + p.id, {
      method: 'PATCH',
      body: { is_active: !p.is_active },
    })
    setProducts((ps) => ps.map((x) => (x.id === p.id ? u : x)))
  }

  async function del(p) {
    if (!confirm(`確定刪除「${p.name}」？`)) return
    await api('/api/admin/products/' + p.id, { method: 'DELETE' })
    setProducts((ps) => ps.filter((x) => x.id !== p.id))
  }

  if (err) return <p className="admin-err">{err}</p>
  if (!products) return <p className="muted">載入中…</p>

  return (
    <>
      <div className="admin-bar">
        <span className="muted">{products.length} 件商品</span>
        <button className="admin-btn sm" onClick={() => setEditing('new')}>
          ＋ 新增商品
        </button>
      </div>

      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead>
            <tr>
              <th>商品</th>
              <th>分類</th>
              <th>價錢</th>
              <th>庫存</th>
              <th>狀態</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {products.map((p) => (
              <tr key={p.id}>
                <td>
                  <div className="admin-prod">
                    {p.img && <img src={p.img} alt="" />}
                    <div>
                      {p.name}
                      <br />
                      <small>{p.slug}</small>
                    </div>
                  </div>
                </td>
                <td>{p.category}</td>
                <td>HKD {p.price}</td>
                <td>{p.stock}</td>
                <td>
                  <button
                    className="pill-btn"
                    onClick={() => toggleActive(p)}
                    style={{ border: 'none', background: 'none', cursor: 'pointer' }}
                    title="撳一下切換上架 / 落架"
                  >
                    <span className={`pill ${p.is_active ? 'on' : 'off'}`}>
                      {p.is_active ? '上架' : '落架'}
                    </span>
                  </button>
                </td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <button
                    className="admin-btn ghost sm"
                    onClick={() => setEditing(p)}
                  >
                    改
                  </button>{' '}
                  <button className="admin-btn danger sm" onClick={() => del(p)}>
                    刪
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <ProductEditor
          product={editing === 'new' ? null : editing}
          products={products}
          categories={categories}
          onCategoryCreated={(c) => setCategories((cs) => [...cs, c])}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            load()
          }}
        />
      )}
    </>
  )
}

function ProductEditor({ product, products = [], categories, onCategoryCreated, onClose, onSaved }) {
  const isNew = !product
  // 擺喺邊：只列上架中嘅商品（唔計自己），順序 = Store 排序
  const visible = products.filter((p) => p.is_active)
  const others = visible.filter((p) => p.id !== product?.id)
  const prevIdx = product ? visible.findIndex((p) => p.id === product.id) - 1 : others.length - 1
  const initialAfter = prevIdx >= 0 ? (product ? visible[prevIdx]?.slug : others[prevIdx]?.slug) || '' : ''
  const [form, setForm] = useState({
    slug: product?.slug || '',
    name: product?.name || '',
    name_en: product?.name_en || '',
    category: product?.category || categories[0]?.slug || 'bag',
    price: product?.price ?? 0,
    stock: product?.stock ?? 0,
    // 相簿：多張圖，第一張就係主圖
    gallery: product?.gallery?.length ? product.gallery : product?.img ? [product.img] : [],
    variants: (product?.variants || []).join(', '),
    sizes: (product?.sizes || []).join(', '),
    after_slug: initialAfter, // '' = 最前
    note: product?.note || '',
    is_active: product?.is_active ?? true,
  })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [uploading, setUploading] = useState(false)
  const fileRef = useRef(null)

  const up = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  // 上載（可一次揀幾張），加落相簿最後
  async function onPickImage(e) {
    const files = [...(e.target.files || [])]
    if (!files.length) return
    setUploading(true)
    setErr('')
    try {
      for (const file of files) {
        const fd = new FormData()
        fd.append('file', file)
        const r = await apiUpload('/api/admin/upload', fd)
        setForm((f) => ({ ...f, gallery: [...f.gallery, r.url] }))
      }
    } catch (e2) {
      setErr(e2.message || '上載失敗')
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = '' // 容許再揀同一個檔
    }
  }

  function removeImage(i) {
    setForm((f) => ({ ...f, gallery: f.gallery.filter((_, k) => k !== i) }))
  }
  function moveImage(i, dir) {
    setForm((f) => {
      const g = [...f.gallery]
      const j = i + dir
      if (j < 0 || j >= g.length) return f
      ;[g[i], g[j]] = [g[j], g[i]]
      return { ...f, gallery: g }
    })
  }

  async function addCategory() {
    const name = window.prompt('新分類名稱（例如：貼紙）')
    if (!name || !name.trim()) return
    try {
      const cat = await api('/api/admin/categories', {
        method: 'POST',
        body: { name: name.trim() },
      })
      onCategoryCreated?.(cat)
      up('category', cat.slug)
    } catch (e2) {
      setErr(e2.message || '加分類失敗')
    }
  }

  async function save(e) {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      const payload = {
        name: form.name,
        name_en: form.name_en || null,
        category: form.category,
        price: Number(form.price),
        stock: Number(form.stock),
        img: form.gallery[0] || null, // 第一張 = 主圖
        gallery: form.gallery,
        variants: form.variants
          .split(/[,，、]/)
          .map((s) => s.trim())
          .filter(Boolean),
        sizes: form.sizes
          .split(/[,，、]/)
          .map((s) => s.trim())
          .filter(Boolean),
        after_slug: form.after_slug, // '' = 最前
        note: form.note || null,
        is_active: form.is_active,
      }
      if (isNew) {
        await api('/api/admin/products', {
          method: 'POST',
          body: { ...payload, slug: form.slug },
        })
      } else {
        await api('/api/admin/products/' + product.id, {
          method: 'PATCH',
          body: payload,
        })
      }
      onSaved()
    } catch (e2) {
      setErr(e2.message)
      setBusy(false)
    }
  }

  return (
    <div className="admin-overlay" onClick={onClose}>
      <form
        className="admin-editor"
        onClick={(e) => e.stopPropagation()}
        onSubmit={save}
      >
        <h3>{isNew ? '新增商品' : '改商品'}</h3>

        {isNew && (
          <label>
            代號 slug（英文小楷，例如 bag-ocean）
            <input
              required
              value={form.slug}
              onChange={(e) => up('slug', e.target.value)}
            />
          </label>
        )}
        <label>
          名稱
          <input required value={form.name} onChange={(e) => up('name', e.target.value)} />
        </label>
        <label>
          英文名（可選）
          <input value={form.name_en} onChange={(e) => up('name_en', e.target.value)} />
        </label>
        <label>
          分類
          <div style={{ display: 'flex', gap: 6 }}>
            <select
              style={{ flex: 1, minWidth: 0 }}
              value={form.category}
              onChange={(e) => up('category', e.target.value)}
            >
              {(categories.length
                ? categories
                : [{ slug: 'bag', name: '絨面袋' }, { slug: 'grip', name: '手機支架' }]
              ).map((c) => (
                <option key={c.slug} value={c.slug}>
                  {c.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="admin-btn ghost sm"
              onClick={addCategory}
              title="新增分類"
              style={{ whiteSpace: 'nowrap' }}
            >
              ＋ 新分類
            </button>
          </div>
        </label>
        <div className="admin-row">
          <label>
            價錢 HKD
            <input
              type="number"
              min="0"
              value={form.price}
              onChange={(e) => up('price', e.target.value)}
            />
          </label>
          <label>
            庫存
            <input
              type="number"
              min="0"
              value={form.stock}
              onChange={(e) => up('stock', e.target.value)}
            />
          </label>
        </div>
        <div className="admin-imgfield">
          <span>
            商品圖片{' '}
            <small style={{ color: '#8a9bb5', fontWeight: 400 }}>
              （可以多張；第一張係主圖，Store 會顯示晒全部，最多 4 張）
            </small>
          </span>
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, marginTop: 6, flexWrap: 'wrap' }}>
            {form.gallery.map((src, i) => (
              <div key={src + i} style={{ textAlign: 'center' }}>
                <img
                  src={src}
                  alt=""
                  style={{
                    width: 72,
                    height: 72,
                    objectFit: 'cover',
                    borderRadius: 8,
                    border: i === 0 ? '2px solid #5b7fb0' : '1px solid #d9e2f0',
                    display: 'block',
                  }}
                />
                <div style={{ display: 'flex', justifyContent: 'center', gap: 2, marginTop: 3 }}>
                  <button type="button" className="admin-btn ghost sm" onClick={() => moveImage(i, -1)} disabled={i === 0} title="向前">◀</button>
                  <button type="button" className="admin-btn ghost sm" onClick={() => removeImage(i)} title="刪走呢張" style={{ color: '#a06b6b' }}>✕</button>
                  <button type="button" className="admin-btn ghost sm" onClick={() => moveImage(i, 1)} disabled={i === form.gallery.length - 1} title="向後">▶</button>
                </div>
                {i === 0 && <small style={{ color: '#5b7fb0', fontSize: 10 }}>主圖</small>}
              </div>
            ))}
            {form.gallery.length === 0 && (
              <div
                style={{
                  width: 72,
                  height: 72,
                  borderRadius: 8,
                  border: '1px dashed #c3d1e6',
                  display: 'grid',
                  placeItems: 'center',
                  color: '#9fb0c8',
                  fontSize: 11,
                }}
              >
                冇圖
              </div>
            )}
            <button
              type="button"
              className="admin-btn ghost sm"
              onClick={() => fileRef.current?.click()}
              disabled={uploading}
              style={{ alignSelf: 'center' }}
            >
              {uploading ? '上載中…' : '＋ 上載圖片'}
            </button>
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              multiple
              onChange={onPickImage}
              style={{ display: 'none' }}
            />
          </div>
        </div>
        <label>
          擺喺邊（Store 排序）
          <select value={form.after_slug} onChange={(e) => up('after_slug', e.target.value)}>
            <option value="">最前</option>
            {others.map((p) => (
              <option key={p.id} value={p.slug}>
                排喺「{p.name}{p.name_en && p.name_en !== p.name ? ` · ${p.name_en}` : ''}」之後
              </option>
            ))}
          </select>
        </label>
        <label>
          顏色／款式選項（可選，逗號分隔，例如 Blue, White）
          <input
            value={form.variants}
            onChange={(e) => up('variants', e.target.value)}
            placeholder="留空 = 冇選項"
          />
        </label>
        <label>
          尺碼選項（可選，逗號分隔，例如 S, M, L, XL, XXL, 3XL）
          <input
            value={form.sizes}
            onChange={(e) => up('sizes', e.target.value)}
            placeholder="留空 = 冇尺碼（One Size）"
          />
        </label>
        <label>
          介紹（可選）
          <textarea
            rows="3"
            value={form.note}
            onChange={(e) => up('note', e.target.value)}
          />
        </label>
        <label className="row-check">
          <input
            type="checkbox"
            checked={form.is_active}
            onChange={(e) => up('is_active', e.target.checked)}
          />
          上架（前台睇到）
        </label>

        {err && <div className="admin-err">{err}</div>}

        <div className="admin-row">
          <button type="button" className="admin-btn ghost" onClick={onClose}>
            取消
          </button>
          <button type="submit" className="admin-btn" disabled={busy}>
            {busy ? '儲存中…' : '儲存'}
          </button>
        </div>
      </form>
    </div>
  )
}
