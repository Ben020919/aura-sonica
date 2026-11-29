import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { X } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useCatalog } from '../context/CatalogContext.jsx'

// 開網站彈窗：「買滿 HKD 100 即送 Woven Bag」。內容全部喺後台「設定 → 滿額贈品」改。
// 同一部瀏覽器一日最多彈一次；活動閂咗／送晒就唔彈。
const SEEN_KEY = 'aura.giftPopupSeen'

function todayStr() {
  return new Date().toLocaleDateString('en-CA') // 2026-11-29（本地日期）
}

function seenToday() {
  try {
    return localStorage.getItem(SEEN_KEY) === todayStr()
  } catch {
    return false
  }
}

function markSeen() {
  try {
    localStorage.setItem(SEEN_KEY, todayStr())
  } catch {
    /* 私隱模式：唔記得都冇所謂 */
  }
}

// 唔可以喺中間斷開嘅字（例如「HKD 100」、「Woven Bag」）
const keep = (text) => <span style={{ whiteSpace: 'nowrap' }}>{text}</span>

// 淨係張卡本身，後台預覽都係用呢個
export function GiftCard({ settings, onClose, onShop }) {
  return (
    <div className="modal glass gift-card" onClick={(e) => e.stopPropagation()}>
      {onClose && (
        <button type="button" className="close" onClick={onClose} aria-label="關閉">
          <X size={18} />
        </button>
      )}
      <div className="gift-art">
        {settings.gift_img ? (
          <img src={settings.gift_img} alt={settings.gift_name} />
        ) : (
          <span aria-hidden="true">🎁</span>
        )}
      </div>
      <div className="eyebrow">Free Gift</div>
      {/* 後台自訂標題：照佢打嘅換行顯示；冇就用預設兩行 */}
      <h3 className="gift-title">
        {settings.gift_popup_text?.trim() || (
          <>
            買滿 {keep(`HKD ${Number(settings.gift_min)}`)}
            <br />
            即送 {keep(`${settings.gift_name} 一個`)} 🎁
          </>
        )}
      </h3>
      <p className="sub">每張訂單送一個・送完即止</p>
      <button
        type="button"
        className="btn"
        style={{ width: '100%', justifyContent: 'center' }}
        onClick={onShop}
      >
        去 Store 睇睇 →
      </button>
    </div>
  )
}

export default function GiftPopup() {
  const { settings } = useCatalog()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (!settings?.gift_active || seenToday()) return
    const t = setTimeout(() => {
      setOpen(true)
      markSeen()
    }, 1500) // 等首頁動畫行完先彈
    return () => clearTimeout(t)
  }, [settings?.gift_active])

  const show = open && pathname !== '/admin'

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          key="gift"
          className="overlay"
          onClick={() => setOpen(false)}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.3 }}
        >
          <motion.div
            initial={{ opacity: 0, y: 30, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.96 }}
            transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
            style={{ width: '100%', display: 'grid', placeItems: 'center' }}
          >
            <GiftCard
              settings={settings}
              onClose={() => setOpen(false)}
              onShop={() => {
                setOpen(false)
                if (pathname !== '/shop') navigate('/shop')
              }}
            />
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
