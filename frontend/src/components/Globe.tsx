import { useEffect, useRef } from 'react'

// Abstract glowing orb: an iridescent dotted sphere (no continents, no map)
// with an inner violet-blue glow, drag-to-spin with inertia and idle
// auto-rotation. Pure canvas, zero dependencies; pauses on hidden tab.

const DOT_COUNT = 900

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

// violet -> blue -> cyan, mixed by t in [0, 1]
function iridescent(t: number): [number, number, number] {
  const stops: Array<[number, number, number]> = [
    [167, 139, 250], // violet
    [96, 140, 250], // blue
    [103, 200, 240], // cyan
  ]
  const seg = t < 0.5 ? 0 : 1
  const local = t < 0.5 ? t * 2 : (t - 0.5) * 2
  const a = stops[seg]
  const b = stops[seg + 1]
  return [
    a[0] + (b[0] - a[0]) * local,
    a[1] + (b[1] - a[1]) * local,
    a[2] + (b[2] - a[2]) * local,
  ]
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
    const R = size * 0.36
    const cx = size / 2
    const cy = size / 2

    let phi = 0.4
    let theta = 0.25
    let velPhi = 0
    let drag: { x: number; y: number } | null = null
    let raf = 0

    const rotate = (p: V3): V3 => {
      // around Y (spin), then around X (tilt)
      const cosP = Math.cos(phi)
      const sinP = Math.sin(phi)
      const x1 = p.x * cosP - p.z * sinP
      const z1 = p.x * sinP + p.z * cosP
      const cosT = Math.cos(theta)
      const sinT = Math.sin(theta)
      return { x: x1, y: p.y * cosT - z1 * sinT, z: p.y * sinT + z1 * cosT }
    }

    const draw = () => {
      if (!document.hidden) {
        if (drag === null) {
          phi += 0.0024 + velPhi
          velPhi *= 0.955
        }
      }

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, size, size)

      // inner glow: violet core fading through blue to transparent
      const glow = ctx.createRadialGradient(cx, cy, R * 0.1, cx, cy, R * 1.35)
      glow.addColorStop(0, 'rgba(190, 198, 212, 0.26)')
      glow.addColorStop(0.55, 'rgba(140, 148, 162, 0.14)')
      glow.addColorStop(1, 'rgba(140, 148, 162, 0)')
      ctx.fillStyle = glow
      ctx.beginPath()
      ctx.arc(cx, cy, R * 1.35, 0, Math.PI * 2)
      ctx.fill()

      // sphere body: faint glassy fill
      const body = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.3, R * 0.1, cx, cy, R)
      body.addColorStop(0, 'rgba(200, 206, 218, 0.09)')
      body.addColorStop(1, 'rgba(140, 148, 160, 0.04)')
      ctx.fillStyle = body
      ctx.beginPath()
      ctx.arc(cx, cy, R, 0, Math.PI * 2)
      ctx.fill()

      // dots, iridescent by rotated position
      for (const p of pts) {
        const q = rotate(p)
        const px = cx + q.x * R
        const py = cy + q.y * R
        const front = q.z > 0
        const t = q.x * 0.45 + q.y * 0.15 + 0.5 // hue sweeps violet -> blue -> cyan across the face
        const [r, g, b] = iridescent(Math.max(0, Math.min(1, t)))
        const alpha = front ? 0.42 + q.z * 0.55 : 0.07 + (q.z + 1) * 0.07
        ctx.beginPath()
        ctx.arc(px, py, front ? 1.5 : 0.8, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(${r | 0}, ${g | 0}, ${b | 0}, ${alpha.toFixed(3)})`
        ctx.fill()
      }

      // specular highlight, upper left
      const spec = ctx.createRadialGradient(
        cx - R * 0.38, cy - R * 0.42, 0,
        cx - R * 0.38, cy - R * 0.42, R * 0.5,
      )
      spec.addColorStop(0, 'rgba(255, 255, 255, 0.16)')
      spec.addColorStop(1, 'rgba(255, 255, 255, 0)')
      ctx.fillStyle = spec
      ctx.beginPath()
      ctx.arc(cx, cy, R, 0, Math.PI * 2)
      ctx.fill()

      raf = requestAnimationFrame(draw)
    }
    raf = requestAnimationFrame(draw)

    const onDown = (e: PointerEvent) => {
      drag = { x: e.clientX, y: e.clientY }
      velPhi = 0
      canvas.style.cursor = 'grabbing'
      canvas.setPointerCapture(e.pointerId)
    }
    const onMove = (e: PointerEvent) => {
      if (!drag) return
      const dx = e.clientX - drag.x
      const dy = e.clientY - drag.y
      phi += dx * 0.0075
      velPhi = dx * 0.0012
      theta = Math.max(-1.1, Math.min(1.1, theta + dy * 0.005))
      drag = { x: e.clientX, y: e.clientY }
    }
    const onUp = () => {
      drag = null
      canvas.style.cursor = 'grab'
    }

    canvas.addEventListener('pointerdown', onDown)
    canvas.addEventListener('pointermove', onMove)
    canvas.addEventListener('pointerup', onUp)
    canvas.addEventListener('pointercancel', onUp)

    return () => {
      cancelAnimationFrame(raf)
      canvas.removeEventListener('pointerdown', onDown)
      canvas.removeEventListener('pointermove', onMove)
      canvas.removeEventListener('pointerup', onUp)
      canvas.removeEventListener('pointercancel', onUp)
    }
  }, [size])

  return (
    <canvas
      ref={canvasRef}
      className="globe-canvas"
      style={{ cursor: 'grab', touchAction: 'none' }}
      aria-hidden="true"
    />
  )
}
