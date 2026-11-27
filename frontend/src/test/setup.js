import '@testing-library/jest-dom'
import 'fake-indexeddb/auto'

import { cleanup } from '@testing-library/react'
import { webcrypto } from 'node:crypto'
import { afterEach } from 'vitest'

if (!globalThis.crypto?.subtle) {
  Object.defineProperty(globalThis, 'crypto', { value: webcrypto, configurable: true })
}

Object.defineProperty(window, 'scrollTo', { value: () => {}, configurable: true })

afterEach(() => cleanup())
