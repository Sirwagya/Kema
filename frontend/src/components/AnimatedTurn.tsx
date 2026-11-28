import { useLayoutEffect, useRef, type ReactNode } from 'react'
import gsap from 'gsap'

interface Props {
  // false when rendering history loaded from the server: no replay animation.
  animate?: boolean
  // stagger the card's inner blocks (used for assistant answers)
  stagger?: boolean
  className?: string
  children: ReactNode
}

export function AnimatedTurn({ animate = true, stagger = false, className, children }: Props) {
  const ref = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    if (!animate || !ref.current) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const ctx = gsap.context(() => {
      gsap.fromTo(
        ref.current,
        { y: 14, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.38, ease: 'power2.out' },
      )
      if (stagger) {
        gsap.fromTo(
          ref.current!.querySelectorAll(
            '.banner-warn, .markdown-body > *, .superseded-note, .sources-section, .meta-row',
          ),
          { y: 8, opacity: 0 },
          { y: 0, opacity: 1, duration: 0.32, stagger: 0.045, ease: 'power2.out', delay: 0.06 },
        )
      }
    }, ref)
    return () => ctx.revert()
    // mount-only: animate once when the turn appears
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  )
}
