// A short teal and coral confetti burst for when the last open task of a list is checked
// (frontend/DESIGN.md step 6). In-house on purpose: a few dozen small squares moved with the
// Web Animations API, no new dependency. Nothing happens under prefers-reduced-motion.

const COLORS = ['#14C2B5', '#0E9E93', '#7FE3DA', '#FF7A4D', '#F0541F', '#FFB89E']
const PIECES = 46
const DURATION = 1100 // ms
const GRAVITY = 1400 // px/s²

/** Where the burst starts: an element (its centre) or a point in the window. */
type Origin = Element | { x: number; y: number }

export function burstConfetti(origin?: Origin | null) {
  if (typeof window === 'undefined' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

  let x = window.innerWidth / 2
  let y = window.innerHeight / 3
  if (origin instanceof Element) {
    const box = origin.getBoundingClientRect()
    x = box.left + box.width / 2
    y = box.top + box.height / 2
  } else if (origin) {
    x = origin.x
    y = origin.y
  }

  // One fixed layer over the page that ignores the mouse, removed when the last piece lands.
  const layer = document.createElement('div')
  layer.setAttribute('aria-hidden', 'true')
  Object.assign(layer.style, { position: 'fixed', inset: '0', pointerEvents: 'none', zIndex: '100', overflow: 'hidden' })
  document.body.appendChild(layer)

  const seconds = DURATION / 1000
  const animations: Animation[] = []
  for (let i = 0; i < PIECES; i++) {
    const piece = document.createElement('span')
    const size = 6 + Math.random() * 6
    Object.assign(piece.style, {
      position: 'absolute',
      left: `${x - size / 2}px`,
      top: `${y - size / 2}px`,
      width: `${size}px`,
      height: `${size * (Math.random() < 0.5 ? 1 : 0.45)}px`,
      background: COLORS[i % COLORS.length],
      borderRadius: Math.random() < 0.3 ? '50%' : '1px',
    })
    layer.appendChild(piece)

    // Mostly upwards, spread over about 140°, then falling: x = vx·t, y = vy·t + g·t²/2.
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * (Math.PI * 0.8)
    const speed = 380 + Math.random() * 420
    const vx = Math.cos(angle) * speed
    const vy = Math.sin(angle) * speed
    const spin = (Math.random() - 0.5) * 1440
    const frames: Keyframe[] = []
    for (let step = 0; step <= 6; step++) {
      const t = (step / 6) * seconds
      const fx = vx * t
      const fy = vy * t + (GRAVITY * t * t) / 2
      frames.push({
        transform: `translate(${fx}px, ${fy}px) rotate(${(spin * step) / 6}deg)`,
        opacity: step < 4 ? 1 : step === 6 ? 0 : 0.8,
      })
    }
    animations.push(piece.animate(frames, { duration: DURATION * (0.85 + Math.random() * 0.3), easing: 'linear' }))
  }

  void Promise.allSettled(animations.map((animation) => animation.finished)).then(() => layer.remove())
}
