// Dia Text Reveal (soralabs) ported to Kema: gradient sweep that reveals text
// with a chromatic wash. Adapted: no "use client", no cn() util, grey palette.
// DiaSweep applies the same sweep mechanic to rich rendered content (the chat
// answer reveal). Source: https://21st.dev/@soralabs/components/dia-text-reveal
import { animate, motion, useMotionValue, useReducedMotion, useTransform } from 'motion/react'
import { useEffect, useState, type ReactNode } from 'react'

export function buildDiaGradient(colors: string[], textColor: string, angle: number) {
  const bandStart = 40
  const bandEnd = 60
  const stops = colors.map((color, index) => {
    const t = colors.length === 1 ? 0.5 : index / (colors.length - 1)
    const pct = bandStart + t * (bandEnd - bandStart)
    return `${color} ${pct}%`
  })
  // First third = final text color, middle = chromatic ribbon, last third =
  // transparent. background-position animates 100% -> 0% for the sweep.
  return `linear-gradient(${angle}deg, ${textColor} 0%, ${textColor} 33.33%, ${stops.join(', ')}, transparent 66.67%, transparent 100%)`
}

const SILVER_RIBBON = ['#eef1f6', '#9aa4b5', '#cdd4df']
const DIA_EASE: [number, number, number, number] = [0.23, 1, 0.32, 1]

/** Single-string text reveal with the silver sweep, as on the greeting. */
export function DiaTextReveal({
  text,
  colors = SILVER_RIBBON,
  duration = 1.4,
  className,
}: {
  text: string
  colors?: string[]
  duration?: number
  className?: string
}) {
  const reduced = useReducedMotion()
  const sweep = useMotionValue(reduced ? 0 : 100)
  const backgroundPosition = useTransform(sweep, (v) => `${v}% 50%`)

  useEffect(() => {
    if (reduced) return
    const controls = animate(sweep, 0, { duration, ease: DIA_EASE })
    return () => controls.stop()
  }, [text, duration, reduced, sweep])

  return (
    <motion.span
      className={className}
      style={{
        display: 'inline-block',
        WebkitTextFillColor: 'transparent',
        backgroundImage: buildDiaGradient(colors, 'currentColor', 90),
        backgroundSize: '300% 100%',
        backgroundPosition,
        WebkitBackgroundClip: 'text',
        backgroundClip: 'text',
      }}
    >
      {text}
    </motion.span>
  )
}

/** The same sweep applied to a whole block of rich content (chat answers). */
export function DiaSweep({
  children,
  colors = SILVER_RIBBON,
  duration = 1.2,
  className,
}: {
  children: ReactNode
  colors?: string[]
  duration?: number
  className?: string
}) {
  const reduced = useReducedMotion()
  const sweep = useMotionValue(100)
  const backgroundPosition = useTransform(sweep, (v) => `${v}% 50%`)
  const [done, setDone] = useState(Boolean(reduced))

  useEffect(() => {
    if (reduced) return
    const controls = animate(sweep, 0, {
      duration,
      ease: DIA_EASE,
      onComplete: () => setDone(true),
    })
    return () => controls.stop()
    // run once on mount; content of a given answer never changes mid-reveal
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (done) {
    return <div className={className}>{children}</div>
  }

  return (
    <motion.div
      className={`${className ?? ''} dia-sweeping`}
      style={{
        backgroundImage: buildDiaGradient(colors, '#d7dce4', 90),
        backgroundSize: '300% 100%',
        backgroundPosition,
        WebkitBackgroundClip: 'text',
        backgroundClip: 'text',
      }}
    >
      {children}
    </motion.div>
  )
}
