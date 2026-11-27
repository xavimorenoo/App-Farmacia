import { useId, useLayoutEffect, useRef, useState } from 'react'

export function ActionMenu({ label, trigger, children, className = '', triggerClassName = '' }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const root = useRef(null)
  const button = useRef(null)
  const popover = useRef(null)
  const [placement, setPlacement] = useState({ above: false, maxHeight: undefined })

  useLayoutEffect(() => {
    if (!open) return
    function position() {
      const anchor = button.current.getBoundingClientRect()
      const viewportHeight = window.visualViewport?.height || window.innerHeight
      const navigation = document.querySelector('.mobile-nav')?.getBoundingClientRect()
      const header = document.querySelector('.app-topbar')?.getBoundingClientRect()
      const bottom = navigation?.height ? navigation.top : viewportHeight
      const below = Math.max(0, bottom - anchor.bottom - 16)
      const above = Math.max(0, anchor.top - (header?.bottom || 0) - 16)
      const height = Math.max(popover.current.scrollHeight, popover.current.getBoundingClientRect().height)
      const openAbove = height > below && above > below
      const maxHeight = Math.max(44, Math.floor(openAbove ? above : below))
      setPlacement((current) => current.above === openAbove && current.maxHeight === maxHeight ? current : { above: openAbove, maxHeight })
    }
    position()
    root.current.querySelector('.action-popover a, .action-popover button')?.focus({ preventScroll: true })
    const closeOutside = (event) => {
      if (!root.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', closeOutside)
    window.addEventListener('resize', position)
    window.addEventListener('scroll', position, true)
    window.visualViewport?.addEventListener('resize', position)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      window.removeEventListener('resize', position)
      window.removeEventListener('scroll', position, true)
      window.visualViewport?.removeEventListener('resize', position)
    }
  }, [open])

  return (
    <div className={`action-menu ${className}`} ref={root} onBlur={(event) => {
      if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
    }} onKeyDown={(event) => {
      if (event.key === 'Escape' && open) {
        event.stopPropagation()
        setOpen(false)
        button.current.focus()
      }
    }}>
      <button ref={button} className={`action-menu-trigger ${triggerClassName}`} type="button" aria-label={label} aria-expanded={open} aria-controls={id} title={label} onClick={() => setOpen((value) => !value)}>{trigger}</button>
      <div ref={popover} id={id} className={`action-popover${placement.above ? ' action-popover-up' : ''}`} style={{ maxHeight: placement.maxHeight }} hidden={!open} onClick={(event) => {
        if (event.target.closest('a, button')) {
          setOpen(false)
          button.current.focus()
        }
      }}>{children}</div>
    </div>
  )
}
