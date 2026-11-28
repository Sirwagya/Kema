import { useEffect, useRef } from 'react'
import createGlobe from 'cobe'

// Interactive WebGL globe (cobe, ~10 KB): auto-rotates, drag to spin.
// A few city arcs echo the connected-knowledge idea; pauses on hidden tab.

const CITY = {
  mumbai: [19.07, 72.87] as [number, number],
  london: [51.5, -0.12] as [number, number],
  singapore: [1.35, 103.82] as [number, number],
  sf: [37.77, -122.42] as [number, number],
  berlin: [52.52, 13.4] as [number, number],
}

const ARCS = [
  { from: CITY.mumbai, to: CITY.sf },
  { from: CITY.mumbai, to: CITY.london },
  { from: CITY.london, to: CITY.singapore },
  { from: CITY.berlin, to: CITY.sf },
  { from: CITY.mumbai, to: CITY.singapore },
]

export function Globe({ size = 240 }: { size?: number }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    let targetPhi = 0.4
    let currentPhi = 0.4
    let dragX: number | null = null
    let raf = 0

    const globe = createGlobe(canvas, {
      devicePixelRatio: dpr,
      width: size * dpr,
      height: size * dpr,
      phi: 0.4,
      theta: 0.28,
      dark: 0.9,
      diffuse: 1.0,
      mapSamples: 20000,
      mapBrightness: 7.5,
      baseColor: [0.55, 0.7, 1],
      markerColor: [0.62, 0.8, 1],
      glowColor: [0.32, 0.44, 0.85],
      markers: Object.values(CITY).map((loc) => ({ location: loc, size: 0.05 })),
      arcs: ARCS,
      arcColor: [0.55, 0.72, 1],
      arcWidth: 0.6,
      arcHeight: 0.25,
    })

    const tick = () => {
      if (!document.hidden) {
        if (dragX === null) targetPhi += 0.0026
        currentPhi += (targetPhi - currentPhi) * 0.09
        globe.update({ phi: currentPhi })
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)

    const onDown = (e: PointerEvent) => {
      dragX = e.clientX
      canvas.style.cursor = 'grabbing'
      canvas.setPointerCapture(e.pointerId)
    }
    const onMove = (e: PointerEvent) => {
      if (dragX === null) return
      targetPhi += (e.clientX - dragX) * 0.0085
      dragX = e.clientX
    }
    const onUp = () => {
      dragX = null
      canvas.style.cursor = 'grab'
    }

    canvas.addEventListener('pointerdown', onDown)
    canvas.addEventListener('pointermove', onMove)
    canvas.addEventListener('pointerup', onUp)
    canvas.addEventListener('pointercancel', onUp)

    return () => {
      cancelAnimationFrame(raf)
      globe.destroy()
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
      style={{ width: size, height: size, cursor: 'grab', touchAction: 'none' }}
      aria-hidden="true"
    />
  )
}
