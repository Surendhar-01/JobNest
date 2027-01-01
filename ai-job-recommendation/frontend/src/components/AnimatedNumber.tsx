import { useEffect, useState, useRef } from 'react'
import { Statistic, Progress } from 'antd'
import type { StatisticProps, ProgressProps } from 'antd'

export interface UseCountUpOptions {
  /** Duration in milliseconds (default: 1200) */
  duration?: number
  /** Starting number (default: 0) */
  start?: number
  /** Delay before starting animation in milliseconds (default: 0) */
  delay?: number
  /** Easing function (default: easeOutCubic) */
  easing?: (t: number) => number
}

/** Smooth deceleration cubic easing */
export const easeOutCubic = (t: number): number => 1 - Math.pow(1 - t, 3)

/** Smooth exponential easing */
export const easeOutExpo = (t: number): number => (t === 1 ? 1 : 1 - Math.pow(2, -10 * t))

/**
 * Hook that smoothly animates a number from `start` to `end` over `duration` ms.
 * Supports asynchronous data arrival and changes without flickering.
 * Must only be called unconditionally within React components.
 */
export function useCountUp(end: number, options: UseCountUpOptions = {}): number {
  const { duration = 1200, start = 0, delay = 0, easing = easeOutCubic } = options
  const [count, setCount] = useState<number>(start)
  const prevEndRef = useRef<number>(start)

  useEffect(() => {
    const startVal = prevEndRef.current
    const targetVal = typeof end === 'number' && !isNaN(end) ? end : 0

    if (startVal === targetVal) {
      setCount(targetVal)
      return
    }

    let animationFrameId: number
    let timerId: ReturnType<typeof setTimeout> | undefined
    let startTime: number | null = null

    const runAnimation = () => {
      const step = (timestamp: number) => {
        if (!startTime) startTime = timestamp
        const elapsed = timestamp - startTime
        const progress = Math.min(elapsed / duration, 1)
        const easedProgress = easing(progress)
        const current = startVal + (targetVal - startVal) * easedProgress

        setCount(current)

        if (progress < 1) {
          animationFrameId = requestAnimationFrame(step)
        } else {
          setCount(targetVal)
          prevEndRef.current = targetVal
        }
      }

      animationFrameId = requestAnimationFrame(step)
    }

    if (delay > 0) {
      timerId = setTimeout(runAnimation, delay)
    } else {
      runAnimation()
    }

    return () => {
      if (timerId) clearTimeout(timerId)
      if (animationFrameId) cancelAnimationFrame(animationFrameId)
    }
  }, [end, duration, delay, easing])

  return count
}

export interface AnimatedNumberProps {
  value: number
  duration?: number
  delay?: number
  decimals?: number
  prefix?: string
  suffix?: string
  formatter?: (val: number) => string
  className?: string
  style?: React.CSSProperties
}

/**
 * Component that displays a smoothly counting animated number.
 */
export function AnimatedNumber({
  value,
  duration = 1200,
  delay = 0,
  decimals = 0,
  prefix = '',
  suffix = '',
  formatter,
  className,
  style,
}: AnimatedNumberProps) {
  const count = useCountUp(value, { duration, delay })

  const formatted = formatter
    ? formatter(count)
    : decimals > 0
    ? count.toFixed(decimals)
    : Math.round(count).toLocaleString()

  return (
    <span className={className} style={style}>
      {prefix}
      {formatted}
      {suffix}
    </span>
  )
}

export interface AnimatedStatisticProps extends StatisticProps {
  duration?: number
  delay?: number
}

/**
 * Self-contained Ant Design Statistic with smooth number counting animation.
 * Encapsulates the animation hook inside this dedicated component so parent components
 * never violate the Rules of Hooks across conditional returns.
 */
export function AnimatedStatistic({
  value,
  duration = 1200,
  delay = 0,
  ...props
}: AnimatedStatisticProps) {
  const numericValue = typeof value === 'number' ? value : Number(value) || 0
  const animatedValue = useCountUp(numericValue, { duration, delay })

  return <Statistic {...props} value={Math.round(animatedValue)} />
}

export interface AnimatedProgressProps extends ProgressProps {
  duration?: number
  delay?: number
}

/**
 * Self-contained Ant Design Progress with smooth animated progress count.
 */
export function AnimatedProgress({
  percent,
  duration = 1200,
  delay = 0,
  ...props
}: AnimatedProgressProps) {
  const numericPercent = typeof percent === 'number' ? percent : Number(percent) || 0
  const animatedPercent = useCountUp(numericPercent, { duration, delay })

  return <Progress {...props} percent={Math.round(animatedPercent)} />
}

export default AnimatedNumber
