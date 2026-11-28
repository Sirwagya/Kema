import { useEffect, useRef } from 'react'

// Lightweight canvas globe: a rotating sphere of dots with a few animated
// great-circle arcs. No dependencies; pauses when the tab is hidden.

const DOT_COUNT = 620
const ARC_COUNT = 7

interface V3 { x: number; y: number; z: number }

function fibonacciSphere(n: number): V3[] {
  const pts: V3[] = []
  const golden = Math.PI * (3 - Math.sqrt(5))
  for (let i = 0; i < n; i++) {
    const y = 1 - (i / (n - 1)) * 2
    const r = Math.sqrt(1 - y * y)
    const theta = golden * i
    pts.push({ x: Math.cos(theta) * r, y, z: Math.sin(theta) * r })
  }
  return pts
}

// deterministic pseudo-random for stable arc endpoints
function seeded(i: number): number {
  const s = Math.sin(i * 127.1 + 311.7) * 43758.5453
  return s - Math.floor(s)
}

export function Globe({ size = 240 }: { size?: number }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    canvas.width = size * dpr
    canvas.height = size * dpr
    canvas.style.width = `${size}px`
    canvas.style.height = `${size}px`

    const pts = fibonacciSphere(DOT_COUNT)
    const arcs = Array.from({ length: ARC_COUNT }, (_, i) => ({
      a: Math.floor(seeded(i * 2) * DOT_COUNT),
      b: Math.floor(seeded(i * 2 + 1) * DOT_COUNT),
      phase: seeded(i * 13 + 5),
    }))

    const R = size * 0.38
    const cx = size / 2
    const cy = size / 2
    let rot = 0
    let last = performance.now()
    let raf = 0

    const rotate = (p: V3, angle: number): V3 => {
      const cos = Math.cos(angle)
      const sin = Math.sin(angle)
      return { x: p.x * cos - p.z * sin, y: p.y, z: p.x * sin + p.z * cos }
    }

    const draw = (now: number) => {
      const dt = Math.min((now - last) / 1000, 0.05)
      last = now
      if (!document.hidden) rot += dt * 0.22

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, size, size)

      // rim
      ctx.beginPath()
      ctx.arc(cx, cy, R, 0, Math.PI * 2)
      ctx.strokeStyle = 'rgba(96, 140, 200, 0.25)'
      ctx.lineWidth = 1
      ctx.stroke()

      // dots
      for (const p of pts) {
        const q = rotate(p, rot)
        const px = cx + q.x * R
        const py = cy + q.y * R
        const front = q.z > 0
        const alpha = front ? 0.4 + q.z * 0.55 : 0.07 + (q.z + 1) * 0.06
        ctx.beginPath()
        ctx.arc(px, py, front ? 1.4 : 0.8, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(147, 188, 240, ${alpha.toFixed(3)})`
        ctx.fill()
      }

      // arcs with a travelling pulse
      for (const arc of arcs) {
        const a = rotate(pts[arc.a], rot)
        const b = rotate(pts[arc.b], rot)
        if (a.z < -0.15 || b.z < -0.15) continue
        const ax = cx + a.x * R
        const ay = cy + a.y * R
        const bx = cx + b.x * R
        const by = cy + b.y * R
        const mx = (ax + bx) / 2
        const my = (ay + by) / 2
        // push the control point away from the center for the arc bow
        const dist = Math.hypot(mx - cx, my - cy) || 1
        const bow = 0.45 * Math.hypot(bx - ax, by - ay)
        const cpx = mx + ((mx - cx) / dist) * bow
        const cpy = my + ((my - cy) / dist) * bow

        ctx.beginPath()
        ctx.moveTo(ax, ay)
        ctx.quadraticCurveTo(cpx, cpy, bx, by)
        ctx.strokeStyle = 'rgba(96, 158, 236, 0.42)'
        ctx.lineWidth = 1.1
        ctx.stroke()

        const t = (now / 2600 + arc.phase) % 1
        const it = 1 - t
        const px = it * it * ax + 2 * it * t * cpx + t * t * bx
        const py = it * it * ay + 2 * it * t * cpy + t * t * by
        ctx.beginPath()
        ctx.arc(px, py, 2.2, 0, Math.PI * 2)
        ctx.fillStyle = 'rgba(147, 196, 255, 0.95)'
        ctx.fill()
      }

      raf = requestAnimationFrame(draw)
    }

    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [size])

  return <canvas ref={canvasRef} className="globe-canvas" aria-hidden="true" />
}
